# Demo checklist

The manual script for the viva, with the result of each step.

**Recorded run.** 28 December 2026, on the build laptop (Windows 11,
Python {{ run.python_version }}, Streamlit {{ run.package_versions.streamlit }}), app started with `streamlit run app/app.py`
and driven in a browser by the AI coding assistant that built the project.
Model version {{ run.model_version }}, Model A selected, role "Academic advisor" unless stated.

**[TO BE COMPLETED BY THE STUDENT]** Repeat the seven steps yourself on the
laptop you will use at the viva and add your own date and result below. A
run by the builder is not a substitute for your own rehearsal.

| # | Step | What to do | What was seen in the recorded run | Result |
| --- | --- | --- | --- | --- |
| 1 | Open the app and read out the intended and prohibited uses | Start the app; the Overview page opens first | "DEMO DATA, NOT REAL STUDENTS" banner; the intended use; the five prohibited uses; data origin, model version, kill-switch state and the note that there is no real authentication | pass |
| 2 | Open a High-tier student and explain the top reasons | Page "Student detail"; the first student listed is the highest-scoring one in the queue | Student STU-0579: a risk score labelled "not a probability", suggested tier High, uncertainty flag "No", and five reasons in plain language, each with "raises" or "lowers the risk score" | pass |
| 3 | Try to override without a reason and show the rejection | Choose "no action", leave the reason empty, press "Record decision" | Red message: "Decision NOT recorded. A written reason is required to take no action on a High-tier student." Nothing was added to the log | pass |
| 4 | Override with a reason and show the new audit record | Type a reason, press "Record decision", then open page "Audit log" | Green message "Decision recorded in the audit log: no action."; the Audit log page showed a new "decision" record for STU-0579 with model A and version {{ run.model_version }}, and the Review queue showed "no action" as that student's latest decision | pass |
| 5 | Show the fairness report and name the largest gap | Page "Fairness report" | For Model A: the largest false negative rate gap is {{ models.A.test.worst_fnr_gap }} on {{ models.A.test.worst_fnr_gap_attribute }}; attributes above the {{ settings.fnr_gap_target | .2f }} target: {{ fairness.A.deployed_test_attributes_above_target }}; too small to judge: {{ fairness.A.deployed_test_attributes_not_judged }}. (Switch to Model B to show {{ models.B.test.worst_fnr_gap }} on {{ models.B.test.worst_fnr_gap_attribute }}.) | pass |
| 6 | Load the shifted batch and show the monitoring alert | Page "Monitoring": first "No drift alert"; then turn on "Load the deliberately shifted batch" | Red message: "ALERT: drift detected in {{ monitoring.shifted_batch.alerts }} column(s): {{ monitoring.shifted_batch.alert_columns }}." | pass |
| 7 | Turn the kill switch on and show the scores disappear | Role "Advising lead"; page "Review queue"; type a reason in the sidebar and press "Switch the model OFF" | Before: {{ models.A.test.review_queue_size }} students in the queue with scores and tiers. After: "The model is disabled (kill switch). No risk scores are computed or shown.", and the queue lists student IDs only. The sidebar shows "the model is OFF" | pass |

## Also checked in the recorded run

| Check | What was seen | Result |
| --- | --- | --- |
| Switching the model back on as "Advising lead" | Refused: only {{ settings.may_re_enable_roles }} may switch it back on. The model stayed off | pass |
| Switching the model back on as "Model owner", with a reason | The sidebar showed "the model is ON" again | pass |
| Student scores for a role outside advising ("Model owner") | "The role 'Model owner' cannot see individual student scores." | pass |
| Governance page | The risk register rendered from `governance/risk_register.md` | pass |

## Before the viva

- Run `python run_all.py` and `pytest` once on the viva laptop.
- Check that `model_enabled` is `true` in `config.yaml` before you start, and switch the model back on after step 7 (role "Model owner").
- The recorded run left its own records in the local audit log (`data/audit/audit_log.sqlite`, not in Git). To start the viva with an empty log, close the app and delete that file; the app creates a new one.
- The app follows the browser's light or dark theme.
- Know which role can do what: only {{ settings.advising_roles }} see student scores; any accountable role can switch the model off.

## Your own run

| Date | Laptop | Steps 1 to 7 | Notes |
| --- | --- | --- | --- |
| [TO BE COMPLETED BY THE STUDENT] | | | |
