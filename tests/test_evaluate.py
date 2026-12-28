"""Tests for performance metrics, calibration and bootstrap (build step 3)."""

import numpy as np
import pytest

from src import evaluate, features, reporting, train
from src.data import TARGET_NAME


def test_metrics_match_a_hand_computed_example():
    # 4 dropouts (1) and 4 graduates (0). At threshold 0.5:
    # flagged = scores >= 0.5 -> TP=3, FN=1, FP=1, TN=3.
    truth = [1, 1, 1, 1, 0, 0, 0, 0]
    scores = [0.9, 0.8, 0.5, 0.2, 0.6, 0.4, 0.3, 0.1]
    metrics = evaluate.classification_metrics(truth, scores, threshold=0.5)

    assert metrics["confusion_matrix"] == {
        "true_negative": 3,
        "false_positive": 1,
        "false_negative": 1,
        "true_positive": 3,
    }
    assert metrics["accuracy"] == pytest.approx(6 / 8)
    assert metrics["precision"] == pytest.approx(3 / 4)
    assert metrics["recall"] == pytest.approx(3 / 4)
    assert metrics["f1"] == pytest.approx(3 / 4)
    # 16 dropout/graduate pairs; the dropout scores higher in 12 of them.
    assert metrics["roc_auc"] == pytest.approx(12 / 16)
    # Brier score = mean squared gap between score and outcome.
    assert metrics["brier"] == pytest.approx(1.56 / 8)


def test_metrics_agree_with_scikit_learn_on_random_data():
    from sklearn import metrics as sk

    generator = np.random.default_rng(3)
    truth = generator.integers(0, 2, size=400)
    scores = np.clip(truth * 0.3 + generator.random(400) * 0.7, 0, 1)
    flagged = scores >= 0.45
    ours = evaluate.classification_metrics(truth, scores, threshold=0.45)

    assert ours["accuracy"] == pytest.approx(sk.accuracy_score(truth, flagged))
    assert ours["precision"] == pytest.approx(sk.precision_score(truth, flagged))
    assert ours["recall"] == pytest.approx(sk.recall_score(truth, flagged))
    assert ours["f1"] == pytest.approx(sk.f1_score(truth, flagged))
    assert ours["brier"] == pytest.approx(sk.brier_score_loss(truth, scores))


def test_calibration_error_is_zero_for_perfectly_calibrated_scores():
    # Ten students with score 0.2 (two drop out) and ten with 0.8 (eight drop out).
    scores = [0.2] * 10 + [0.8] * 10
    truth = [1, 1] + [0] * 8 + [1] * 8 + [0, 0]
    assert evaluate.calibration_error(truth, scores, n_bins=10) == pytest.approx(0.0)


def test_calibration_error_detects_overconfident_scores():
    scores = [0.9] * 10
    truth = [1] * 5 + [0] * 5
    assert evaluate.calibration_error(truth, scores, n_bins=10) == pytest.approx(0.4)


def test_bootstrap_intervals_are_repeatable_and_contain_the_estimate(config):
    generator = np.random.default_rng(0)
    truth = generator.integers(0, 2, size=300)
    scores = np.clip(truth * 0.3 + generator.random(300) * 0.7, 0, 1)

    first = evaluate.bootstrap_intervals(truth, scores, 0.5, config)
    second = evaluate.bootstrap_intervals(truth, scores, 0.5, config)
    assert first == second

    point = evaluate.classification_metrics(truth, scores, 0.5)
    for name in evaluate.HEADLINE_METRICS:
        low, high = first[name]
        assert low <= point[name] <= high, name


def test_calibration_keeps_the_ranking_of_students(config, splits):
    columns = features.feature_columns(config, "B")
    estimator = train.make_estimators(config)[train.SIMPLE_MODEL_NAME]
    pipeline = train.fit_pipeline(estimator, columns, splits["train"], config)

    strict = dict(config, calibration={"n_bins": 10, "max_calibration_error": 0.0})
    scorer, facts = evaluate.calibrate_if_needed(pipeline, splits["validation"], columns, strict)
    assert facts["calibrated"] is True

    validation = splits["validation"]
    before = evaluate.classification_metrics(
        validation[TARGET_NAME], train.dropout_scores(pipeline, validation, columns), 0.5
    )
    after = evaluate.classification_metrics(
        validation[TARGET_NAME], train.dropout_scores(scorer, validation, columns), 0.5
    )
    assert after["roc_auc"] == pytest.approx(before["roc_auc"], abs=1e-9)

    lenient = dict(config, calibration={"n_bins": 10, "max_calibration_error": 1.0})
    scorer, facts = evaluate.calibrate_if_needed(pipeline, splits["validation"], columns, lenient)
    assert facts["calibrated"] is False
    assert scorer is pipeline


def test_templates_fill_numbers_and_fail_on_a_missing_value():
    metrics = {"models": {"B": {"auc": 0.91234, "rows": 726}}}
    text = "AUC {{ models.B.auc }} on {{ models.B.rows }} rows ({{ models.B.auc | .1%}})."
    assert reporting.render_template(text, metrics) == "AUC 0.912 on 726 rows (91.2%)."
    with pytest.raises(KeyError):
        reporting.render_template("{{ models.C.auc }}", metrics)


def test_figures_are_written(tmp_path):
    generator = np.random.default_rng(1)
    truth = generator.integers(0, 2, size=200)
    scores = np.clip(truth * 0.4 + generator.random(200) * 0.6, 0, 1)
    results = {"A": (truth, scores), "B": (truth, scores)}

    evaluate.plot_roc_and_pr_curves(results, tmp_path / "roc.png")
    evaluate.plot_calibration_curve(results, 10, tmp_path / "calibration.png")
    cells = evaluate.classification_metrics(truth, scores, 0.5)["confusion_matrix"]
    evaluate.plot_confusion_matrices({"A": cells, "B": cells}, tmp_path / "confusion.png")
    for name in ("roc.png", "calibration.png", "confusion.png"):
        assert (tmp_path / name).stat().st_size > 0
