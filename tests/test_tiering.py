"""Tests for tiers, the uncertainty band and the recall rule (build step 6)."""

import numpy as np
import pytest

from src import tiering
from src.config import load_config, set_config_value

THRESHOLDS = {"medium": 0.30, "high": 0.60}
BAND = 0.05


@pytest.mark.parametrize(
    "score, expected_tier",
    [
        (0.2999, "Low"),  # just below the Medium threshold
        (0.30, "Medium"),  # exactly at the Medium threshold
        (0.3001, "Medium"),  # just above it
        (0.5999, "Medium"),  # just below the High threshold
        (0.60, "High"),  # exactly at the High threshold
        (0.6001, "High"),  # just above it
        (0.0, "Low"),
        (1.0, "High"),
    ],
)
def test_scores_map_to_the_right_tier(score, expected_tier):
    assert tiering.assign_tier(score, THRESHOLDS) == expected_tier


@pytest.mark.parametrize(
    "score, expected_flag",
    [
        (0.5499, False),  # just outside the band, below
        (0.55, True),  # exactly on the lower edge of the band
        (0.5501, True),
        (0.60, True),  # the High threshold itself
        (0.6499, True),
        (0.65, True),  # exactly on the upper edge of the band
        (0.6501, False),  # just outside the band, above
    ],
)
def test_uncertainty_flag_at_the_band_edges(score, expected_flag):
    assert tiering.is_uncertain(score, THRESHOLDS, BAND) is expected_flag


def test_review_queue_is_high_tier_plus_uncertain_scores():
    table = tiering.tier_table([0.10, 0.40, 0.57, 0.62, 0.90], THRESHOLDS, BAND)
    assert list(table["tier"]) == ["Low", "Medium", "Medium", "High", "High"]
    assert list(table["uncertain"]) == [False, False, True, True, False]
    assert list(table["in_review_queue"]) == [False, False, True, True, True]


def test_high_threshold_is_the_highest_one_that_keeps_the_recall_floor():
    # Ten dropouts with scores 0.1 .. 1.0. Catching 80% means flagging the top
    # eight, so the threshold must be the eighth-highest dropout score: 0.3.
    truth = [1] * 10 + [0] * 5
    scores = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0] + [0.05, 0.15, 0.25, 0.35, 0.45]
    threshold = tiering.highest_threshold_with_recall(truth, scores, min_recall=0.80)
    assert threshold == pytest.approx(0.3)

    truth, scores = np.array(truth), np.array(scores)
    recall = (scores[truth == 1] >= threshold).mean()
    assert recall >= 0.80
    recall_one_step_higher = (scores[truth == 1] >= 0.4).mean()
    assert recall_one_step_higher < 0.80


def test_thresholds_meet_the_recall_floors_on_real_scores(config):
    generator = np.random.default_rng(7)
    truth = generator.integers(0, 2, size=500)
    scores = np.clip(truth * 0.35 + generator.random(500) * 0.65, 0, 1)
    thresholds = tiering.choose_thresholds(truth, scores, config)

    settings = config["tiering"]
    dropout_scores = scores[truth == 1]
    assert (dropout_scores >= thresholds["high"]).mean() >= settings["high_min_validation_recall"]
    assert (dropout_scores >= thresholds["medium"]).mean() >= settings["medium_min_validation_recall"]
    assert thresholds["medium"] <= thresholds["high"]


def test_thresholds_round_trip_through_config_and_keep_comments(tmp_path, config):
    copy_path = tmp_path / "config.yaml"
    original_text = (tiering.CONFIG_PATH).read_text(encoding="utf-8")
    copy_path.write_text(original_text, encoding="utf-8")

    tiering.store_thresholds_in_config("B", {"medium": 0.1234, "high": 0.5678}, copy_path)
    changed = load_config(copy_path)
    assert tiering.thresholds_from_config(changed, "B") == {"medium": 0.1234, "high": 0.5678}
    assert tiering.thresholds_from_config(changed, "A") == tiering.thresholds_from_config(config, "A")

    new_text = copy_path.read_text(encoding="utf-8")
    assert new_text.count("#") == original_text.count("#")  # no comment was lost
    assert len(new_text.splitlines()) == len(original_text.splitlines())


def test_config_writer_refuses_an_unknown_or_repeated_key(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("a: 1\nb: 2\nnested:\n  a: 3\n", encoding="utf-8")
    with pytest.raises(KeyError):
        set_config_value("missing", 1, path)
    with pytest.raises(KeyError):
        set_config_value("a", 5, path)  # appears twice: refuse to guess
    set_config_value("b", False, path)
    assert load_config(path)["b"] is False
