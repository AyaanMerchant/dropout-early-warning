"""Tests for drift monitoring with the population stability index (build step 8)."""

import math

import numpy as np
import pandas as pd
import pytest

from src import features, monitor


@pytest.fixture(scope="module")
def reference(config, splits):
    columns = features.feature_columns(config, "B")
    return monitor.build_reference(splits["train"], columns, config)


def test_psi_matches_a_hand_computed_example():
    # Two bins. Expected 50/50, actual 80/20:
    # (0.8-0.5)*ln(0.8/0.5) + (0.2-0.5)*ln(0.2/0.5)
    expected_value = 0.3 * math.log(1.6) + (-0.3) * math.log(0.4)
    assert monitor.population_stability_index([0.5, 0.5], [0.8, 0.2]) == pytest.approx(expected_value)


def test_psi_is_zero_for_identical_distributions_and_handles_empty_bins():
    assert monitor.population_stability_index([0.2, 0.3, 0.5], [0.2, 0.3, 0.5]) == pytest.approx(0.0)
    value = monitor.population_stability_index([0.5, 0.5, 0.0], [0.4, 0.4, 0.2])
    assert math.isfinite(value) and value > 0


def test_bands_follow_the_configured_rule_of_thumb(config):
    assert monitor.status_for(0.05, config) == monitor.STABLE
    assert monitor.status_for(0.10, config) == monitor.WARNING
    assert monitor.status_for(0.25, config) == monitor.WARNING
    assert monitor.status_for(0.2501, config) == monitor.ALERT


def test_bin_edges_come_from_the_training_data_only(config, splits, reference):
    columns = features.feature_columns(config, "B")
    again = monitor.build_reference(splits["train"], columns, config)
    assert again == reference  # same training data, same ruler

    bins = reference["Admission grade"]
    assert bins["kind"] == "numeric"
    assert sum(bins["expected"]) == pytest.approx(1.0)
    assert reference["Course"]["kind"] == "categories"
    assert reference["Gender"]["kind"] == "categories"


def test_unseen_category_codes_fall_into_other(reference):
    bins = reference["Course"]
    shares = monitor.bin_shares(pd.Series([123456] * 10), bins)
    assert shares[-1] == pytest.approx(1.0)
    assert sum(shares) == pytest.approx(1.0)


def test_an_unshifted_batch_does_not_raise_an_alert(config, splits, reference):
    table = monitor.psi_table(reference, splits["validation"], config)
    summary = monitor.summarise(table)
    assert summary["alerts"] == 0
    assert summary["columns_monitored"] == 30


def test_the_shifted_batch_raises_an_alert(config, splits, reference):
    shifted = monitor.make_shifted_batch(splits["validation"], config)
    table = monitor.psi_table(reference, shifted, config)
    summary = monitor.summarise(table)
    assert summary["alerts"] >= 1
    assert "Age at enrollment" in summary["alert_columns"]

    # Columns that were not shifted stay stable.
    status = dict(zip(table["column"], table["status"]))
    assert status["Admission grade"] == monitor.STABLE
    assert status["Course"] == monitor.STABLE


def test_the_shift_is_repeatable_and_leaves_the_original_untouched(config, splits):
    original = splits["validation"].copy()
    first = monitor.make_shifted_batch(splits["validation"], config)
    second = monitor.make_shifted_batch(splits["validation"], config)
    pd.testing.assert_frame_equal(first, second)
    pd.testing.assert_frame_equal(splits["validation"], original)
    added = config["monitoring"]["shifted_batch"]["age_years_added"]
    assert (first["Age at enrollment"] - original["Age at enrollment"] == added).all()


def test_monitoring_report_and_figure_are_written(config, splits, reference, tmp_path):
    shifted = monitor.make_shifted_batch(splits["validation"], config)
    table = monitor.psi_table(reference, shifted, config)
    batches = [
        {
            "name": "Shifted batch",
            "description": "Deliberately shifted.",
            "psi_table": table,
            "fairness_gaps": {"B": {"Gender": {"fnr_gap": 0.2}, "Nacionality": {"fnr_gap": None}}},
        }
    ]
    report_path = tmp_path / "monitoring.md"
    monitor.write_monitoring_report(report_path, batches, config)
    text = report_path.read_text(encoding="utf-8")
    assert "ALERT" in text
    assert "ABOVE the 0.1 target" in text
    assert "too few students" in text

    monitor.plot_psi(table, config, tmp_path / "psi.png")
    assert (tmp_path / "psi.png").stat().st_size > 0
    assert np.isfinite(table["psi"]).all()
