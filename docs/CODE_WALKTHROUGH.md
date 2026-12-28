<!-- GENERATED FILE. Edit templates/docs/CODE_WALKTHROUGH.md and run `python run_all.py --docs-only`; numbers come from reports/metrics.json. -->
# Code walkthrough

A plain-language tour of the repository, in the order the data flows. For
each file: what it does, why it exists in the governance design, the
functions worth opening, and the tests that check it.

## The big picture

```
UCI dataset -> data gate -> Models A and B -> tiers -> advisor decides
                  |              |              |           |
            schema check    fairness audit   reasons    audit log
```

- The automated part ends at a **score and a suggested tier**. A person takes every action.
- One command, `python run_all.py`, rebuilds every model, table, figure and number.
- Every number in a document comes from `reports/metrics.json`. Documents are filled in from the files in `templates/`.
- Settings live in `config.yaml`, so a reviewer can see every project choice in one place.

Figure: `reports/figures/system_architecture.png`.

## How one number travels

1. `run_all.py` computes it and puts it in the `metrics` dictionary.
2. `src/reporting.py` writes that dictionary to `reports/metrics.json`.
3. A template such as `templates/governance/model_card.md` holds a placeholder: a path into the metrics between double curly braces.
4. `reporting.render_all_templates` replaces the placeholder and writes `governance/model_card.md`.
5. If the path does not exist, the run stops with an error. A document can never show a blank or a stale number.

To change the wording of a document, edit the file in `templates/` and run
`python run_all.py --docs-only`.

## `config.yaml`

**What.** Seed, split sizes, the column groups, feature sets A and B, the
forbidden second-semester group, model settings, calibration rule, tier
rules, fairness settings, monitoring bands, risk acceptance rule, roles, the
kill switch `model_enabled`, intended and prohibited uses.

**Why.** Governance choices are data, not code. The timing split between
Model A and Model B is written here, where it can be read and reviewed.

**Note.** The four tier thresholds in this file are written by `run_all.py`.
Do not edit them by hand.

## `src/config.py`

- `load_config` reads the file.
- `set_config_value` changes one value in place and keeps the comments. It refuses a key that is missing or appears twice. The kill switch and the thresholds use it.
- Tests: `tests/test_tiering.py` (`test_thresholds_round_trip_through_config_and_keep_comments`, `test_config_writer_refuses_an_unknown_or_repeated_key`).

## `src/data.py` - the data gate (build step 1)

**What.** Downloads the dataset once and caches it in `data/raw/`; checks the
schema; builds the binary target; makes the 60/20/20 split.

**Why.** A model must not be trained on data that is not what the project
thinks it is. The gate fails loudly instead of guessing.

- `download_raw_data`, `load_raw_data`: fetch with `ucimlrepo`, then reuse the cached file.
- `check_schema`: every expected column present, no unexpected ones, no missing values, class counts as published. Raises `SchemaError`.
- `parse_codebook`, `load_codebooks`: turn the UCI descriptions into code-to-label tables, so the app can say "Course: Nursing" instead of a number.
- `build_binary_target`: dropout = 1, graduate = 0, "enrolled" rows removed, labels compared case-insensitively.
- `split_data`: stratified, one seed from `config.yaml`.
- Run it by itself with `python -m src.data`; it prints the real column names and codings.
- Tests: `tests/test_data.py`.

## `src/features.py` - feature sets and preprocessing (build step 2)

**What.** Decides which columns a model may see, and prepares them.

**Why.** This is the leakage control. `feature_columns` raises an error if a
second-semester column is ever in a feature set, so the rule cannot be broken
by editing a list carelessly.

- `feature_columns(config, model_key, exclude=())`: the columns for Model A or B, minus any excluded ones (used for the no-sensitive-columns variant and the fee-timing check).
- `build_preprocessor`: one-hot encoding for the category-code columns, with rare codes grouped into "other" using the training split only; scaling for the numeric columns.
- Tests: `tests/test_features.py`.

## `src/train.py` - candidate models (build step 2)

**What.** Trains a majority-class baseline, a logistic regression and a
random forest, each as one scikit-learn pipeline (preprocessing + model).

**Why.** The baseline shows what "no model" scores. The written selection
rule in `choose_algorithm` keeps the simpler model unless the forest is
clearly better on validation, because a simpler model is easier to explain.

- `make_estimators`: class weights handle the imbalance; nothing is resampled.
- `choose_algorithm`: the rule, returning the choice and a sentence that says why.
- `dropout_scores`: the score for class 1, used everywhere.
- `save_bundle`, `load_bundle`: the saved model with its columns, version and variant.
- Tests: `tests/test_train.py`.

## `src/evaluate.py` - performance and calibration (build step 3)

- `classification_metrics`: accuracy, precision, recall, F1, ROC-AUC, PR-AUC, confusion matrix and Brier score, checked against a hand-computed example.
- `calibration_error`, `calibrate_if_needed`: measures calibration on validation and calibrates only when the error is above the limit in `config.yaml`.
- `bootstrap_intervals`: resamples the test split to give confidence intervals.
- Plots: ROC and precision-recall curves, calibration curve, confusion matrices.
- Tests: `tests/test_evaluate.py`.

## `src/fairness.py` - group metrics and mitigation (build step 4)

**What.** Measures error rates per group and compares three variants.

**Why.** Risk R1: a model can be accurate overall and still miss one group
far more often.

- `describe_groups`: turns sensitive columns into readable groups (age bands, "male"/"female", code labels).
- `group_table`: Fairlearn's `MetricFrame` gives recall, false negative rate, false positive rate, selection rate and group size. Groups under the size limit are marked not judged. A group with no dropouts gets no false negative rate.
- `audit`: the long table plus the two gaps per attribute.
- `fit_threshold_optimizer`, `threshold_optimizer_flags`: Fairlearn's `ThresholdOptimizer` with a fixed random state.
- `choose_variant`: the written rule. Only variants with one threshold for everybody can be chosen automatically.
- Tests: `tests/test_fairness.py`, including a toy example worked out by hand.

## `src/explain.py` - explanations (build step 5)

- `PLAIN_LABELS`: every model column has a label an advisor can read.
- `build_explainer`, `contributions_by_column`: SHAP values, added back together per original column. If SHAP is not installed, `global_importance` falls back to permutation importance.
- `top_reasons`: the five columns that moved one student's score most, with direction and a flag for sensitive attributes.
- `count_students_with_sensitive_reason`: the count shown on the Fairness page.
- Tests: `tests/test_explain.py`.

## `src/tiering.py` - score to tier (build step 6)

- `highest_threshold_with_recall`, `choose_thresholds`: the highest threshold that still catches the required share of dropouts on validation.
- `assign_tier`: Low, Medium or High.
- `is_uncertain`: within the band around the High threshold.
- `tier_table`: score, tier, uncertainty flag and whether the student goes into the review queue.
- `store_thresholds_in_config`, `thresholds_from_config`.
- Tests: `tests/test_tiering.py`, with scores at, just below and just above each threshold.

## `src/audit.py` - the append-only log (build step 7)

**What.** One SQLite table for scoring events, advisor decisions and changes.

**Why.** Risk R8: a decision about a student must be reconstructible later.

- `SCHEMA`: the table, two triggers that block `UPDATE` and `DELETE`, and a `CHECK` rule that refuses an override with no reason.
- `hash_input_row`: a fingerprint of the exact inputs, so the log proves what the model saw without storing the row.
- `record_score`, `record_decision`, `record_change`, `read_log`, `override_rate`.
- `is_override`: "no action" on a High-tier student.
- Tests: `tests/test_audit.py`.

## `src/scoring.py` - scoring a cohort (extra module)

Not in the brief's file list. It holds the one function the app and the tests
both need, so the kill switch is checked in exactly one place.

- `model_is_enabled`: reads the kill switch. Anything other than a clear "true" counts as off.
- `build_demo_cohort`: the held-out students with generated IDs.
- `score_cohort`: returns `None` when the model is disabled, before any score is computed. Otherwise scores, tiers, reasons and input hashes, and it logs each student once.
- Tests: `tests/test_audit.py` (kill switch and cohort tests).

## `src/monitor.py` - drift and fairness on new batches (build step 8)

- `build_reference`: bin edges fixed from the training data.
- `population_stability_index`, `psi_table`, `status_for`: the index per feature and its band.
- `make_shifted_batch`: a documented, seeded shift that shows an alert firing.
- `write_monitoring_report`: writes `reports/monitoring.md`, with the fairness gaps recomputed on each batch.
- Tests: `tests/test_monitor.py`.

## `src/risk.py` - the risk register (extra module)

- `risk_score`: likelihood times impact.
- `acceptance_band`: accepted, needs sign-off, or not acceptable, by the limits in `config.yaml`.
- `build_register`: reads `templates/governance/risk_register.csv`, fills in measured numbers, computes scores, and refuses an owner that is not a role.
- Tests: `tests/test_risk.py`.

## `src/reporting.py` - tables, figures, metrics and templates (extra module)

- Shared chart style, `save_figure` at 300 dpi, `plot_architecture`.
- `write_table`: every table as CSV and Markdown.
- `environment_info`: Python and package versions, seed, commit hash.
- `render_template`, `render_all_templates`: the placeholder mechanism described above.

## `run_all.py` - one command (build step 9)

Five stages, printed as they run:

1. **Data.** Load, check, split.
2. **Train and choose on validation.** For each model and each variant: train the candidates, choose the algorithm, calibrate if needed, choose thresholds, measure the fairness gaps, choose the variant.
3. **Freeze.** Save the models; write the thresholds to `config.yaml` and log the change.
4. **The one look at the test split.** Evaluate everything, once.
5. **Explain, monitor, report.** Importance, monitoring report, tables, figures, the risk register, `metrics.json`, documents.

`python run_all.py --docs-only` repeats only the last part.

## `app/app.py` - the Streamlit prototype

- `sidebar`: page, role, Model A or B (with what each may see), and the kill switch.
- `scored_cohort`: scores once per session, or returns nothing when the model is disabled.
- One function per page: `page_overview`, `page_review_queue`, `page_student_detail`, `page_fairness`, `page_performance`, `page_monitoring`, `page_audit_log`, `page_governance`.
- `decision_form`: an override with no reason is caught and shown as an error; nothing is recorded.
- `refuse_student_level_view`: roles outside advising get no student score.
- Tests: `tests/test_app.py`, using Streamlit's `AppTest`.

## `tests/`

Run with `pytest`. On a fresh clone the first run downloads the dataset and
runs the pipeline once.

| File | What it protects |
| --- | --- |
| `tests/test_data.py` | Schema check, row counts, target, splits |
| `tests/test_features.py` | Leakage rules |
| `tests/test_train.py` | Candidates, baseline comparison, selection rule |
| `tests/test_evaluate.py` | Metrics against hand-computed values, calibration, intervals |
| `tests/test_fairness.py` | Group metrics against a hand-computed toy example, small groups, variant rule |
| `tests/test_explain.py` | Labels, top reasons, sensitive count, fallback |
| `tests/test_tiering.py` | Threshold edges, uncertainty band, recall floor |
| `tests/test_audit.py` | Append-only log, override rule, kill switch |
| `tests/test_monitor.py` | Stability index, bands, shifted and unshifted batches |
| `tests/test_risk.py` | Scoring rule, acceptance bands, owners are roles |
| `tests/test_docs.py` | Every file a document points to exists; wording rules |
| `tests/test_app.py` | Every page loads; kill switch; override; role limits |
| `tests/test_reproducibility.py` | Two runs with one seed give identical numbers |
