# Role in the governance design: this app is where the controls meet a
# person. It shows the intended and prohibited uses, puts only High-tier and
# uncertain students in front of an advisor, explains each score, forces a
# written reason for an override, records every decision in the append-only
# log, limits student-level scores to advising roles, and honours the kill
# switch. It never acts on a student by itself.
#
# Start it with:  streamlit run app/app.py

import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))  # lets `src` be imported when Streamlit runs this file

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from src import audit, data, fairness, features, monitor, reporting, scoring, tiering, train  # noqa: E402
from src.config import CONFIG_PATH, load_config, set_config_value  # noqa: E402
from src.data import TARGET_NAME  # noqa: E402

# Tests point these at temporary copies so they never touch the real files.
ACTIVE_CONFIG_PATH = Path(os.environ.get("DROPOUT_CONFIG_PATH", CONFIG_PATH))
AUDIT_DB_PATH = Path(os.environ.get("DROPOUT_AUDIT_DB", audit.DEFAULT_DB_PATH))

REPORTS_DIR = REPO_ROOT / "reports"
GOVERNANCE_DIR = REPO_ROOT / "governance"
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
NOT_SCORED = "not scored"


# --------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------
def missing_artifacts():
    """List what `python run_all.py` should have produced but is not there."""
    needed = [
        data.raw_dir(load_config(ACTIVE_CONFIG_PATH)) / data.RAW_DATA_FILE,
        REPORTS_DIR / "metrics.json",
        scoring.bundle_path("A"),
        scoring.bundle_path("B"),
    ]
    return [str(path.relative_to(REPO_ROOT)) for path in needed if not path.exists()]


@st.cache_resource
def load_static():
    """Load everything that does not change while the app runs (cached)."""
    config = load_config(ACTIVE_CONFIG_PATH)
    splits = data.load_splits(config)
    return {
        "train": splits["train"],
        "cohort": scoring.build_demo_cohort(splits["test"]),
        "codebooks": data.load_codebooks(config),
        "bundles": {key: train.load_bundle(scoring.bundle_path(key)) for key in features.MODEL_KEYS},
        "metrics": reporting.load_metrics(REPORTS_DIR / "metrics.json"),
    }


def scored_cohort(static, config, model_key, connection):
    """Score the demo cohort once per session, or return None if disabled.

    The cache key holds the model version and thresholds, so a change to
    either one triggers a fresh, freshly logged scoring run.
    """
    if not scoring.model_is_enabled(config):
        for key in [name for name in st.session_state if str(name).startswith("scores|")]:
            del st.session_state[key]  # nothing scored may linger on screen
        return None
    thresholds = tiering.thresholds_from_config(config, model_key)
    cache_key = f"scores|{model_key}|{config['model_version']}|{thresholds}"
    if cache_key not in st.session_state:
        st.session_state[cache_key] = scoring.score_cohort(
            static["cohort"],
            static["bundles"][model_key],
            static["train"],
            config,
            static["codebooks"],
            connection,
        )
    return st.session_state[cache_key]


def read_table(name):
    """Read one of the generated result tables."""
    return pd.read_csv(REPORTS_DIR / "tables" / f"{name}.csv")


# --------------------------------------------------------------------------
# Sidebar
# --------------------------------------------------------------------------
def all_roles(config):
    """Advising roles first, then the other accountable roles, no repeats."""
    roles = list(config["roles"]["advising"])
    roles += [role for role in config["roles"]["accountable"] if role not in roles]
    return roles


def kill_switch_panel(config, role, connection):
    """Show the kill-switch state and let an accountable role change it."""
    enabled = scoring.model_is_enabled(config)
    st.sidebar.markdown("---")
    st.sidebar.markdown(f"**Kill switch:** the model is **{'ON' if enabled else 'OFF'}**")

    if role not in config["roles"]["accountable"]:
        st.sidebar.caption("Only an accountable role can switch the model off.")
        return
    with st.sidebar.form("kill_switch_form", clear_on_submit=True):
        reason = st.text_input("Reason (required, goes to the audit log)", key="kill_switch_reason")
        label = "Switch the model OFF" if enabled else "Switch the model back ON"
        submitted = st.form_submit_button(label)
    if not submitted:
        return
    if not reason.strip():
        st.sidebar.error("A reason is required to change the kill switch.")
        return
    if not enabled and role not in config["roles"]["may_re_enable"]:
        st.sidebar.error(
            "Any accountable role may switch the model off, but only "
            f"{' or '.join(config['roles']['may_re_enable'])} may switch it back on."
        )
        return
    set_config_value("model_enabled", not enabled, ACTIVE_CONFIG_PATH)
    audit.record_change(
        connection,
        reviewer_role=role,
        what_changed={"model_enabled": {"from": enabled, "to": not enabled}},
        reason=reason,
        model_version=config["model_version"],
    )
    st.rerun()


def sidebar(config, static, connection):
    """Draw the sidebar and return (page, role, model_key)."""
    st.sidebar.title("Early warning prototype")
    page = st.sidebar.radio("Page", PAGES, key="page")
    role = st.sidebar.selectbox("Your role (no real login)", all_roles(config), key="role")
    model_key = st.sidebar.radio(
        "Model",
        features.MODEL_KEYS,
        format_func=lambda key: features.MODEL_DESCRIPTIONS[key],
        key="model_key",
    )
    bundle = static["bundles"][model_key]
    allowed_groups = ", ".join(name.replace("_", " ") for name in config["feature_sets"][model_key])
    st.sidebar.caption(
        f"Allowed to see: {allowed_groups}. Never semester 2. "
        f"This model uses {len(bundle['columns'])} columns "
        f"(variant: {bundle['variant'].replace('_', ' ')})."
    )
    kill_switch_panel(config, role, connection)
    return page, role, model_key


def is_advising_role(config, role):
    """Only advising roles may see a student's score (prohibited-use control)."""
    return role in config["roles"]["advising"]


def refuse_student_level_view(role):
    """Explain why a non-advising role cannot open student scores."""
    st.error(
        f"The role '{role}' cannot see individual student scores. Sharing scores "
        "outside the advising role is a prohibited use of this system."
    )


def show_disabled_notice():
    """The manual-review notice shown whenever the kill switch is on."""
    st.error(
        "The model is disabled (kill switch). No risk scores are computed or shown. "
        "Review students manually and follow governance/incident_response.md."
    )


# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------
def page_overview(config, static, model_key):
    st.header("Overview")
    st.subheader("Intended use")
    st.write(config["intended_use"])
    st.subheader("Prohibited uses")
    for use in config["prohibited_uses"]:
        st.markdown(f"- {use}")

    st.subheader("What you are looking at")
    data_facts = static["metrics"]["data"]
    st.markdown(
        f"- **Data origin:** UCI dataset 697, students of the Polytechnic Institute of "
        f"Portalegre, Portugal, enrolled 2008/2009 to 2018/2019. {data_facts['rows_used']} "
        f"students are used ({data_facts['rows_excluded_enrolled']} still-enrolled students "
        f"are excluded). **Not validated for any other university or country.**\n"
        f"- **Model version:** {config['model_version']}\n"
        f"- **Kill switch:** the model is "
        f"{'ON' if scoring.model_is_enabled(config) else 'OFF (scores hidden)'}\n"
        f"- **No real authentication:** this prototype has no login. A reviewer picks a "
        f"role from a dropdown, so role limits here only demonstrate the intended control.\n"
        f"- **Aligned with, not compliant with:** this student prototype is measured "
        f"against NIST AI RMF 1.0, the EU AI Act and ISO/IEC 42001. It is not audited or certified."
    )

    st.subheader("Who decides what")
    st.table(
        pd.DataFrame(
            [
                ("Compute risk score and tier", "Automated", "Logged with model version"),
                ("List top reasons for the score", "Automated", "Explanation, not a decision"),
                ("Place a student in the review queue", "Automated", "High tier and uncertain cases only"),
                ("Offer support, take no action, or escalate", "Advisor", "A reason is mandatory when overriding the model"),
                ("Change thresholds or retrain", "Model owner with sign-off", "Recorded in the change log"),
                ("Switch the model off", "Any accountable role", "Kill switch in the sidebar"),
            ],
            columns=["Step", "Who decides", "Notes"],
        )
    )
    facts = static["metrics"]["models"][model_key]
    st.caption(
        f"Selected: {features.MODEL_DESCRIPTIONS[model_key]}. Deployed variant: "
        f"{facts['deployed_variant'].replace('_', ' ')}, {facts['algorithm'].replace('_', ' ')}."
    )


def latest_decisions(connection, model_key):
    """The most recent decision per student for this model, if any."""
    log = audit.read_log(connection)
    decisions = log[(log["event_type"] == "decision") & (log["model_key"] == model_key)]
    return decisions.drop_duplicates("student_id").set_index("student_id")["decision"]


def page_review_queue(config, static, model_key, role, scores, connection):
    st.header("Review queue")
    if not is_advising_role(config, role):
        refuse_student_level_view(role)
        return
    if scores is None:
        show_disabled_notice()
        st.dataframe(scoring.unscored_cohort(static["cohort"]), hide_index=True)
        return

    queue = scores[scores["in_review_queue"]].sort_values("score", ascending=False)
    decisions = latest_decisions(connection, model_key)
    table = queue[[scoring.STUDENT_ID, "score", "tier", "uncertain"]].copy()
    table["latest decision"] = [decisions.get(student, "") for student in table[scoring.STUDENT_ID]]
    table = table.rename(columns={"score": "risk score", "uncertain": "uncertain, review carefully"})

    first, second, third = st.columns(3)
    first.metric("Students in the queue", len(queue))
    second.metric("High tier", int((queue["tier"] == "High").sum()))
    third.metric("Uncertain (near the threshold)", int(queue["uncertain"].sum()))
    st.caption(
        "Students in the High tier or within the uncertainty band, highest risk score first. "
        "The number is a risk score, not a chance of dropout. Open a student on the "
        "'Student detail' page to see the reasons and record a decision."
    )
    st.dataframe(table, hide_index=True, column_config={"risk score": st.column_config.NumberColumn(format="%.3f")})


def show_reasons(reasons):
    """List the top reasons, with a clear notice on sensitive attributes."""
    for reason in reasons:
        arrow = "raises" if reason["direction"] == "raises risk" else "lowers"
        flag = "  **[sensitive attribute]**" if reason["sensitive"] else ""
        st.markdown(f"- **{reason['label']}**: {reason['value']} - {arrow} the risk score{flag}")
    if any(reason["sensitive"] for reason in reasons):
        st.warning(
            "One or more of these reasons is a sensitive attribute. It is shown so the "
            "explanation is honest, but it must NOT be the basis for your decision."
        )


def decision_form(config, student_id, model_key, role, row, connection):
    """The advisor's decision form. An override without a reason is rejected."""
    tier = NOT_SCORED if row is None else row["tier"]
    with st.form("decision_form"):
        decision = st.radio("Decision", audit.DECISIONS, key="decision_choice")
        reason = st.text_area(
            "Reason (required if you take no action on a High-tier student)",
            key="decision_reason",
        )
        submitted = st.form_submit_button("Record decision")
    if not submitted:
        return
    try:
        audit.record_decision(
            connection,
            student_id=student_id,
            model_key=model_key,
            model_version=config["model_version"],
            input_hash=None if row is None else row["input_hash"],
            score=None if row is None else row["score"],
            tier=tier,
            top_reasons=[] if row is None else row["reasons"],
            reviewer_role=role,
            decision=decision,
            reason=reason,
        )
    except audit.MissingReasonError as error:
        st.error(f"Decision NOT recorded. {error}")
        return
    st.success(f"Decision recorded in the audit log: {decision}.")


def page_student_detail(config, static, model_key, role, scores, connection):
    st.header("Student detail")
    if not is_advising_role(config, role):
        refuse_student_level_view(role)
        return

    if scores is None:
        show_disabled_notice()
        student_ids = list(static["cohort"][scoring.STUDENT_ID])
    else:
        # Queue students first (highest score first), then everyone else.
        ordered = scores.sort_values(["in_review_queue", "score"], ascending=[False, False])
        student_ids = list(ordered[scoring.STUDENT_ID])
    student_id = st.selectbox("Student (generated demo ID)", student_ids, key="student_id")

    row = None
    if scores is not None:
        row = scores.set_index(scoring.STUDENT_ID).loc[student_id]
        first, second, third = st.columns(3)
        first.metric("Risk score (not a probability)", f"{row['score']:.3f}")
        second.metric("Suggested tier", row["tier"])
        third.metric("Uncertain?", "Yes - review carefully" if row["uncertain"] else "No")
        thresholds = tiering.thresholds_from_config(config, model_key)
        st.caption(
            f"High tier starts at {thresholds['high']}, Medium at {thresholds['medium']}. "
            f"Scores within {config['tiering']['uncertainty_band']} of the High threshold are uncertain."
        )
        st.subheader("Top five reasons for this score")
        show_reasons(row["reasons"])

    st.subheader("Your decision")
    st.caption(
        "The tier is a suggestion. You decide. Ask yourself what you would do without the "
        "score, and record a reason whenever you disagree with it."
    )
    decision_form(config, student_id, model_key, role, row, connection)

    history = audit.read_log(connection)
    history = history[(history["student_id"] == student_id) & (history["event_type"] == "decision")]
    if not history.empty:
        st.subheader("Earlier decisions for this student")
        st.dataframe(
            history[["timestamp_utc", "model_key", "reviewer_role", "decision", "is_override", "reason"]],
            hide_index=True,
        )


def page_fairness(config, static, model_key):
    st.header("Fairness report")
    facts = static["metrics"]["fairness"][model_key]
    target = facts["fnr_gap_target"]
    deployed = facts["test"][facts["chosen_variant"]]

    st.markdown(
        f"**Primary criterion:** the false negative rate (FNR) gap between groups, because a "
        f"missed at-risk student loses support. **Secondary:** the selection rate gap, because "
        f"being flagged can stigmatise. Project target: FNR gap of at most {target} per attribute. "
        f"Groups with fewer than {config['fairness']['min_group_size']} students are too small to judge."
    )
    if facts["deployed_test_target_met"]:
        st.success("The deployed variant meets the FNR gap target on every judged attribute (test split).")
    else:
        st.error(
            f"Target missed on the test split for: "
            f"{', '.join(facts['deployed_test_attributes_above_target'])}. Largest FNR gap: "
            f"{deployed['worst_fnr_gap']:.3f} on '{deployed['worst_fnr_gap_attribute']}'. "
            f"This is recorded as residual risk R1, not hidden."
        )
    st.caption(f"Variant choice: {facts['choice_reason']}")
    st.caption(
        "Too small to judge: " + ", ".join(facts["deployed_test_attributes_not_judged"])
    )

    st.subheader("The two gaps per attribute (deployed variant, test split)")
    gaps = read_table(f"fairness_gaps_{model_key}")
    st.dataframe(gaps[gaps["variant"] == facts["chosen_variant"]].drop(columns="variant"), hide_index=True)

    st.subheader("Group metrics (deployed variant, test split)")
    st.dataframe(read_table(f"fairness_groups_{model_key}"), hide_index=True)

    st.subheader("Trade-off: performance against both gaps")
    st.dataframe(read_table("fairness_tradeoff"), hide_index=True)
    st.caption(
        "The threshold optimizer needs the sensitive attribute at prediction time, sets a "
        "different threshold per group and can randomise decisions. It is compared here but "
        "never deployed automatically; see governance/model_card.md."
    )
    st.image(str(REPORTS_DIR / "figures" / f"fairness_fnr_by_group_{model_key}.png"))

    st.subheader("Sensitive attributes among the top reasons")
    explanation = static["metrics"]["explanations"][model_key]
    st.write(
        f"{explanation.get('students_with_sensitive_top_reason', 'n/a')} of "
        f"{explanation['cohort_size']} students in the demo cohort have at least one sensitive "
        f"attribute among their top five reasons. Each one is shown with a notice that it must "
        f"not be the basis for the advisor's decision."
    )


def page_performance(config, static, model_key):
    st.header("Model performance")
    facts = static["metrics"]["models"][model_key]
    test = facts["test"]
    st.markdown(
        f"Test split, {test['rows']} students, used once after every choice was fixed. "
        f"Deployed variant: **{facts['deployed_variant'].replace('_', ' ')}** "
        f"({facts['algorithm'].replace('_', ' ')}, {facts['features_used']} columns). "
        f"A majority-class guess would be {test['majority_baseline_accuracy']:.3f} accurate."
    )
    st.subheader("Test metrics with 95% bootstrap confidence intervals")
    st.dataframe(read_table("performance_test"), hide_index=True)
    st.caption(
        f"Threshold metrics use the High-tier threshold {facts['thresholds']['high']}, chosen on "
        f"validation for recall of at least {config['tiering']['high_min_validation_recall']}. "
        f"Test calibration error: {test['calibration_error']:.3f}."
    )
    counts = test["tier_counts"]
    st.write(
        f"Tiers on the test split: High {counts['High']}, Medium {counts['Medium']}, "
        f"Low {counts['Low']}; {test['uncertain_count']} uncertain; "
        f"review queue {test['review_queue_size']}."
    )
    for figure in ("confusion_matrices.png", "calibration_curve.png", "roc_pr_curves.png"):
        st.image(str(REPORTS_DIR / "figures" / figure))


def page_monitoring(config, static, model_key, scores_enabled):
    st.header("Monitoring")
    settings = config["monitoring"]
    st.markdown(
        f"Each feature of a new batch is compared with the training data using the population "
        f"stability index (PSI). Below {settings['psi_warning']} stable, up to "
        f"{settings['psi_alert']} warning, above that alert. These bands are a convention that "
        f"depends on sample size and binning, not a statistical test."
    )
    use_shifted = st.toggle("Load the deliberately shifted batch", key="use_shifted_batch")
    batch = static["cohort"]
    if use_shifted:
        batch = monitor.make_shifted_batch(batch, config)
        st.caption(
            f"Shift applied: age +{settings['shifted_batch']['age_years_added']} years, "
            f"unemployment +{settings['shifted_batch']['unemployment_points_added']} points, "
            f"{settings['shifted_batch']['share_fees_set_to_overdue']:.0%} of students set to overdue fees."
        )

    reference = monitor.build_reference(static["train"], features.feature_columns(config, "B"), config)
    table = monitor.psi_table(reference, batch, config)
    summary = monitor.summarise(table)
    if summary["alerts"]:
        st.error(
            f"ALERT: drift detected in {summary['alerts']} column(s): "
            f"{', '.join(summary['alert_columns'])}. Follow governance/incident_response.md."
        )
    elif summary["warnings"]:
        st.warning(f"Warning in: {', '.join(summary['warning_columns'])}.")
    else:
        st.success("No drift alert: every column is in the stable band.")
    st.dataframe(table, hide_index=True, column_config={"psi": st.column_config.NumberColumn(format="%.3f")})

    st.subheader("Fairness gaps on this batch")
    if not scores_enabled:
        st.info("The model is disabled, so no flags exist to audit.")
    else:
        bundle = static["bundles"][model_key]
        thresholds = tiering.thresholds_from_config(config, model_key)
        flags = train.dropout_scores(bundle["scorer"], batch, bundle["columns"]) >= thresholds["high"]
        groups = fairness.describe_groups(batch, config, static["codebooks"])
        _, gaps = fairness.audit(batch[TARGET_NAME], flags, groups, config)
        for line in monitor.fairness_lines(gaps, config["fairness"]["fnr_gap_target"]):
            st.markdown(line)
        st.caption(
            f"Share of this batch in the High tier: {flags.mean():.1%}. Read the gaps together "
            "with this share: when drift pushes more students over the threshold, the gaps can "
            "shrink without the model being any fairer."
        )
    if use_shifted:
        st.image(str(REPORTS_DIR / "figures" / "psi_shifted_batch.png"))


def page_audit_log(config, role, connection):
    st.header("Audit log")
    st.caption(
        "Read-only. The database refuses updates and deletes, so past records cannot be changed."
    )
    log = audit.read_log(connection)
    rate = audit.override_rate(log)
    first, second = st.columns(2)
    first.metric("Records", len(log))
    second.metric("Override rate on High-tier decisions", "n/a" if rate is None else f"{rate:.0%}")
    st.caption(
        "An override rate near zero can mean advisors accept every flag (automation bias, risk R4)."
    )
    if not is_advising_role(config, role):
        log = log.drop(columns=["score", "tier", "uncertain", "top_reasons"])
        st.info("Scores and reasons are hidden for roles outside advising.")

    event_types = st.multiselect(
        "Event type", ["score", "decision", "change"], default=["decision", "change"], key="log_events"
    )
    roles = st.multiselect("Reviewer role", sorted(log["reviewer_role"].dropna().unique()), key="log_roles")
    shown = log[log["event_type"].isin(event_types)]
    if roles:
        shown = shown[shown["reviewer_role"].isin(roles)]
    # Who decided what, and why, comes first; the technical columns follow.
    first = ["timestamp_utc", "event_type", "student_id", "reviewer_role", "decision",
             "is_override", "reason"]
    shown = shown[first + [column for column in shown.columns if column not in first]]
    st.dataframe(shown, hide_index=True)
    st.download_button(
        "Download these records as CSV",
        shown.to_csv(index=False).encode("utf-8"),
        file_name="audit_log_export.csv",
        mime="text/csv",
    )


def page_governance():
    st.header("Governance")
    st.caption("Rendered from the files in governance/. Each control points to its evidence.")
    documents = {
        "Risk register": "risk_register.md",
        "Framework mapping": "framework_mapping.md",
        "Model card": "model_card.md",
        "Datasheet": "datasheet.md",
        "Human oversight policy": "human_oversight_policy.md",
        "Incident response": "incident_response.md",
        "Change log": "change_log.md",
    }
    available = {title: name for title, name in documents.items() if (GOVERNANCE_DIR / name).exists()}
    if not available:
        st.info("No governance documents found yet.")
        return
    title = st.selectbox("Document", list(available), key="governance_document")
    text = (GOVERNANCE_DIR / available[title]).read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if not line.startswith("<!--")]  # hide the generator note
    st.markdown("\n".join(lines))


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def main():
    st.set_page_config(page_title="Dropout early warning (prototype)", layout="wide")
    missing = missing_artifacts()
    if missing:
        st.error("Run `python run_all.py` first. Missing: " + ", ".join(missing))
        st.stop()

    config = load_config(ACTIVE_CONFIG_PATH)  # read fresh: the kill switch may have changed
    static = load_static()
    connection = audit.connect(AUDIT_DB_PATH)
    try:
        page, role, model_key = sidebar(config, static, connection)
        st.warning("DEMO DATA, NOT REAL STUDENTS. Public dataset with generated IDs.")

        needs_scores = page in ("Review queue", "Student detail") and is_advising_role(config, role)
        scores = scored_cohort(static, config, model_key, connection) if needs_scores else None

        if page == "Overview":
            page_overview(config, static, model_key)
        elif page == "Review queue":
            page_review_queue(config, static, model_key, role, scores, connection)
        elif page == "Student detail":
            page_student_detail(config, static, model_key, role, scores, connection)
        elif page == "Fairness report":
            page_fairness(config, static, model_key)
        elif page == "Model performance":
            page_performance(config, static, model_key)
        elif page == "Monitoring":
            page_monitoring(config, static, model_key, scoring.model_is_enabled(config))
        elif page == "Audit log":
            page_audit_log(config, role, connection)
        elif page == "Governance":
            page_governance()
    finally:
        connection.close()


main()
