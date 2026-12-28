# Role in the governance design: this module produces the validation
# evidence. It reports the standard metrics, checks whether the scores can be
# read as probabilities (calibration), and puts honest uncertainty ranges on
# the headline test numbers so a small test set is not over-read.

import numpy as np
from sklearn.calibration import CalibratedClassifierCV, calibration_curve
from sklearn.frozen import FrozenEstimator
from sklearn.metrics import (
    average_precision_score,
    precision_recall_curve,
    roc_auc_score,
    roc_curve,
)

from src import reporting
from src.data import TARGET_NAME
from src.reporting import COLOURS, LINE_STYLES, plt

HEADLINE_METRICS = ["accuracy", "precision", "recall", "f1", "roc_auc", "pr_auc", "brier"]


# --------------------------------------------------------------------------
# Metrics
# --------------------------------------------------------------------------
def decision_metrics(truth, flagged):
    """Metrics that depend only on who was flagged (the High-tier decision).

    The formulas are written out from the confusion-matrix counts so they are
    visible: precision = TP / (TP + FP), recall = TP / (TP + FN).
    """
    truth = np.asarray(truth)
    flagged = np.asarray(flagged).astype(bool)
    is_dropout = truth == 1

    true_positive = int(np.sum(flagged & is_dropout))
    false_positive = int(np.sum(flagged & ~is_dropout))
    false_negative = int(np.sum(~flagged & is_dropout))
    true_negative = int(np.sum(~flagged & ~is_dropout))

    precision = safe_divide(true_positive, true_positive + false_positive)
    recall = safe_divide(true_positive, true_positive + false_negative)
    return {
        "accuracy": (true_positive + true_negative) / len(truth),
        "precision": precision,
        "recall": recall,
        "f1": safe_divide(2 * precision * recall, precision + recall),
        "confusion_matrix": {
            "true_negative": true_negative,
            "false_positive": false_positive,
            "false_negative": false_negative,
            "true_positive": true_positive,
        },
        "rows": int(len(truth)),
    }


def classification_metrics(truth, scores, threshold):
    """Return all performance metrics for scores cut at `threshold`.

    A student is "flagged" when the score is at or above the threshold.
    ROC-AUC, PR-AUC and the Brier score describe the scores themselves and do
    not depend on the threshold.
    """
    truth = np.asarray(truth)
    scores = np.asarray(scores, dtype=float)
    metrics = decision_metrics(truth, scores >= threshold)
    metrics["threshold"] = float(threshold)
    metrics["roc_auc"] = float(roc_auc_score(truth, scores))
    metrics["pr_auc"] = float(average_precision_score(truth, scores))
    metrics["brier"] = float(np.mean((scores - truth) ** 2))
    return metrics


def safe_divide(numerator, denominator):
    """Divide, returning 0.0 when there is nothing to divide by."""
    return float(numerator / denominator) if denominator else 0.0


def calibration_error(truth, scores, n_bins):
    """Expected calibration error: the average gap between score and reality.

    Scores are put into equal-width bins. In each bin we compare the mean
    score with the share of students who really dropped out, and average the
    gaps weighted by bin size. 0 means the score can be read as a probability.
    """
    truth = np.asarray(truth)
    scores = np.asarray(scores)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    bin_of_each_row = np.clip(np.digitize(scores, edges[1:-1]), 0, n_bins - 1)
    total_gap = 0.0
    for bin_number in range(n_bins):
        in_bin = bin_of_each_row == bin_number
        if in_bin.any():
            gap = abs(scores[in_bin].mean() - truth[in_bin].mean())
            total_gap += gap * in_bin.mean()
    return float(total_gap)


# --------------------------------------------------------------------------
# Calibration
# --------------------------------------------------------------------------
def calibrate_if_needed(pipeline, validation, columns, config):
    """Calibrate the scores on the validation split when they need it.

    Class weighting makes the model treat dropouts as more common than they
    are, which pushes scores up. If the validation calibration error is above
    the limit in config.yaml we fit a two-parameter sigmoid on top of the
    frozen model. That map keeps the ranking of students, so ROC-AUC does not
    change; only the scale of the score does. Returns (scorer, facts).
    """
    settings = config["calibration"]
    truth = validation[TARGET_NAME]
    raw_scores = pipeline.predict_proba(validation[columns])[:, 1]
    error_before = calibration_error(truth, raw_scores, settings["n_bins"])

    facts = {
        "validation_calibration_error_before": error_before,
        "limit": settings["max_calibration_error"],
        "calibrated": bool(error_before > settings["max_calibration_error"]),
    }
    if not facts["calibrated"]:
        facts["validation_calibration_error_after"] = error_before
        return pipeline, facts

    calibrated = CalibratedClassifierCV(FrozenEstimator(pipeline), method="sigmoid")
    calibrated.fit(validation[columns], truth)
    new_scores = calibrated.predict_proba(validation[columns])[:, 1]
    # In-sample on validation, so slightly optimistic; the test value is the honest one.
    facts["validation_calibration_error_after"] = calibration_error(
        truth, new_scores, settings["n_bins"]
    )
    return calibrated, facts


# --------------------------------------------------------------------------
# Uncertainty
# --------------------------------------------------------------------------
def bootstrap_intervals(truth, scores, threshold, config):
    """Percentile bootstrap confidence intervals for the headline metrics.

    We resample the test rows with replacement many times and recompute each
    metric. The middle 95% of those values shows how much the number could
    move with a different sample of students. Seeded, so it is repeatable.
    """
    truth = np.asarray(truth)
    scores = np.asarray(scores)
    settings = config["evaluation"]
    generator = np.random.default_rng(config["seed"])

    samples = {name: [] for name in HEADLINE_METRICS}
    for _ in range(settings["bootstrap_samples"]):
        rows = generator.integers(0, len(truth), size=len(truth))
        if truth[rows].min() == truth[rows].max():
            continue  # a resample with one class has no ROC-AUC
        metrics = classification_metrics(truth[rows], scores[rows], threshold)
        for name in HEADLINE_METRICS:
            samples[name].append(metrics[name])

    tail = (1.0 - settings["confidence_level"]) / 2.0
    intervals = {}
    for name, values in samples.items():
        low, high = np.quantile(values, [tail, 1.0 - tail])
        intervals[name] = [float(low), float(high)]
    return intervals


# --------------------------------------------------------------------------
# Figures
# --------------------------------------------------------------------------
def plot_roc_and_pr_curves(results, path):
    """ROC and precision-recall curves for Models A and B, side by side.

    `results` is {model_key: (truth, scores)}.
    """
    reporting.apply_figure_style()
    figure, (roc_axis, pr_axis) = plt.subplots(1, 2, figsize=(reporting.PAGE_WIDTH_IN, 3.0))

    for model_key, (truth, scores) in results.items():
        colour, style = COLOURS[model_key], LINE_STYLES[model_key]
        false_positive_rate, true_positive_rate, _ = roc_curve(truth, scores)
        roc_axis.plot(
            false_positive_rate,
            true_positive_rate,
            color=colour,
            linestyle=style,
            label=f"Model {model_key} (AUC {roc_auc_score(truth, scores):.3f})",
        )
        precision, recall, _ = precision_recall_curve(truth, scores)
        pr_axis.plot(
            recall,
            precision,
            color=colour,
            linestyle=style,
            label=f"Model {model_key} (AP {average_precision_score(truth, scores):.3f})",
        )

    roc_axis.plot([0, 1], [0, 1], color=COLOURS["axis"], linewidth=0.8, linestyle=":")
    roc_axis.set(xlabel="False positive rate", ylabel="True positive rate (recall)")
    roc_axis.set_title("ROC curve (test split)", loc="left")
    roc_axis.legend(loc="lower right")

    pr_axis.set(xlabel="Recall", ylabel="Precision", ylim=(0, 1.02))
    pr_axis.set_title("Precision-recall curve (test split)", loc="left")
    pr_axis.legend(loc="lower left")

    figure.tight_layout()
    reporting.save_figure(figure, path)


def plot_calibration_curve(results, n_bins, path):
    """Reliability diagram: mean score against the observed dropout share."""
    reporting.apply_figure_style()
    figure, axis = plt.subplots(figsize=(reporting.COLUMN_WIDTH_IN, 3.2))
    axis.plot([0, 1], [0, 1], color=COLOURS["axis"], linewidth=0.8, linestyle=":", label="Perfect")

    for model_key, (truth, scores) in results.items():
        observed, predicted = calibration_curve(truth, scores, n_bins=n_bins, strategy="uniform")
        axis.plot(
            predicted,
            observed,
            color=COLOURS[model_key],
            linestyle=LINE_STYLES[model_key],
            marker="o",
            markersize=3.5,
            label=f"Model {model_key}",
        )

    axis.set(xlabel="Mean risk score in bin", ylabel="Observed dropout share")
    axis.set_title("Calibration (test split)", loc="left")
    axis.legend(loc="upper left")
    figure.tight_layout()
    reporting.save_figure(figure, path)


def plot_confusion_matrices(matrices, path):
    """Confusion matrices at the High-tier threshold for Models A and B.

    `matrices` is {model_key: the "confusion_matrix" dict from the metrics}.
    """
    reporting.apply_figure_style()
    figure, axes = plt.subplots(1, len(matrices), figsize=(reporting.COLUMN_WIDTH_IN, 2.1))

    for axis, (model_key, cells) in zip(np.atleast_1d(axes), matrices.items()):
        grid = np.array(
            [
                [cells["true_negative"], cells["false_positive"]],
                [cells["false_negative"], cells["true_positive"]],
            ]
        )
        axis.imshow(grid, cmap="Blues", vmin=0, vmax=grid.max() * 1.6)
        for row in range(2):
            for column in range(2):
                axis.text(column, row, str(grid[row, column]), ha="center", va="center")
        axis.set_xticks([0, 1], ["Not flagged", "Flagged"])
        axis.set_yticks([0, 1], ["Graduate", "Dropout"])
        axis.set_xlabel("Model says")
        axis.set_title(f"Model {model_key}", loc="left")
        axis.grid(False)
    np.atleast_1d(axes)[0].set_ylabel("Actual outcome")

    figure.tight_layout()
    reporting.save_figure(figure, path)
