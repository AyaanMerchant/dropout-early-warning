"""Tests for the Streamlit prototype, using Streamlit's built-in AppTest.

Each test runs the app against a temporary copy of config.yaml and a
temporary audit database, so the real files are never touched.
"""

import shutil
import sqlite3

import pytest
from streamlit.testing.v1 import AppTest

from src.config import CONFIG_PATH, REPO_ROOT, set_config_value

APP_FILE = str(REPO_ROOT / "app" / "app.py")
TIMEOUT_SECONDS = 180  # the first run scores and explains the whole cohort
PAGES = [
    "Overview",
    "Review queue",
    "Student detail",
    "Fairness report",
    "Model performance",
    "Monitoring",
    "Audit log",
    "Governance",
]


@pytest.fixture
def sandbox(tmp_path, monkeypatch, built_artifacts):
    """Temporary config and audit database for one test."""
    config_copy = tmp_path / "config.yaml"
    shutil.copy(CONFIG_PATH, config_copy)
    database = tmp_path / "audit.sqlite"
    monkeypatch.setenv("DROPOUT_CONFIG_PATH", str(config_copy))
    monkeypatch.setenv("DROPOUT_AUDIT_DB", str(database))
    return {"config": config_copy, "database": database}


def open_page(page, role=None, model_key=None):
    """Start the app and go to one page, optionally as a role and model."""
    app = AppTest.from_file(APP_FILE, default_timeout=TIMEOUT_SECONDS)
    app.run()
    if role:
        app.selectbox(key="role").set_value(role)
    if model_key:
        app.radio(key="model_key").set_value(model_key)
    app.radio(key="page").set_value(page).run()
    return app


def all_text(app):
    """Every piece of text the page shows, joined, for simple assertions."""
    pieces = []
    for kind in ("markdown", "caption", "error", "warning", "success", "info", "header", "subheader"):
        pieces += [str(element.value) for element in getattr(app, kind)]
    return "\n".join(pieces)


def decisions_in(database):
    connection = sqlite3.connect(str(database))
    rows = connection.execute(
        "SELECT decision, is_override, reason, reviewer_role FROM audit_log WHERE event_type = 'decision'"
    ).fetchall()
    connection.close()
    return rows


def click(app, label):
    button = next(button for button in app.button if button.label == label)
    return button.click().run()


# ---------------------------------------------------------------- pages ----
@pytest.mark.parametrize("page", PAGES)
def test_every_page_loads_without_an_exception(sandbox, page):
    app = open_page(page)
    assert not app.exception, [str(error.value) for error in app.exception]
    assert any("DEMO DATA, NOT REAL STUDENTS" in str(warning.value) for warning in app.warning)


def test_overview_states_the_uses_and_the_missing_authentication(sandbox):
    text = all_text(open_page("Overview"))
    assert "Offering voluntary academic or financial support" in text
    for prohibited in ("Admission decisions", "Disciplinary action", "Ranking students"):
        assert prohibited in text
    assert "No real authentication" in text
    assert "Portugal" in text


def test_both_models_can_be_selected_and_say_what_they_may_see(sandbox):
    for model_key in ("A", "B"):
        app = open_page("Review queue", model_key=model_key)
        assert not app.exception
        sidebar_text = "\n".join(str(caption.value) for caption in app.sidebar.caption)
        assert "Never semester 2" in sidebar_text
        assert ("semester 1" in sidebar_text) == (model_key == "B")


# ----------------------------------------------------------- kill switch ----
def test_with_the_kill_switch_on_no_score_is_shown(sandbox):
    set_config_value("model_enabled", False, sandbox["config"])

    for page in ("Review queue", "Student detail"):
        app = open_page(page)
        assert not app.exception
        assert "The model is disabled" in all_text(app)
        assert len(app.metric) == 0  # no score, tier or queue numbers
        for table in app.dataframe:
            assert "risk score" not in table.value.columns
            assert "score" not in table.value.columns

    connection = sqlite3.connect(str(sandbox["database"]))
    scored = connection.execute("SELECT COUNT(*) FROM audit_log WHERE event_type = 'score'").fetchone()[0]
    connection.close()
    assert scored == 0  # nothing was computed, so nothing was logged

    assert "OFF" in all_text(open_page("Overview"))


def test_an_accountable_role_can_switch_the_model_off_with_a_reason(sandbox):
    app = open_page("Review queue", role="Advising lead")
    assert len(app.metric) == 3  # scores are visible before the switch

    click(app, "Switch the model OFF")  # no reason given
    assert any("reason is required" in str(error.value) for error in app.sidebar.error)

    app.text_input(key="kill_switch_reason").set_value("Drift alert under investigation.")
    click(app, "Switch the model OFF")
    assert "The model is disabled" in all_text(app)
    assert len(app.metric) == 0

    connection = sqlite3.connect(str(sandbox["database"]))
    changes = connection.execute(
        "SELECT reviewer_role, reason, details FROM audit_log WHERE event_type = 'change'"
    ).fetchall()
    connection.close()
    assert changes[-1][0] == "Advising lead"
    assert "model_enabled" in changes[-1][2]


def test_an_advisor_who_is_not_accountable_gets_no_kill_switch(sandbox):
    app = open_page("Overview", role="Academic advisor")
    assert not [button for button in app.button if "Switch the model" in button.label]


# -------------------------------------------------------------- override ----
def test_override_without_a_reason_is_rejected_then_accepted_with_one(sandbox):
    app = open_page("Student detail")
    assert app.metric[1].value == "High"  # the first student listed is in the High tier

    app.radio(key="decision_choice").set_value("no action")
    click(app, "Record decision")
    assert any("Decision NOT recorded" in str(error.value) for error in app.error)
    assert decisions_in(sandbox["database"]) == []

    app.radio(key="decision_choice").set_value("no action")
    app.text_area(key="decision_reason").set_value("Already on a support plan since last month.")
    click(app, "Record decision")
    assert any("Decision recorded" in str(message.value) for message in app.success)
    assert decisions_in(sandbox["database"]) == [
        ("no action", 1, "Already on a support plan since last month.", "Academic advisor")
    ]


def test_student_detail_shows_five_plain_language_reasons(sandbox):
    app = open_page("Student detail")
    reasons = [str(m.value) for m in app.markdown if "the risk score" in str(m.value)]
    assert len(reasons) == 5
    assert "Risk score (not a probability)" in [metric.label for metric in app.metric]


# ------------------------------------------------------------ role limits ----
def test_roles_outside_advising_cannot_see_student_scores(sandbox):
    for page in ("Review queue", "Student detail"):
        app = open_page(page, role="System administrator")
        assert not app.exception
        assert "cannot see individual student scores" in all_text(app)
        assert len(app.metric) == 0

    app = open_page("Audit log", role="System administrator")
    assert "Scores and reasons are hidden" in all_text(app)
    for table in app.dataframe:
        assert "score" not in table.value.columns


# -------------------------------------------------------------- monitoring ----
def test_monitoring_alert_fires_only_for_the_shifted_batch(sandbox):
    app = open_page("Monitoring")
    assert any("No drift alert" in str(message.value) for message in app.success)

    app.toggle(key="use_shifted_batch").set_value(True).run()
    assert any("ALERT: drift detected" in str(error.value) for error in app.error)


def test_fairness_page_reports_the_largest_gap_and_the_sensitive_count(sandbox):
    text = all_text(open_page("Fairness report", model_key="B"))
    assert "Largest FNR gap" in text or "meets the FNR gap target" in text
    assert "sensitive" in text
    assert "Too small to judge" in text
