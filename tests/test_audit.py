"""Tests for the append-only audit log and the kill switch (build step 7)."""

import copy
import sqlite3

import pandas as pd
import pytest

from src import audit, evaluate, features, scoring, train


@pytest.fixture
def connection():
    connection = audit.connect(":memory:")
    yield connection
    connection.close()


def add_decision(connection, tier="High", decision=audit.OFFER_SUPPORT, reason=""):
    audit.record_decision(
        connection,
        student_id="STU-0001",
        model_key="B",
        model_version="1.0.0",
        input_hash="abc",
        score=0.9,
        tier=tier,
        top_reasons=[],
        reviewer_role="Academic advisor",
        decision=decision,
        reason=reason,
    )


# ------------------------------------------------------------ append-only ----
def test_records_can_be_added(connection):
    add_decision(connection)
    log = audit.read_log(connection)
    assert len(log) == 1
    assert log.loc[0, "decision"] == audit.OFFER_SUPPORT
    assert log.loc[0, "timestamp_utc"]


def test_records_cannot_be_updated(connection):
    add_decision(connection)
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        connection.execute("UPDATE audit_log SET decision = 'no action'")
    assert audit.read_log(connection).loc[0, "decision"] == audit.OFFER_SUPPORT


def test_records_cannot_be_deleted(connection):
    add_decision(connection)
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        connection.execute("DELETE FROM audit_log")
    assert len(audit.read_log(connection)) == 1


def test_guards_survive_reopening_the_database(tmp_path):
    path = tmp_path / "audit" / "log.sqlite"
    first = audit.connect(path)
    add_decision(first)
    first.close()

    second = audit.connect(path)
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        second.execute("DELETE FROM audit_log")
    assert len(audit.read_log(second)) == 1
    second.close()


# ---------------------------------------------------------------- override ----
def test_override_without_a_reason_is_rejected(connection):
    with pytest.raises(audit.MissingReasonError):
        add_decision(connection, tier="High", decision=audit.NO_ACTION, reason="   ")
    assert audit.read_log(connection).empty


def test_override_with_a_reason_is_recorded_as_an_override(connection):
    add_decision(connection, tier="High", decision=audit.NO_ACTION, reason="Already in a support plan.")
    log = audit.read_log(connection)
    assert log.loc[0, "is_override"] == 1
    assert log.loc[0, "reason"] == "Already in a support plan."


def test_database_itself_rejects_an_override_without_a_reason(connection):
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            "INSERT INTO audit_log (timestamp_utc, event_type, is_override, reason) "
            "VALUES ('2026-01-01T00:00:00+00:00', 'decision', 1, '')"
        )


def test_no_action_on_a_medium_tier_student_is_not_an_override(connection):
    add_decision(connection, tier="Medium", decision=audit.NO_ACTION, reason="")
    assert audit.read_log(connection).loc[0, "is_override"] == 0


def test_unknown_decision_and_missing_role_are_rejected(connection):
    with pytest.raises(ValueError):
        add_decision(connection, decision="expel")
    with pytest.raises(ValueError):
        audit.record_decision(connection, "STU-0001", "B", "1.0.0", "abc", 0.9, "High", [],
                              reviewer_role="", decision=audit.ESCALATE, reason="")


def test_override_rate_counts_high_tier_decisions_only(connection):
    assert audit.override_rate(audit.read_log(connection)) is None
    add_decision(connection, tier="High", decision=audit.OFFER_SUPPORT)
    add_decision(connection, tier="High", decision=audit.NO_ACTION, reason="Withdrew last week.")
    add_decision(connection, tier="Medium", decision=audit.NO_ACTION)
    assert audit.override_rate(audit.read_log(connection)) == pytest.approx(0.5)


# ------------------------------------------------------------------ changes ----
def test_threshold_and_model_changes_are_logged(connection):
    audit.record_change(
        connection,
        reviewer_role="Model owner",
        what_changed={"high_threshold_B": {"from": 0.5, "to": 0.54}},
        reason="Thresholds re-derived from the validation split.",
        model_version="1.0.0",
    )
    log = audit.read_log(connection)
    assert log.loc[0, "event_type"] == "change"
    assert "high_threshold_B" in log.loc[0, "details"]


# ------------------------------------------------------------ input hashing ----
def test_input_hash_is_stable_and_sensitive_to_any_change():
    row = pd.Series({"Admission grade": 127.3, "Gender": 1})
    reordered = pd.Series({"Gender": 1, "Admission grade": 127.3})
    changed = pd.Series({"Admission grade": 127.4, "Gender": 1})
    assert audit.hash_input_row(row) == audit.hash_input_row(reordered)
    assert audit.hash_input_row(row) != audit.hash_input_row(changed)
    assert len(audit.hash_input_row(row)) == 64


# -------------------------------------------------------------- kill switch ----
@pytest.fixture(scope="module")
def small_bundle(config, splits):
    columns = features.feature_columns(config, "B")
    estimator = train.make_estimators(config)[train.SIMPLE_MODEL_NAME]
    pipeline = train.fit_pipeline(estimator, columns, splits["train"], config)
    scorer, _ = evaluate.calibrate_if_needed(pipeline, splits["validation"], columns, config)
    return {"model_key": "B", "columns": columns, "pipeline": pipeline, "scorer": scorer}


def test_with_the_model_disabled_no_score_is_computed_or_shown(
    config, splits, small_bundle, connection, monkeypatch
):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("The model was called while the kill switch was on.")

    monkeypatch.setattr(train, "dropout_scores", fail_if_called)
    disabled = copy.deepcopy(config)
    disabled["model_enabled"] = False
    cohort = scoring.build_demo_cohort(splits["test"].head(20))

    result = scoring.score_cohort(cohort, small_bundle, splits["train"], disabled, {}, connection)
    assert result is None
    assert audit.read_log(connection).empty  # nothing was scored, so nothing is logged

    visible = scoring.unscored_cohort(cohort)
    assert list(visible.columns) == [scoring.STUDENT_ID]


def test_a_missing_or_odd_kill_switch_value_counts_as_off():
    assert scoring.model_is_enabled({"model_enabled": True}) is True
    assert scoring.model_is_enabled({"model_enabled": False}) is False
    assert scoring.model_is_enabled({}) is False
    assert scoring.model_is_enabled({"model_enabled": "yes"}) is False


def test_scoring_logs_each_student_once(config, splits, small_bundle, connection):
    cohort = scoring.build_demo_cohort(splits["test"].head(15))
    table = scoring.score_cohort(cohort, small_bundle, splits["train"], config, {}, connection)

    assert list(table[scoring.STUDENT_ID]) == [f"STU-{n:04d}" for n in range(1, 16)]
    assert set(table["tier"]) <= {"Low", "Medium", "High"}
    assert all(len(reasons) == 5 for reasons in table["reasons"])
    assert len(audit.read_log(connection)) == 15

    scoring.score_cohort(cohort, small_bundle, splits["train"], config, {}, connection)
    assert len(audit.read_log(connection)) == 15  # a repeat run adds nothing


def test_demo_cohort_has_generated_ids_and_no_names(splits):
    cohort = scoring.build_demo_cohort(splits["test"])
    assert cohort[scoring.STUDENT_ID].is_unique
    assert cohort[scoring.STUDENT_ID].str.fullmatch(r"STU-\d{4}").all()
    assert not {"name", "Name", "email", "photo"} & set(cohort.columns)
