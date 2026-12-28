"""Tests for the fairness audit and the variant rule (build step 4, risk R1)."""

import copy

import numpy as np
import pandas as pd
import pytest

from src import fairness


def toy_example():
    """Six students in group "a" and four in group "b", worked out by hand.

    Group a: dropouts flagged 2 of 3  -> recall 2/3, FNR 1/3
             graduates flagged 1 of 3 -> FPR 1/3; selection rate 3/6
    Group b: dropouts flagged 1 of 2  -> recall 1/2, FNR 1/2
             graduates flagged 0 of 2 -> FPR 0;   selection rate 1/4
    """
    truth = [1, 1, 1, 0, 0, 0, 1, 1, 0, 0]
    flagged = [1, 1, 0, 1, 0, 0, 1, 0, 0, 0]
    groups = ["a"] * 6 + ["b"] * 4
    return truth, flagged, groups


def test_group_metrics_match_a_hand_computed_example():
    truth, flagged, groups = toy_example()
    table = fairness.group_table(truth, flagged, groups, min_group_size=1).set_index("group")

    assert table.loc["a", "group_size"] == 6
    assert table.loc["a", "dropouts_in_group"] == 3
    assert table.loc["a", "recall"] == pytest.approx(2 / 3)
    assert table.loc["a", "false_negative_rate"] == pytest.approx(1 / 3)
    assert table.loc["a", "false_positive_rate"] == pytest.approx(1 / 3)
    assert table.loc["a", "selection_rate"] == pytest.approx(3 / 6)

    assert table.loc["b", "group_size"] == 4
    assert table.loc["b", "recall"] == pytest.approx(1 / 2)
    assert table.loc["b", "false_negative_rate"] == pytest.approx(1 / 2)
    assert table.loc["b", "false_positive_rate"] == pytest.approx(0.0)
    assert table.loc["b", "selection_rate"] == pytest.approx(1 / 4)

    gaps = fairness.gaps_for_attribute(table.reset_index())
    assert gaps["fnr_gap"] == pytest.approx(1 / 2 - 1 / 3)
    assert gaps["selection_rate_gap"] == pytest.approx(1 / 2 - 1 / 4)


def test_small_groups_are_marked_and_left_out_of_the_gap():
    truth, flagged, groups = toy_example()
    table = fairness.group_table(truth, flagged, groups, min_group_size=5)
    judged = dict(zip(table["group"], table["judged"]))
    assert judged == {"a": True, "b": False}

    gaps = fairness.gaps_for_attribute(table)
    assert gaps["fnr_gap"] is None  # only one group is large enough to judge
    assert gaps["groups_too_small"] == 1


def test_a_group_without_dropouts_has_no_false_negative_rate():
    truth = [1, 0, 0, 0]
    flagged = [1, 0, 1, 0]
    groups = ["a", "a", "b", "b"]
    table = fairness.group_table(truth, flagged, groups, min_group_size=1).set_index("group")
    assert np.isnan(table.loc["b", "false_negative_rate"])
    assert table.loc["b", "false_positive_rate"] == pytest.approx(1 / 2)


def test_worst_gap_ignores_attributes_that_cannot_be_judged():
    gaps = {
        "Gender": {"fnr_gap": 0.12},
        "Nacionality": {"fnr_gap": None},
        "Debtor": {"fnr_gap": 0.30},
    }
    assert fairness.worst_gap(gaps, "fnr_gap") == (0.30, "Debtor")
    assert fairness.worst_gap({"x": {"fnr_gap": None}}, "fnr_gap") == (None, None)


def test_age_bands_and_codebook_names(config):
    frame = pd.DataFrame(
        {
            "Gender": [1, 0, 1, 0],
            "Age at enrollment": [20, 21, 35, 36],
            "Scholarship holder": [1, 0, 0, 0],
            "Debtor": [0, 0, 0, 1],
            "Displaced": [0, 1, 0, 0],
            "International": [0, 0, 0, 0],
            "Educational special needs": [0, 0, 0, 0],
            "Marital Status": [1, 2, 1, 99],
            "Nacionality": [1, 1, 1, 1],
        }
    )
    codebooks = {"Gender": {1: "male", 0: "female"}, "Marital Status": {1: "single", 2: "married"}}
    groups = fairness.describe_groups(frame, config, codebooks)

    assert list(groups[fairness.AGE_BAND]) == ["20 or younger", "21 to 25", "26 to 35", "36 or older"]
    assert list(groups["Gender"]) == ["male", "female", "male", "female"]
    assert list(groups["Marital Status"]) == ["single", "married", "single", "code 99"]
    assert "Age at enrollment" not in groups.columns


def test_rule_takes_the_first_deployable_variant_that_meets_the_target(config):
    chosen, _ = fairness.choose_variant(
        {"baseline": 0.08, "no_sensitive_columns": 0.02, "threshold_optimizer": 0.0}, config
    )
    assert chosen == "baseline"

    chosen, _ = fairness.choose_variant(
        {"baseline": 0.20, "no_sensitive_columns": 0.09, "threshold_optimizer": 0.0}, config
    )
    assert chosen == "no_sensitive_columns"


def test_rule_takes_the_smallest_gap_when_no_variant_meets_the_target(config):
    chosen, reason = fairness.choose_variant(
        {"baseline": 0.40, "no_sensitive_columns": 0.25, "threshold_optimizer": 0.05}, config
    )
    assert chosen == "no_sensitive_columns"
    assert "residual risk" in reason

    # A tie goes to the variant with the lower governance cost.
    chosen, _ = fairness.choose_variant(
        {"baseline": 0.30, "no_sensitive_columns": 0.30, "threshold_optimizer": 0.05}, config
    )
    assert chosen == "baseline"


def test_threshold_optimizer_is_never_chosen_automatically(config):
    chosen, _ = fairness.choose_variant(
        {"baseline": 0.50, "no_sensitive_columns": 0.45, "threshold_optimizer": 0.0}, config
    )
    assert chosen != "threshold_optimizer"
    assert "threshold_optimizer" not in config["fairness"]["deployable_variants"]


def test_small_groups_are_merged_for_the_threshold_optimizer():
    groups = ["x"] * 40 + ["y"] * 35 + ["z"] * 3
    keep = fairness.large_groups(groups, min_group_size=30)
    assert keep == {"x", "y"}
    merged = fairness.merge_small_groups(groups, keep)
    assert merged.count(fairness.OTHER_GROUP) == 3


def test_threshold_optimizer_flags_are_repeatable(config, splits):
    from src import data, evaluate, features, train

    columns = features.feature_columns(config, "B")
    estimator = train.make_estimators(config)[train.SIMPLE_MODEL_NAME]
    pipeline = train.fit_pipeline(estimator, columns, splits["train"], config)
    scorer, _ = evaluate.calibrate_if_needed(pipeline, splits["validation"], columns, config)

    validation = splits["validation"]
    groups = fairness.describe_groups(validation, config, data.load_codebooks(config))["Gender"]
    optimizer = fairness.fit_threshold_optimizer(scorer, validation, columns, groups, config)
    first = fairness.threshold_optimizer_flags(optimizer, validation, columns, groups, config)
    second = fairness.threshold_optimizer_flags(optimizer, validation, columns, groups, config)

    assert set(np.unique(first)) <= {0, 1}
    assert (first == second).all()

    other_seed = copy.deepcopy(config)
    other_seed["seed"] = config["seed"] + 1
    assert fairness.threshold_optimizer_flags(optimizer, validation, columns, groups, other_seed).shape == first.shape
