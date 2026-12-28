"""Leakage tests: what each model is allowed to see (build step 2, risk R6)."""

import copy

import pytest

from src import data, features


def test_no_second_semester_column_in_model_a_or_b(config):
    forbidden = set(config["features"]["semester_2"])
    assert len(forbidden) == 6
    for model_key in features.MODEL_KEYS:
        assert not forbidden & set(features.feature_columns(config, model_key))


def test_no_first_semester_column_in_model_a(config):
    first_semester = set(config["features"]["semester_1"])
    assert len(first_semester) == 6
    assert not first_semester & set(features.feature_columns(config, "A"))


def test_model_b_is_model_a_plus_first_semester(config):
    columns_a = features.feature_columns(config, "A")
    columns_b = features.feature_columns(config, "B")
    assert len(columns_a) == 24
    assert len(columns_b) == 30
    assert set(columns_b) - set(columns_a) == set(config["features"]["semester_1"])


def test_the_target_is_not_a_feature(config):
    for model_key in features.MODEL_KEYS:
        columns = features.feature_columns(config, model_key)
        assert data.TARGET_NAME not in columns
        assert config["data"]["target_column"] not in columns


def test_adding_semester_two_to_a_feature_set_is_refused(config):
    tampered = copy.deepcopy(config)
    tampered["feature_sets"]["B"].append("semester_2")
    with pytest.raises(ValueError, match="semester 2"):
        features.feature_columns(tampered, "B")


def test_exclude_removes_only_the_named_columns(config):
    all_columns = features.feature_columns(config, "A")
    without_fees = features.feature_columns(
        config, "A", exclude=config["timing_caveat_columns"]
    )
    assert set(all_columns) - set(without_fees) == set(config["timing_caveat_columns"])


def test_rare_codes_are_grouped_using_the_training_split_only(config, splits):
    columns = features.feature_columns(config, "A")
    preprocessor = features.build_preprocessor(columns, config)
    preprocessor.fit(splits["train"][columns])

    # A code that never appears in training must not create its own input.
    test_like = splits["test"][columns].copy()
    test_like["Course"] = 123456
    transformed = preprocessor.transform(test_like)
    names = list(preprocessor.get_feature_names_out())
    assert transformed.shape[1] == len(names)
    assert not any("123456" in name for name in names)

    # Every model input maps back to exactly one original column.
    sources = features.source_column_of_each_model_input(preprocessor, columns, config)
    assert set(sources) == set(columns)
