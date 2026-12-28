# Role in the governance design: the model never decides anything. This
# module turns a score into a suggested tier (Low, Medium, High) and marks
# scores close to the High threshold as "uncertain", so that borderline
# students are looked at by a person instead of being silently cut off. The
# thresholds are derived from the validation split by a written recall rule
# and stored in config.yaml, where a change is visible and must be logged.

import math

import numpy as np
import pandas as pd

from src.config import CONFIG_PATH, set_config_value

TIERS = ["Low", "Medium", "High"]
BOUNDARY_TOLERANCE = 1e-9  # so a score exactly on a band edge counts as inside


def highest_threshold_with_recall(truth, scores, min_recall):
    """Return the highest threshold that still catches `min_recall` of dropouts.

    Sort the scores of the students who really dropped out from high to low.
    To catch, say, 80% of them we must flag down to the score of the student
    at the 80% position. A higher threshold would miss too many; a lower one
    would flag more students than the rule needs. The result is rounded DOWN
    to four decimals, which can only add flags, never lose recall.
    """
    truth = np.asarray(truth)
    scores = np.asarray(scores, dtype=float)
    dropout_scores = np.sort(scores[truth == 1])[::-1]
    number_to_catch = math.ceil(min_recall * len(dropout_scores) - BOUNDARY_TOLERANCE)
    threshold = dropout_scores[number_to_catch - 1]
    return math.floor(threshold * 10_000) / 10_000


def choose_thresholds(truth, scores, config):
    """Choose the Medium and High thresholds on the validation split."""
    settings = config["tiering"]
    return {
        "medium": highest_threshold_with_recall(
            truth, scores, settings["medium_min_validation_recall"]
        ),
        "high": highest_threshold_with_recall(
            truth, scores, settings["high_min_validation_recall"]
        ),
    }


def assign_tier(score, thresholds):
    """Map one score to "Low", "Medium" or "High"."""
    if score >= thresholds["high"]:
        return "High"
    if score >= thresholds["medium"]:
        return "Medium"
    return "Low"


def is_uncertain(score, thresholds, band):
    """True when the score is within `band` of the High threshold.

    Near the threshold a tiny change in the inputs would flip the tier, so
    the tier alone should not be trusted there.
    """
    return abs(score - thresholds["high"]) <= band + BOUNDARY_TOLERANCE


def tier_table(scores, thresholds, band):
    """Return score, tier, uncertainty flag and queue membership per student.

    The review queue holds every High-tier student plus every uncertain one.
    """
    table = pd.DataFrame({"score": np.asarray(scores, dtype=float)})
    table["tier"] = [assign_tier(score, thresholds) for score in table["score"]]
    table["uncertain"] = [is_uncertain(score, thresholds, band) for score in table["score"]]
    table["in_review_queue"] = (table["tier"] == "High") | table["uncertain"]
    return table


def thresholds_from_config(config, model_key):
    """Read the stored thresholds for model "A" or "B" from config.yaml."""
    settings = config["tiering"]
    return {
        "medium": float(settings[f"medium_threshold_{model_key}"]),
        "high": float(settings[f"high_threshold_{model_key}"]),
    }


def store_thresholds_in_config(model_key, thresholds, path=CONFIG_PATH):
    """Write derived thresholds back to config.yaml, keeping its comments."""
    set_config_value(f"medium_threshold_{model_key}", thresholds["medium"], path)
    set_config_value(f"high_threshold_{model_key}", thresholds["high"], path)
