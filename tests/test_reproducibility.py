"""Reproducibility: two runs with the same seed write the same numbers (step 9)."""

import copy

import run_all
from src import reporting

EXPECTED_FIGURES = {
    "system_architecture.png",
    "roc_pr_curves.png",
    "calibration_curve.png",
    "confusion_matrices.png",
    "fairness_fnr_by_group_A.png",
    "fairness_fnr_by_group_B.png",
    "fairness_tradeoff.png",
    "feature_importance.png",
    "psi_shifted_batch.png",
}


def without_run_stamp(metrics):
    """Drop the only two values that may differ between identical runs."""
    comparable = copy.deepcopy(metrics)
    del comparable["run"]["timestamp_utc"]
    del comparable["run"]["git_commit"]
    return comparable


def test_two_runs_with_the_same_seed_write_identical_metric_values(tmp_path):
    first_root, second_root = tmp_path / "first", tmp_path / "second"
    run_all.run_pipeline(output_root=first_root, update_config=False)
    run_all.run_pipeline(output_root=second_root, update_config=False)

    first = reporting.load_metrics(first_root / "reports" / "metrics.json")
    second = reporting.load_metrics(second_root / "reports" / "metrics.json")
    assert without_run_stamp(first) == without_run_stamp(second)

    # The environment needed to repeat the run is recorded.
    run = first["run"]
    assert run["seed"] == 42
    assert run["python_version"]
    assert run["git_commit"]
    assert {"scikit-learn", "fairlearn", "shap", "pandas"} <= set(run["package_versions"])

    # Every figure in the brief is produced, and the tables are identical too.
    figures = {path.name for path in (first_root / "reports" / "figures").iterdir()}
    assert figures == EXPECTED_FIGURES
    for table in (first_root / "reports" / "tables").glob("*.csv"):
        other = second_root / "reports" / "tables" / table.name
        assert table.read_text(encoding="utf-8") == other.read_text(encoding="utf-8"), table.name
    assert (first_root / "reports" / "monitoring.md").read_text(encoding="utf-8") == (
        second_root / "reports" / "monitoring.md"
    ).read_text(encoding="utf-8")


def test_sanity_checks_from_the_brief_hold(built_artifacts):
    metrics = reporting.load_metrics(run_all.REPO_ROOT / "reports" / "metrics.json")
    checks = metrics["sanity_checks"]
    assert checks["trained_models_beat_majority_baseline_on_validation"] is True
    assert checks["model_b_beats_model_a_on_validation_roc_auc"] is True
    assert checks["no_test_roc_auc_above_leakage_alarm"] is True
    for facts in metrics["models"].values():
        assert facts["validation"]["recall"] >= 0.80  # the recall floor held on validation
