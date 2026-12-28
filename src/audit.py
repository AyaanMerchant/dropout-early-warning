# Role in the governance design: this module is the record-keeping control
# (risk R8). Every scoring event, every advisor decision and every change to
# the model, thresholds or kill switch is written to one SQLite table that
# can only be appended to. The database itself refuses updates and deletes
# (triggers) and refuses an override without a reason (check constraint), so
# the rule does not depend on the app behaving well.

import hashlib
import json
import sqlite3
from datetime import datetime, timezone

import pandas as pd

from src.config import REPO_ROOT

DEFAULT_DB_PATH = REPO_ROOT / "data" / "audit" / "audit_log.sqlite"

OFFER_SUPPORT = "offer support"
NO_ACTION = "no action"
ESCALATE = "escalate"
DECISIONS = [OFFER_SUPPORT, NO_ACTION, ESCALATE]

SCHEMA = """
CREATE TABLE IF NOT EXISTS audit_log (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp_utc TEXT NOT NULL,
    event_type    TEXT NOT NULL CHECK (event_type IN ('score', 'decision', 'change')),
    student_id    TEXT,
    model_key     TEXT,
    model_version TEXT,
    input_hash    TEXT,
    score         REAL,
    tier          TEXT,
    uncertain     INTEGER,
    top_reasons   TEXT,
    reviewer_role TEXT,
    decision      TEXT,
    is_override   INTEGER NOT NULL DEFAULT 0,
    reason        TEXT,
    details       TEXT,
    CHECK (is_override = 0 OR length(trim(coalesce(reason, ''))) > 0)
);

CREATE TRIGGER IF NOT EXISTS audit_log_no_update
BEFORE UPDATE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is append-only: updates are not allowed');
END;

CREATE TRIGGER IF NOT EXISTS audit_log_no_delete
BEFORE DELETE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is append-only: deletes are not allowed');
END;
"""


class MissingReasonError(ValueError):
    """Raised when an advisor overrides the model without giving a reason."""


def connect(path=DEFAULT_DB_PATH):
    """Open the audit database, creating the table and its guards if needed."""
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path))
    connection.executescript(SCHEMA)
    return connection


def now_utc():
    """Current time as an ISO string in UTC, so records sort and compare cleanly."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def hash_input_row(row):
    """Fingerprint the exact inputs a score was computed from.

    Storing a hash instead of the values keeps personal data out of the log
    (data minimisation, risk R5) while still letting an auditor prove later
    which inputs produced a score.
    """
    parts = [f"{column}={row[column]!r}" for column in sorted(row.index)]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def is_override(tier, decision):
    """An override is "no action" on a student the model put in the High tier."""
    return tier == "High" and decision == NO_ACTION


def insert_events(connection, events):
    """Append events (dictionaries of column -> value) in one transaction.

    One transaction means all of them are written or none are, and scoring a
    whole cohort does not wait for the disk once per student.
    """
    with connection:  # commits on success, rolls back on error
        for event in events:
            columns = ", ".join(event)
            placeholders = ", ".join("?" for _ in event)
            connection.execute(
                f"INSERT INTO audit_log ({columns}) VALUES ({placeholders})",
                list(event.values()),
            )


def insert_event(connection, event):
    """Append one event to the log."""
    insert_events(connection, [event])


def score_already_recorded(connection, student_id, model_key, model_version, input_hash):
    """True when this exact scoring event is already in the log.

    The app re-runs on every click; without this check one student would be
    logged as "scored" hundreds of times.
    """
    row = connection.execute(
        "SELECT 1 FROM audit_log WHERE event_type = 'score' AND student_id = ? "
        "AND model_key = ? AND model_version = ? AND input_hash = ? LIMIT 1",
        (student_id, model_key, model_version, input_hash),
    ).fetchone()
    return row is not None


def score_event(student_id, model_key, model_version, input_hash, score, tier, uncertain,
                top_reasons):
    """Build the log record for one scoring event."""
    return {
        "timestamp_utc": now_utc(),
        "event_type": "score",
        "student_id": student_id,
        "model_key": model_key,
        "model_version": model_version,
        "input_hash": input_hash,
        "score": float(score),
        "tier": tier,
        "uncertain": int(uncertain),
        "top_reasons": json.dumps(top_reasons),
    }


def record_score(connection, student_id, model_key, model_version, input_hash, score, tier,
                 uncertain, top_reasons):
    """Log that a student was scored (once per student, model and input)."""
    if score_already_recorded(connection, student_id, model_key, model_version, input_hash):
        return False
    insert_event(
        connection,
        score_event(student_id, model_key, model_version, input_hash, score, tier, uncertain,
                    top_reasons),
    )
    return True


def record_decision(connection, student_id, model_key, model_version, input_hash, score, tier,
                    top_reasons, reviewer_role, decision, reason):
    """Log an advisor's decision. An override without a reason is rejected."""
    if decision not in DECISIONS:
        raise ValueError(f"Unknown decision {decision!r}; expected one of {DECISIONS}.")
    if not reviewer_role:
        raise ValueError("A reviewer role is required for every decision.")

    reason = (reason or "").strip()
    override = is_override(tier, decision)
    if override and not reason:
        raise MissingReasonError(
            "A written reason is required to take no action on a High-tier student."
        )
    insert_event(
        connection,
        {
            "timestamp_utc": now_utc(),
            "event_type": "decision",
            "student_id": student_id,
            "model_key": model_key,
            "model_version": model_version,
            "input_hash": input_hash,
            "score": None if score is None else float(score),
            "tier": tier,
            "top_reasons": json.dumps(top_reasons),
            "reviewer_role": reviewer_role,
            "decision": decision,
            "is_override": int(override),
            "reason": reason,
        },
    )


def record_change(connection, reviewer_role, what_changed, reason, model_version=None):
    """Log a change to the model, a threshold or the kill switch."""
    insert_event(
        connection,
        {
            "timestamp_utc": now_utc(),
            "event_type": "change",
            "model_version": model_version,
            "reviewer_role": reviewer_role,
            "reason": (reason or "").strip(),
            "details": json.dumps(what_changed, sort_keys=True),
        },
    )


def read_log(connection):
    """Return the whole log, newest first, as a table."""
    return pd.read_sql_query("SELECT * FROM audit_log ORDER BY id DESC", connection)


def override_rate(log):
    """Share of decisions on High-tier students that were overrides.

    A rate near zero can mean advisors accept every flag without thinking
    (automation bias, risk R4), so the advising lead should watch it.
    Returns None when no High-tier decision has been recorded yet.
    """
    decisions = log[(log["event_type"] == "decision") & (log["tier"] == "High")]
    if decisions.empty:
        return None
    return float(decisions["is_override"].mean())
