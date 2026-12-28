# Role in the governance design: this module is the single doorway through
# which a score can reach a person. It checks the kill switch first (when the
# model is disabled nothing is computed at all), scores a cohort with the
# saved model, attaches tier, uncertainty flag and plain-language reasons,
# and writes every scoring event to the audit log.

import pandas as pd

from src import audit, explain, tiering, train
from src.config import REPO_ROOT

MODELS_DIR = REPO_ROOT / "models"
STUDENT_ID = "student_id"


def model_is_enabled(config):
    """Read the kill switch. Anything other than an explicit true means off."""
    return config.get("model_enabled") is True


def bundle_path(model_key, models_dir=MODELS_DIR):
    """Where the saved model for "A" or "B" lives."""
    return models_dir / f"model_{model_key}.joblib"


def build_demo_cohort(test_split):
    """Give the held-out students generated IDs for the demo.

    The IDs are made up (STU-0001, ...). The dataset has no names or real
    identifiers, and none are added: this is public demo data, not students.
    """
    cohort = test_split.copy()
    cohort.insert(0, STUDENT_ID, [f"STU-{number:04d}" for number in range(1, len(cohort) + 1)])
    return cohort.reset_index(drop=True)


def unscored_cohort(cohort):
    """What reviewers may see when the model is off: IDs only, no scores."""
    return pd.DataFrame({STUDENT_ID: cohort[STUDENT_ID]})


def score_cohort(cohort, bundle, background, config, codebooks, connection=None):
    """Score every student in `cohort` and return one row per student.

    Returns None when the kill switch is on, without touching the model.
    Columns: student_id, score, tier, uncertain, in_review_queue, reasons
    (a list of dictionaries), input_hash.
    """
    if not model_is_enabled(config):
        return None

    columns = bundle["columns"]
    model_key = bundle["model_key"]
    thresholds = tiering.thresholds_from_config(config, model_key)
    band = config["tiering"]["uncertainty_band"]

    scores = train.dropout_scores(bundle["scorer"], cohort, columns)
    table = tiering.tier_table(scores, thresholds, band)
    table.insert(0, STUDENT_ID, cohort[STUDENT_ID].to_numpy())

    explainer = explain.build_explainer(bundle["pipeline"], background, columns)
    reasons, hashes = [], []
    if explainer is not None:
        contributions = explain.contributions_by_column(
            bundle["pipeline"], explainer, cohort, columns, config
        )
    for position in range(len(cohort)):
        student = cohort.iloc[position]
        hashes.append(audit.hash_input_row(student[columns]))
        if explainer is None:
            reasons.append([])
            continue
        reasons.append(
            explain.top_reasons(
                contributions.iloc[position],
                student,
                codebooks,
                config["fairness"]["sensitive_columns"],
            )
        )
    table["reasons"] = reasons
    table["input_hash"] = hashes

    if connection is not None:
        log_scores(connection, table, model_key, config["model_version"])
    return table


def log_scores(connection, table, model_key, model_version):
    """Write one 'score' event per student to the audit log (skips repeats)."""
    events = []
    for row in table.itertuples():
        if audit.score_already_recorded(
            connection, row.student_id, model_key, model_version, row.input_hash
        ):
            continue
        events.append(
            audit.score_event(
                student_id=row.student_id,
                model_key=model_key,
                model_version=model_version,
                input_hash=row.input_hash,
                score=row.score,
                tier=row.tier,
                uncertain=row.uncertain,
                top_reasons=row.reasons,
            )
        )
    audit.insert_events(connection, events)
