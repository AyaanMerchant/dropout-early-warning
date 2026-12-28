"""Tests for the data gate: schema check, target and splits (build step 1)."""

import copy

import pandas as pd
import pytest

from src import data


# ---------------------------------------------------------------- schema ----
def test_schema_check_passes_on_the_real_dataset(raw_data, config):
    data.check_schema(raw_data, config)


def test_schema_check_fails_loudly_on_a_missing_column(raw_data, config):
    broken = raw_data.drop(columns=["Gender"])
    with pytest.raises(data.SchemaError, match="missing expected column"):
        data.check_schema(broken, config)


def test_schema_check_fails_loudly_on_a_renamed_column(raw_data, config):
    broken = raw_data.rename(columns={"Nacionality": "Nationality"})
    with pytest.raises(data.SchemaError, match="Nacionality"):
        data.check_schema(broken, config)


def test_schema_check_fails_on_missing_values(raw_data, config):
    broken = raw_data.copy()
    broken.loc[0, "Admission grade"] = None
    with pytest.raises(data.SchemaError, match="missing values"):
        data.check_schema(broken, config)


def test_row_counts_match_the_recorded_counts(raw_data, config):
    expected = config["data"]["expected_class_counts"]
    assert len(raw_data) == sum(expected.values())
    modelling_table = data.build_binary_target(raw_data, config)
    assert len(modelling_table) == expected["dropout"] + expected["graduate"]


def test_every_category_code_in_the_data_has_a_codebook_label(raw_data, config):
    codebooks = data.load_codebooks(config)
    for column in config["categorical_code_columns"]:
        codes_in_data = set(raw_data[column].unique())
        assert codes_in_data <= set(codebooks[column]), column


def test_codebook_parser_reads_both_separator_styles():
    assert data.parse_codebook("1 - single 2 - married") == {1: "single", 2: "married"}
    assert data.parse_codebook("1 \ufffd yes 0 \ufffd no") == {1: "yes", 0: "no"}
    assert data.parse_codebook("Admission grade (between 0 and 200)") == {}


# ---------------------------------------------------------------- target ----
def test_only_two_classes_remain_and_enrolled_rows_are_excluded(raw_data, config):
    modelling_table = data.build_binary_target(raw_data, config)
    assert set(modelling_table[data.TARGET_NAME].unique()) == {0, 1}

    enrolled_rows = raw_data.index[raw_data["Target"].str.lower() == "enrolled"]
    assert len(enrolled_rows) == config["data"]["expected_class_counts"]["enrolled"]
    assert not set(enrolled_rows) & set(modelling_table.index)

    assert modelling_table[data.TARGET_NAME].sum() == 1421  # dropout = 1


def test_class_labels_are_compared_case_insensitively(raw_data, config):
    shouting = raw_data.copy()
    shouting["Target"] = shouting["Target"].str.upper()
    expected = data.build_binary_target(raw_data, config)
    actual = data.build_binary_target(shouting, config)
    pd.testing.assert_frame_equal(expected, actual)


def test_changed_class_counts_fail_loudly(raw_data, config):
    one_row_short = raw_data.iloc[1:]
    with pytest.raises(data.SchemaError, match="Class counts"):
        data.build_binary_target(one_row_short, config)


def test_target_column_is_not_a_feature(config):
    assert config["data"]["target_column"] not in data.all_feature_columns(config)
    assert data.TARGET_NAME not in data.all_feature_columns(config)


# ---------------------------------------------------------------- splits ----
def test_same_seed_gives_identical_splits(raw_data, config):
    modelling_table = data.build_binary_target(raw_data, config)
    first = data.split_data(modelling_table, config)
    second = data.split_data(modelling_table, config)
    for name in ("train", "validation", "test"):
        pd.testing.assert_frame_equal(first[name], second[name])


def test_a_different_seed_gives_a_different_split(raw_data, config):
    modelling_table = data.build_binary_target(raw_data, config)
    other_config = copy.deepcopy(config)
    other_config["seed"] = config["seed"] + 1
    first = data.split_data(modelling_table, config)
    second = data.split_data(modelling_table, other_config)
    assert list(first["test"].index) != list(second["test"].index)


def test_no_row_appears_in_two_splits(splits):
    train_rows = set(splits["train"].index)
    validation_rows = set(splits["validation"].index)
    test_rows = set(splits["test"].index)
    assert not train_rows & validation_rows
    assert not train_rows & test_rows
    assert not validation_rows & test_rows
    assert len(train_rows | validation_rows | test_rows) == 3630


def test_split_sizes_are_60_20_20(splits):
    assert len(splits["train"]) == 2178
    assert len(splits["validation"]) == 726
    assert len(splits["test"]) == 726


def test_class_balance_is_preserved_in_every_split(splits):
    overall_rate = 1421 / 3630
    for name, part in splits.items():
        assert abs(part[data.TARGET_NAME].mean() - overall_rate) < 0.005, name
