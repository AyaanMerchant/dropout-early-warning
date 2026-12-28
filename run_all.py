"""run_all.py - one command that rebuilds everything: data -> models -> reports.

    python run_all.py              # everything (about two minutes)
    python run_all.py --docs-only  # only re-fill the documents from metrics.json

Role in the governance design: this script is the reproducibility control.
Every figure, table and number in the repository is produced here from the
cached dataset and config.yaml, so nothing is typed by hand. It also makes
the order of decisions visible: every choice (algorithm, calibration,
thresholds, fairness variant) is made on the validation split in stages 2-3,
and the test split is opened once, in stage 4, after those choices are fixed.
"""

import sys

import numpy as np
import pandas as pd

from src import (
    audit,
    data,
    evaluate,
    explain,
    fairness,
    features,
    monitor,
    reporting,
    risk,
    scoring,
    tiering,
    train,
)
from src.config import REPO_ROOT, load_config
from src.data import TARGET_NAME
from src.fairness import BASELINE, NO_SENSITIVE, THRESHOLD_OPTIMIZER

WITHOUT_FEES = "without_fee_columns"
TEMPLATES_DIR = REPO_ROOT / "templates"
LEAKAGE_ALARM_AUC = 0.98  # sanity check from the brief, not a target


# ==========================================================================
# Stage 1: data
# ==========================================================================
def prepare_data(config, tables_dir):
    """Load, check, label and split the data. Returns (splits, codebooks, facts)."""
    raw = data.load_raw_data(config)
    data.check_schema(raw, config)
    reporting.write_table(data.describe_schema(raw, config), tables_dir, "schema_check")

    modelling_table = data.build_binary_target(raw, config)
    splits = data.split_data(modelling_table, config)
    facts = {
        "rows_in_raw_file": int(len(raw)),
        "rows_used": int(len(modelling_table)),
        "rows_excluded_enrolled": int(len(raw) - len(modelling_table)),
        "dropout_share": float(modelling_table[TARGET_NAME].mean()),
        "feature_columns_in_dataset": len(data.all_feature_columns(config)),
        "split_sizes": {name: int(len(part)) for name, part in splits.items()},
    }
    return splits, data.load_codebooks(config), facts


# ==========================================================================
# Stage 2: train and choose - validation split only
# ==========================================================================
def build_variant(model_key, name, excluded_columns, splits, config):
    """Train, pick the algorithm, calibrate and set thresholds for one variant."""
    validation = splits["validation"]
    columns = features.feature_columns(config, model_key, exclude=excluded_columns)

    candidates = train.train_candidates(columns, splits["train"], validation, config)
    train.check_candidates_beat_baseline(candidates)
    algorithm, selection_reason = train.choose_algorithm(candidates, config)
    pipeline = candidates[algorithm]["pipeline"]

    scorer, calibration = evaluate.calibrate_if_needed(pipeline, validation, columns, config)
    validation_scores = train.dropout_scores(scorer, validation, columns)
    thresholds = tiering.choose_thresholds(validation[TARGET_NAME], validation_scores, config)
    return {
        "name": name,
        "model_key": model_key,
        "columns": columns,
        "algorithm": algorithm,
        "selection_reason": selection_reason,
        "candidates_validation": {key: value["validation"] for key, value in candidates.items()},
        "pipeline": pipeline,
        "scorer": scorer,
        "calibration": calibration,
        "thresholds": thresholds,
    }


def build_optimizer_variant(baseline, attribute, validation, validation_groups, config):
    """Wrap the baseline in Fairlearn's ThresholdOptimizer for one attribute."""
    groups_kept = fairness.large_groups(
        validation_groups[attribute], config["fairness"]["min_group_size"]
    )
    merged_groups = fairness.merge_small_groups(validation_groups[attribute], groups_kept)
    optimizer = fairness.fit_threshold_optimizer(
        baseline["scorer"], validation, baseline["columns"], merged_groups, config
    )
    return {
        "name": THRESHOLD_OPTIMIZER,
        "model_key": baseline["model_key"],
        "columns": baseline["columns"],
        "optimizer": optimizer,
        "attribute": attribute,
        "groups_kept": groups_kept,
    }


def variant_flags(variant, frame, groups, config):
    """Return 0/1 flags (1 = High tier) for every row of `frame`."""
    if variant["name"] == THRESHOLD_OPTIMIZER:
        merged_groups = fairness.merge_small_groups(
            groups[variant["attribute"]], variant["groups_kept"]
        )
        return fairness.threshold_optimizer_flags(
            variant["optimizer"], frame, variant["columns"], merged_groups, config
        )
    scores = train.dropout_scores(variant["scorer"], frame, variant["columns"])
    return (scores >= variant["thresholds"]["high"]).astype(int)


def measure_variant(variant, frame, groups, config):
    """Performance and fairness of one variant on one split.

    Returns (facts, group table). The threshold optimizer outputs decisions,
    not scores, so it has no ROC-AUC, PR-AUC or Brier score.
    """
    truth = frame[TARGET_NAME]
    flags = variant_flags(variant, frame, groups, config)
    if variant["name"] == THRESHOLD_OPTIMIZER:
        facts = evaluate.decision_metrics(truth, flags)
    else:
        scores = train.dropout_scores(variant["scorer"], frame, variant["columns"])
        facts = evaluate.classification_metrics(truth, scores, variant["thresholds"]["high"])

    group_table, gaps = fairness.audit(truth, flags, groups, config)
    facts["gaps"] = gaps
    facts["worst_fnr_gap"], facts["worst_fnr_gap_attribute"] = fairness.worst_gap(gaps, "fnr_gap")
    facts["worst_selection_rate_gap"], facts["worst_selection_rate_gap_attribute"] = (
        fairness.worst_gap(gaps, "selection_rate_gap")
    )
    return facts, group_table


def prepare_model(model_key, splits, validation_groups, config):
    """Build the three fairness variants and choose one, on validation only."""
    validation = splits["validation"]
    sensitive_columns = config["fairness"]["sensitive_columns"]
    variants = {
        BASELINE: build_variant(model_key, BASELINE, [], splits, config),
        NO_SENSITIVE: build_variant(model_key, NO_SENSITIVE, sensitive_columns, splits, config),
    }
    # The optimizer targets the attribute where the baseline's gap is largest.
    baseline_facts, _ = measure_variant(variants[BASELINE], validation, validation_groups, config)
    optimizer_attribute = baseline_facts["worst_fnr_gap_attribute"]
    variants[THRESHOLD_OPTIMIZER] = build_optimizer_variant(
        variants[BASELINE], optimizer_attribute, validation, validation_groups, config
    )

    validation_facts = {}
    for name, variant in variants.items():
        validation_facts[name], _ = measure_variant(variant, validation, validation_groups, config)
    worst_gaps = {name: facts["worst_fnr_gap"] for name, facts in validation_facts.items()}
    chosen, reason = fairness.choose_variant(worst_gaps, config)
    return {
        "variants": variants,
        "validation": validation_facts,
        "chosen": chosen,
        "choice_reason": reason,
        "optimizer_attribute": optimizer_attribute,
    }


# ==========================================================================
# Stage 3: freeze the choices
# ==========================================================================
def save_final_models(prepared, config, models_dir):
    """Save the chosen variant of each model for the app."""
    for model_key, model in prepared.items():
        final = model["variants"][model["chosen"]]
        bundle = {
            "model_key": model_key,
            "model_version": config["model_version"],
            "variant": final["name"],
            "algorithm": final["algorithm"],
            "columns": final["columns"],
            "pipeline": final["pipeline"],
            "scorer": final["scorer"],
            "calibrated": final["calibration"]["calibrated"],
        }
        train.save_bundle(bundle, scoring.bundle_path(model_key, models_dir))


def store_thresholds(prepared, config):
    """Write the derived thresholds to config.yaml and log any change."""
    changes = {}
    for model_key, model in prepared.items():
        new = model["variants"][model["chosen"]]["thresholds"]
        old = tiering.thresholds_from_config(config, model_key)
        if new != old:
            tiering.store_thresholds_in_config(model_key, new)
            changes[f"thresholds_{model_key}"] = {"from": old, "to": new}
    if changes:
        connection = audit.connect()
        audit.record_change(
            connection,
            reviewer_role="Model owner (run_all.py)",
            what_changed=changes,
            reason="Thresholds derived from the validation split by the recall rule.",
            model_version=config["model_version"],
        )
        connection.close()
        print(f"config.yaml thresholds updated and logged: {changes}")


# ==========================================================================
# Stage 4: the one look at the test split
# ==========================================================================
def evaluate_on_test(model, test, test_groups, config):
    """Measure every variant on the test split; nothing is changed afterwards."""
    truth = test[TARGET_NAME]
    variant_facts, group_tables = {}, {}
    for name, variant in model["variants"].items():
        variant_facts[name], group_tables[name] = measure_variant(variant, test, test_groups, config)

    final = model["variants"][model["chosen"]]
    scores = train.dropout_scores(final["scorer"], test, final["columns"])
    headline = dict(variant_facts[model["chosen"]])
    headline["confidence_intervals"] = evaluate.bootstrap_intervals(
        truth, scores, final["thresholds"]["high"], config
    )
    headline["calibration_error"] = evaluate.calibration_error(
        truth, scores, config["calibration"]["n_bins"]
    )
    tiers = tiering.tier_table(scores, final["thresholds"], config["tiering"]["uncertainty_band"])
    headline["tier_counts"] = {tier: int((tiers["tier"] == tier).sum()) for tier in tiering.TIERS}
    headline["uncertain_count"] = int(tiers["uncertain"].sum())
    headline["review_queue_size"] = int(tiers["in_review_queue"].sum())
    headline["majority_baseline_accuracy"] = float(1.0 - truth.mean())
    return {
        "headline": headline,
        "variants": variant_facts,
        "group_tables": group_tables,
        "scores": scores,
        "truth": truth.to_numpy(),
    }


# ==========================================================================
# Stage 5: explanations, monitoring, tables and figures
# ==========================================================================
def explain_models(prepared, splits, demo_cohort, config):
    """Global importance (validation) and the sensitive-reason count (demo cohort)."""
    facts, tables = {}, {}
    for model_key, model in prepared.items():
        final = model["variants"][model["chosen"]]
        columns = final["columns"]
        explainer = explain.build_explainer(final["pipeline"], splits["train"], columns)
        tables[model_key] = explain.global_importance(
            final["pipeline"], explainer, splits["validation"], columns, config
        )
        facts[model_key] = {
            "method": tables[model_key]["method"].iloc[0],
            "top_five_columns": tables[model_key]["label"].head(5).tolist(),
            "cohort_size": int(len(demo_cohort)),
        }
        if explainer is not None:
            contributions = explain.contributions_by_column(
                final["pipeline"], explainer, demo_cohort, columns, config
            )
            facts[model_key]["students_with_sensitive_top_reason"] = (
                explain.count_students_with_sensitive_reason(
                    contributions, config["fairness"]["sensitive_columns"]
                )
            )
    return facts, tables


def monitor_batches(prepared, splits, codebooks, config):
    """PSI and fairness gaps for the held-out batch and the shifted batch."""
    reference = monitor.build_reference(
        splits["train"], features.feature_columns(config, "B"), config
    )
    held_out = splits["test"]
    batches = [
        {
            "key": "held_out_batch",
            "name": "Held-out batch (not shifted)",
            "description": "The held-out split, standing in for the next cohort.",
            "frame": held_out,
        },
        {
            "key": "shifted_batch",
            "name": "Deliberately shifted batch",
            "description": (
                "The same students with a documented shift applied (older, higher "
                "unemployment, more overdue fees; sizes in config.yaml) to show an alert."
            ),
            "frame": monitor.make_shifted_batch(held_out, config),
        },
    ]
    for batch in batches:
        batch["psi_table"] = monitor.psi_table(reference, batch["frame"], config)
        groups = fairness.describe_groups(batch["frame"], config, codebooks)
        batch["fairness_gaps"] = {}
        for model_key, model in prepared.items():
            final = model["variants"][model["chosen"]]
            facts, _ = measure_variant(final, batch["frame"], groups, config)
            batch["fairness_gaps"][model_key] = facts["gaps"]
    return batches


def tradeoff_table(prepared, test_results):
    """One row per model and variant: performance against both fairness gaps."""
    rows = []
    for model_key, model in prepared.items():
        for name in model["variants"]:
            validation = model["validation"][name]
            test = test_results[model_key]["variants"][name]
            rows.append(
                {
                    "model": model_key,
                    "variant": name,
                    "deployed": "yes" if name == model["chosen"] else "no",
                    "validation_worst_fnr_gap": validation["worst_fnr_gap"],
                    "recall": test["recall"],
                    "precision": test["precision"],
                    "f1": test["f1"],
                    "roc_auc": test.get("roc_auc", float("nan")),
                    "worst_fnr_gap": test["worst_fnr_gap"],
                    "worst_fnr_gap_attribute": test["worst_fnr_gap_attribute"],
                    "worst_selection_rate_gap": test["worst_selection_rate_gap"],
                    "worst_selection_rate_gap_attribute": test["worst_selection_rate_gap_attribute"],
                }
            )
    return pd.DataFrame(rows)


def gaps_table(variant_facts):
    """Attribute by variant: the FNR gap and the selection-rate gap on test."""
    rows = []
    for name, facts in variant_facts.items():
        for attribute, gaps in facts["gaps"].items():
            rows.append(
                {
                    "attribute": attribute,
                    "variant": name,
                    "fnr_gap": float("nan") if gaps["fnr_gap"] is None else gaps["fnr_gap"],
                    "selection_rate_gap": (
                        float("nan") if gaps["selection_rate_gap"] is None else gaps["selection_rate_gap"]
                    ),
                    "groups_judged": gaps["groups_judged"],
                    "groups_too_small": gaps["groups_too_small"],
                }
            )
    return pd.DataFrame(rows)


def performance_table(test_results):
    """Headline test metrics with their 95% bootstrap intervals."""
    rows = []
    for metric in evaluate.HEADLINE_METRICS:
        row = {"metric": metric}
        for model_key, result in test_results.items():
            value = result["headline"][metric]
            low, high = result["headline"]["confidence_intervals"][metric]
            row[f"model_{model_key}"] = f"{value:.3f} [{low:.3f}, {high:.3f}]"
        rows.append(row)
    return pd.DataFrame(rows)


def selection_table(prepared, fee_variant):
    """Validation metrics of every candidate, for every feature set tried."""
    rows = []
    variants = [(key, model["variants"][name]) for key, model in prepared.items()
                for name in (BASELINE, NO_SENSITIVE)]
    variants.append(("A", fee_variant))
    for model_key, variant in variants:
        for candidate, metrics in variant["candidates_validation"].items():
            rows.append(
                {
                    "model": model_key,
                    "feature_set": variant["name"],
                    "columns": len(variant["columns"]),
                    "candidate": candidate,
                    "validation_roc_auc": metrics["roc_auc"],
                    "validation_pr_auc": metrics["pr_auc"],
                    "chosen": "yes" if candidate == variant["algorithm"] else "no",
                }
            )
    return pd.DataFrame(rows)


def fee_timing_facts(with_fees, without_fees, splits, config):
    """Model A with and without the two fee columns (risk R6).

    If the score depends heavily on fee status, and fee status is recorded
    after enrolment, Model A's "at enrolment" performance would be inflated.
    """
    facts = {"columns_removed": config["timing_caveat_columns"]}
    for label, variant in (("with_fee_columns", with_fees), ("without_fee_columns", without_fees)):
        facts[label] = {"feature_count": len(variant["columns"])}
        for split_name in ("validation", "test"):
            frame = splits[split_name]
            scores = train.dropout_scores(variant["scorer"], frame, variant["columns"])
            metrics = evaluate.classification_metrics(
                frame[TARGET_NAME], scores, variant["thresholds"]["high"]
            )
            facts[label][split_name] = {
                name: metrics[name] for name in ("roc_auc", "pr_auc", "recall", "precision")
            }
    for split_name in ("validation", "test"):
        facts[f"roc_auc_drop_without_fees_{split_name}"] = (
            facts["with_fee_columns"][split_name]["roc_auc"]
            - facts["without_fee_columns"][split_name]["roc_auc"]
        )
    return facts


def fee_timing_table(facts):
    """The fee-timing check as a small table."""
    rows = []
    for label in ("with_fee_columns", "without_fee_columns"):
        for split_name in ("validation", "test"):
            rows.append({"model_a": label, "split": split_name,
                         "features": facts[label]["feature_count"], **facts[label][split_name]})
    return pd.DataFrame(rows)


def model_facts(model, test_result, splits, config):
    """Everything metrics.json records about one deployed model."""
    final = model["variants"][model["chosen"]]
    validation = dict(model["validation"][model["chosen"]])
    validation.pop("gaps")
    headline = dict(test_result["headline"])
    headline.pop("gaps")
    return {
        "deployed_variant": model["chosen"],
        "algorithm": final["algorithm"],
        "algorithm_selection_reason": final["selection_reason"],
        "features_allowed": len(features.feature_columns(config, final["model_key"])),
        "features_used": len(final["columns"]),
        "candidates_validation": final["candidates_validation"],
        "calibration": final["calibration"],
        "thresholds": final["thresholds"],
        "validation": validation,
        "test": headline,
    }


def fairness_facts(model, test_result, config):
    """Everything metrics.json records about one model's fairness audit."""
    target = config["fairness"]["fnr_gap_target"]
    deployed_gaps = test_result["variants"][model["chosen"]]["gaps"]
    above = [name for name, gaps in deployed_gaps.items()
             if gaps["fnr_gap"] is not None and gaps["fnr_gap"] > target]
    not_judged = [name for name, gaps in deployed_gaps.items() if gaps["fnr_gap"] is None]
    return {
        "chosen_variant": model["chosen"],
        "choice_reason": model["choice_reason"],
        "optimizer_attribute": model["optimizer_attribute"],
        "fnr_gap_target": target,
        "validation": model["validation"],
        "test": test_result["variants"],
        "deployed_test_target_met": len(above) == 0,
        "deployed_test_attributes_above_target": above,
        "deployed_test_attributes_not_judged": not_judged,
    }


def sanity_checks(metrics):
    """The brief's bug-catching heuristics. They are reported, never tuned to."""
    models = metrics["models"]
    test_aucs = {key: facts["test"]["roc_auc"] for key, facts in models.items()}
    validation_aucs = {key: facts["validation"]["roc_auc"] for key, facts in models.items()}
    checks = {
        "trained_models_beat_majority_baseline_on_validation": True,  # enforced in stage 2
        "model_b_beats_model_a_on_validation_roc_auc": validation_aucs["B"] > validation_aucs["A"],
        "no_test_roc_auc_above_leakage_alarm": max(test_aucs.values()) <= LEAKAGE_ALARM_AUC,
        "leakage_alarm_roc_auc": LEAKAGE_ALARM_AUC,
        "validation_minus_test_roc_auc": {
            key: validation_aucs[key] - test_aucs[key] for key in models
        },
    }
    if not checks["model_b_beats_model_a_on_validation_roc_auc"]:
        print("SANITY WARNING: Model B does not beat Model A - check the feature lists.")
    if not checks["no_test_roc_auc_above_leakage_alarm"]:
        print("SANITY WARNING: a test ROC-AUC is above 0.98 - investigate leakage.")
    return checks


def write_figures(prepared, test_results, importance_tables, batches, config, figures_dir):
    """Regenerate every figure as a 300 dpi PNG."""
    curves = {key: (result["truth"], result["scores"]) for key, result in test_results.items()}
    reporting.plot_architecture(figures_dir / "system_architecture.png")
    evaluate.plot_roc_and_pr_curves(curves, figures_dir / "roc_pr_curves.png")
    evaluate.plot_calibration_curve(
        curves, config["calibration"]["n_bins"], figures_dir / "calibration_curve.png"
    )
    evaluate.plot_confusion_matrices(
        {key: result["headline"]["confusion_matrix"] for key, result in test_results.items()},
        figures_dir / "confusion_matrices.png",
    )
    for model_key, result in test_results.items():
        fairness.plot_fnr_by_group(
            result["group_tables"], model_key, figures_dir / f"fairness_fnr_by_group_{model_key}.png"
        )
    fairness.plot_tradeoff(
        tradeoff_table(prepared, test_results),
        config["fairness"]["fnr_gap_target"],
        figures_dir / "fairness_tradeoff.png",
    )
    explain.plot_global_importance(importance_tables, figures_dir / "feature_importance.png")
    shifted = next(batch for batch in batches if batch["key"] == "shifted_batch")
    monitor.plot_psi(shifted["psi_table"], config, figures_dir / "psi_shifted_batch.png")


def write_tables(prepared, fee_variant, fee_facts, test_results, importance_tables, batches,
                 tables_dir):
    """Regenerate every result table as CSV and Markdown."""
    reporting.write_table(selection_table(prepared, fee_variant), tables_dir, "model_selection")
    reporting.write_table(performance_table(test_results), tables_dir, "performance_test")
    reporting.write_table(tradeoff_table(prepared, test_results), tables_dir, "fairness_tradeoff")
    reporting.write_table(fee_timing_table(fee_facts), tables_dir, "fee_timing_check")
    for model_key, result in test_results.items():
        chosen = prepared[model_key]["chosen"]
        reporting.write_table(
            result["group_tables"][chosen], tables_dir, f"fairness_groups_{model_key}"
        )
        reporting.write_table(
            gaps_table(result["variants"]), tables_dir, f"fairness_gaps_{model_key}"
        )
        reporting.write_table(
            importance_tables[model_key], tables_dir, f"feature_importance_{model_key}", digits=4
        )
    for batch in batches:
        reporting.write_table(batch["psi_table"], tables_dir, f"psi_{batch['key']}")


# ==========================================================================
# The pipeline
# ==========================================================================
def run_pipeline(output_root=REPO_ROOT, update_config=True):
    """Run every stage and return the metrics dictionary.

    `output_root` is where models/ and reports/ are written. Tests pass a
    temporary folder and `update_config=False` so they never touch the real
    config.yaml or audit log.
    """
    config = load_config()
    reports_dir = output_root / "reports"
    tables_dir, figures_dir = reports_dir / "tables", reports_dir / "figures"
    np.random.seed(config["seed"])  # belt and braces: every step also takes the seed

    print("Stage 1/5: data")
    splits, codebooks, data_facts = prepare_data(config, tables_dir)
    validation_groups = fairness.describe_groups(splits["validation"], config, codebooks)

    print("Stage 2/5: train and choose on the validation split")
    prepared = {
        model_key: prepare_model(model_key, splits, validation_groups, config)
        for model_key in features.MODEL_KEYS
    }
    fee_variant = build_variant(
        "A", WITHOUT_FEES, config["timing_caveat_columns"], splits, config
    )

    print("Stage 3/5: freeze the choices")
    save_final_models(prepared, config, output_root / "models")
    if update_config:
        store_thresholds(prepared, config)

    print("Stage 4/5: the one look at the test split")
    test = splits["test"]
    test_groups = fairness.describe_groups(test, config, codebooks)
    test_results = {
        model_key: evaluate_on_test(model, test, test_groups, config)
        for model_key, model in prepared.items()
    }
    fee_facts = fee_timing_facts(prepared["A"]["variants"][BASELINE], fee_variant, splits, config)

    print("Stage 5/5: explanations, monitoring, tables and figures")
    demo_cohort = scoring.build_demo_cohort(test)
    explanation_facts, importance_tables = explain_models(prepared, splits, demo_cohort, config)
    batches = monitor_batches(prepared, splits, codebooks, config)
    monitor.write_monitoring_report(reports_dir / "monitoring.md", batches, config)

    metrics = {
        "run": reporting.environment_info(config),
        "data": data_facts,
        "models": {
            key: model_facts(prepared[key], test_results[key], splits, config) for key in prepared
        },
        "fairness": {
            key: fairness_facts(prepared[key], test_results[key], config) for key in prepared
        },
        "fee_timing_check": fee_facts,
        "explanations": explanation_facts,
        "monitoring": {batch["key"]: monitor.summarise(batch["psi_table"]) for batch in batches},
    }
    metrics["sanity_checks"] = sanity_checks(metrics)

    metrics["settings"] = settings_facts(config)

    write_tables(prepared, fee_variant, fee_facts, test_results, importance_tables, batches,
                 tables_dir)
    write_figures(prepared, test_results, importance_tables, batches, config, figures_dir)
    written = write_documents(metrics, config, output_root)
    print(f"Wrote reports/metrics.json, tables, figures and {len(written)} document(s) from templates.")
    return metrics


# ==========================================================================
# Documents: governance files, README and viva notes, filled from the metrics
# ==========================================================================
def settings_facts(config):
    """The project choices from config.yaml that the documents quote.

    Copying them into the metrics keeps reports/metrics.json the one place
    every number in a document comes from.
    """
    return {
        "split": config["split"],
        "rare_category_min_count": config["rare_category_min_count"],
        "min_auc_gain_for_tree_ensemble": config["model_selection"]["min_auc_gain_for_tree_ensemble"],
        "max_calibration_error": config["calibration"]["max_calibration_error"],
        "bootstrap_samples": config["evaluation"]["bootstrap_samples"],
        "confidence_level": config["evaluation"]["confidence_level"],
        "high_min_validation_recall": config["tiering"]["high_min_validation_recall"],
        "medium_min_validation_recall": config["tiering"]["medium_min_validation_recall"],
        "uncertainty_band": config["tiering"]["uncertainty_band"],
        "sensitive_columns": config["fairness"]["sensitive_columns"],
        "age_bin_labels": config["fairness"]["age_bin_labels"],
        "min_group_size": config["fairness"]["min_group_size"],
        "fnr_gap_target": config["fairness"]["fnr_gap_target"],
        "psi_bins": config["monitoring"]["n_bins"],
        "psi_warning": config["monitoring"]["psi_warning"],
        "psi_alert": config["monitoring"]["psi_alert"],
        "shifted_batch": config["monitoring"]["shifted_batch"],
        "risk_accept_max_score": config["risk_register"]["accept_max_score"],
        "risk_sign_off_max_score": config["risk_register"]["sign_off_max_score"],
        "advising_roles": config["roles"]["advising"],
        "accountable_roles": config["roles"]["accountable"],
        "may_re_enable_roles": config["roles"]["may_re_enable"],
        "intended_use": config["intended_use"],
        "prohibited_uses": config["prohibited_uses"],
    }


def write_documents(metrics, config, output_root):
    """Score the risk register, save the metrics, then fill every template.

    The order matters: the register quotes measured results, and the other
    documents quote the register's scores.
    """
    written = []
    register_source = TEMPLATES_DIR / "governance" / "risk_register.csv"
    if register_source.exists():
        register = risk.build_register(register_source, metrics, config)
        metrics["risk_register"] = risk.register_facts(register)
        risk.write_register(register, config, output_root / "governance")
        written += ["governance/risk_register.csv", "governance/risk_register.md"]
    reporting.write_metrics(metrics, output_root / "reports" / "metrics.json")
    written += reporting.render_all_templates(metrics, output_root, TEMPLATES_DIR)
    return written


def refresh_documents():
    """Re-fill the documents from the saved metrics, without retraining anything."""
    config = load_config()
    metrics = reporting.load_metrics(REPO_ROOT / "reports" / "metrics.json")
    metrics["settings"] = settings_facts(config)
    written = write_documents(metrics, config, REPO_ROOT)
    print(f"Re-filled {len(written)} document(s) from reports/metrics.json.")


def print_summary(metrics):
    """Print the headline results so a run ends with something readable."""
    for model_key, facts in metrics["models"].items():
        test = facts["test"]
        print(
            f"Model {model_key} ({facts['deployed_variant']}, {facts['algorithm']}): "
            f"test ROC-AUC {test['roc_auc']:.3f}, recall {test['recall']:.3f}, "
            f"precision {test['precision']:.3f}, worst FNR gap {test['worst_fnr_gap']:.3f} "
            f"({test['worst_fnr_gap_attribute']})"
        )


if __name__ == "__main__":
    if "--docs-only" in sys.argv:
        refresh_documents()
    else:
        print_summary(run_pipeline())
