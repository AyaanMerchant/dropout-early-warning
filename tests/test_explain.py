"""Tests for global and per-student explanations (build step 5)."""

import numpy as np
import pandas as pd
import pytest

from src import data, explain, features, train


@pytest.fixture(scope="module")
def explained(config, splits):
    columns = features.feature_columns(config, "B")
    estimator = train.make_estimators(config)[train.SIMPLE_MODEL_NAME]
    pipeline = train.fit_pipeline(estimator, columns, splits["train"], config)
    explainer = explain.build_explainer(pipeline, splits["train"], columns)
    students = splits["validation"].head(40)
    contributions = explain.contributions_by_column(pipeline, explainer, students, columns, config)
    return pipeline, explainer, students, columns, contributions


def test_every_model_column_has_a_plain_language_label(config):
    for model_key in features.MODEL_KEYS:
        for column in features.feature_columns(config, model_key):
            assert column in explain.PLAIN_LABELS, column


def test_contributions_have_one_value_per_original_column(explained):
    _, _, students, columns, contributions = explained
    assert list(contributions.columns) == columns
    assert list(contributions.index) == list(students.index)


def test_contributions_add_up_to_the_model_output(explained):
    # For a linear model: base value + sum of contributions = log-odds.
    pipeline, explainer, students, columns, contributions = explained
    log_odds = pipeline.decision_function(students[columns])
    rebuilt = explainer.expected_value + contributions.sum(axis=1).to_numpy()
    assert np.allclose(rebuilt, log_odds, atol=1e-6)


def test_top_reasons_are_the_five_strongest_with_direction():
    contributions = pd.Series(
        {"Course": 0.9, "Gender": -0.7, "Debtor": 0.5, "GDP": 0.05, "Admission grade": -0.3, "Displaced": 0.2}
    )
    student = pd.Series(
        {"Course": 9500, "Gender": 1, "Debtor": 1, "GDP": 1.74, "Admission grade": 120.0, "Displaced": 0}
    )
    codebooks = {"Course": {9500: "Nursing"}, "Gender": {1: "male", 0: "female"}}
    reasons = explain.top_reasons(contributions, student, codebooks, ["Gender", "Debtor"])

    assert [reason["column"] for reason in reasons] == [
        "Course",
        "Gender",
        "Debtor",
        "Admission grade",
        "Displaced",
    ]
    assert reasons[0]["value"] == "Nursing"
    assert reasons[0]["direction"] == explain.RAISES
    assert reasons[1]["value"] == "male"
    assert reasons[1]["direction"] == explain.LOWERS
    assert [reason["sensitive"] for reason in reasons] == [False, True, True, False, False]
    assert reasons[3]["value"] == "120"
    assert reasons[0]["label"] == "Course"


def test_counting_students_with_a_sensitive_top_reason():
    contributions = pd.DataFrame(
        {
            "Gender": [0.9, 0.0, 0.0],
            "Course": [0.1, 0.8, 0.5],
            "GDP": [0.2, 0.3, 0.4],
        }
    )
    assert explain.count_students_with_sensitive_reason(contributions, ["Gender"], how_many=1) == 1
    assert explain.count_students_with_sensitive_reason(contributions, ["Gender"], how_many=3) == 3
    assert explain.count_students_with_sensitive_reason(contributions, [], how_many=3) == 0


def test_global_importance_ranks_all_columns(explained, config, tmp_path):
    pipeline, explainer, students, columns, _ = explained
    table = explain.global_importance(pipeline, explainer, students, columns, config)
    assert set(table["column"]) == set(columns)
    assert table["importance"].is_monotonic_decreasing
    explain.plot_global_importance({"A": table, "B": table}, tmp_path / "importance.png")
    assert (tmp_path / "importance.png").stat().st_size > 0


def test_fallback_without_shap_uses_permutation_importance(explained, config):
    pipeline, _, students, columns, _ = explained
    table = explain.global_importance(pipeline, None, students, columns, config)
    assert set(table["column"]) == set(columns)
    assert "permutation" in table["method"].iloc[0]


def test_values_are_described_with_codebook_names(config):
    codebooks = data.load_codebooks(config)
    assert explain.describe_value("Gender", 1, codebooks) == "male"
    assert explain.describe_value("Tuition fees up to date", 0, codebooks) == "no"
    assert explain.describe_value("Course", 9500, codebooks) == "Nursing"
    assert explain.describe_value("Admission grade", 127.3, codebooks) == "127.3"
