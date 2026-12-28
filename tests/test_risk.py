"""Tests for the risk register: scoring rule, acceptance bands and owners."""

import pandas as pd
import pytest

from src import reporting, risk
from src.config import REPO_ROOT

REGISTER_SOURCE = REPO_ROOT / "templates" / "governance" / "risk_register.csv"


@pytest.fixture(scope="module")
def register(config, built_artifacts):
    metrics = reporting.load_metrics(REPO_ROOT / "reports" / "metrics.json")
    return risk.build_register(REGISTER_SOURCE, metrics, config)


def test_score_is_likelihood_times_impact():
    assert risk.risk_score(1, 1) == 1
    assert risk.risk_score(4, 3) == 12
    assert risk.risk_score(5, 5) == 25


@pytest.mark.parametrize("likelihood, impact", [(0, 3), (6, 3), (3, 0), (3, 6), (2.5, 3)])
def test_score_rejects_values_outside_one_to_five(likelihood, impact):
    with pytest.raises(ValueError):
        risk.risk_score(likelihood, impact)


@pytest.mark.parametrize(
    "score, expected",
    [
        (1, risk.ACCEPTED),
        (6, risk.ACCEPTED),  # at the acceptance limit
        (7, risk.SIGN_OFF),  # just above it
        (12, risk.SIGN_OFF),  # at the sign-off limit
        (13, risk.NOT_ACCEPTABLE),  # just above it
        (25, risk.NOT_ACCEPTABLE),
    ],
)
def test_acceptance_bands_at_their_edges(config, score, expected):
    assert risk.acceptance_band(score, config) == expected


def test_register_lists_the_eight_risks_from_the_brief(register):
    assert list(register["id"]) == [f"R{number}" for number in range(1, 9)]


def test_every_owner_is_a_role_and_never_a_person(register, config):
    assert set(register["owner_role"]) <= risk.known_roles(config)


def test_scores_are_computed_and_residual_never_exceeds_inherent(register, config):
    for row in register.itertuples():
        assert row.inherent_score == row.inherent_likelihood * row.inherent_impact
        assert row.residual_score == row.residual_likelihood * row.residual_impact
        assert row.residual_score <= row.inherent_score
        assert row.residual_status == risk.acceptance_band(row.residual_score, config)


def test_rationales_are_filled_with_measured_numbers(register):
    for column in ("inherent_rationale", "residual_rationale", "controls", "evidence"):
        for text in register[column]:
            assert "{{" not in text and "}}" not in text
            assert len(text) > 20


def test_an_owner_that_is_not_a_role_is_refused(config, tmp_path):
    text = REGISTER_SOURCE.read_text(encoding="utf-8").replace("Model owner", "A Named Person")
    broken = tmp_path / "risk_register.csv"
    broken.write_text(text, encoding="utf-8")
    metrics = reporting.load_metrics(REPO_ROOT / "reports" / "metrics.json")
    with pytest.raises(ValueError, match="roles"):
        risk.build_register(broken, metrics, config)


def test_register_is_written_as_csv_and_markdown(register, config, tmp_path):
    risk.write_register(register, config, tmp_path)
    saved = pd.read_csv(tmp_path / "risk_register.csv")
    assert list(saved["residual_score"]) == list(register["residual_score"])
    text = (tmp_path / "risk_register.md").read_text(encoding="utf-8")
    for risk_id in register["id"]:
        assert f"## {risk_id}." in text
