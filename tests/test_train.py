"""Tests for model training and the written selection rule (build step 2)."""

import pytest

from src import features, train


@pytest.fixture(scope="module")
def candidates_b(config, splits):
    columns = features.feature_columns(config, "B")
    return train.train_candidates(columns, splits["train"], splits["validation"], config)


def test_three_candidates_are_trained(candidates_b):
    assert set(candidates_b) == {
        train.BASELINE_NAME,
        train.SIMPLE_MODEL_NAME,
        train.TREE_MODEL_NAME,
    }


def test_trained_models_beat_the_majority_baseline_on_validation(candidates_b):
    train.check_candidates_beat_baseline(candidates_b)
    assert candidates_b[train.BASELINE_NAME]["validation"]["roc_auc"] == 0.5


def test_selection_rule_prefers_the_simpler_model_inside_the_margin(config):
    def fake(simple_auc, tree_auc):
        return {
            train.SIMPLE_MODEL_NAME: {"validation": {"roc_auc": simple_auc}},
            train.TREE_MODEL_NAME: {"validation": {"roc_auc": tree_auc}},
        }

    margin = config["model_selection"]["min_auc_gain_for_tree_ensemble"]
    chosen, _ = train.choose_algorithm(fake(0.90, 0.90 + margin / 2), config)
    assert chosen == train.SIMPLE_MODEL_NAME
    chosen, _ = train.choose_algorithm(fake(0.90, 0.90 + margin * 2), config)
    assert chosen == train.TREE_MODEL_NAME


def test_training_is_repeatable_with_the_same_seed(config, splits):
    columns = features.feature_columns(config, "A")
    first = train.train_candidates(columns, splits["train"], splits["validation"], config)
    second = train.train_candidates(columns, splits["train"], splits["validation"], config)
    for name in first:
        assert first[name]["validation"] == second[name]["validation"]
