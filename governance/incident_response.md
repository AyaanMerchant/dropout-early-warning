<!-- GENERATED FILE. Edit templates/governance/incident_response.md and run `python run_all.py --docs-only`; numbers come from reports/metrics.json. -->
# Incident response

What counts as an incident, how the model is switched off, who is told, and
how it comes back. Steps marked *done* work in the prototype; steps marked
*proposed* describe how an institution would run them.

## 1. Triggers

| Trigger | How it is noticed | First action | Status |
| --- | --- | --- | --- |
| Drift alert: a feature's stability index is above 0.25 | Monitoring page; `reports/monitoring.md` | Model owner investigates; kill switch if scores cannot be trusted | detection done |
| Drift warning: an index between 0.10 and 0.25 | Monitoring page | Model owner watches the next batch | detection done |
| Fairness gap above 0.10 on a new batch, or clearly worse than at release | Monitoring page; `reports/monitoring.md` | Model owner reports to the Head of student affairs | detection done |
| Suspected prohibited use of scores | Report from any person; audit log | Head of student affairs investigates; kill switch if it continues | proposed |
| Suspected wrong scores or a bug | Advisor escalation; failing test | Kill switch; Model owner investigates | kill switch done |
| Suspected exposure of student data | Report from any person | Kill switch; Data protection lead takes over | proposed |
| Audit log missing, damaged or refusing writes | System administrator; app error | Kill switch until the log works again | proposed |
| Override rate near zero, or very high, over a term | Audit log page | Advising lead reviews with advisors | display done; review proposed |

The stability bands are a convention that depends on sample size and
binning. An alert means "a person must look", not "the model is wrong".

## 2. Kill-switch procedure

**Who may switch the model off:** any accountable role
(Advising lead, Head of student affairs, Academic leadership, Model owner, Data protection lead, System administrator). No approval is needed to switch it off.

**How (done):**

1. In the app, pick your role in the sidebar, type a reason, and press **Switch the model OFF**. A reason is required.
2. Or, without the app: set `model_enabled: false` in `config.yaml`.

**What happens (done, tested):**

- No score is computed or shown. The review queue lists students without scores and the page says the model is disabled.
- Advisors review students manually, as they did before the tool existed.
- The change is written to the audit log with the role, the time and the reason, when it is made in the app. A change made by editing `config.yaml` by hand is not logged automatically and must be entered in `governance/change_log.md`.

Tests: `tests/test_app.py::test_with_the_kill_switch_on_no_score_is_shown`,
`tests/test_app.py::test_an_accountable_role_can_switch_the_model_off_with_a_reason`,
`tests/test_audit.py::test_with_the_model_disabled_no_score_is_computed_or_shown`.

## 3. Who is told (*proposed*)

| Who | When | Why |
| --- | --- | --- |
| Advising lead | At once | Advisors must switch to manual review |
| Model owner | At once | Investigates the cause |
| Head of student affairs | Same working day | Accountable for how scores are used |
| Data protection lead | At once, if data may be exposed | Leads on any data incident |
| Academic leadership | Before the model is switched back on | Signs off the return to use |
| Affected students | If a decision about them may have been wrong | Decided by the Head of student affairs |

The prototype sends no notifications. The audit log is the record.

## 4. Recovery

1. **Contain.** Kill switch on. Note the time and the reason.
2. **Investigate.** The Model owner finds the cause, using the audit log (which model version and which inputs produced which scores) and `reports/monitoring.md`.
3. **Fix.** Correct the data, code or threshold. A changed model gets a new `model_version` in `config.yaml`.
4. **Re-evaluate.** Run `python run_all.py` and `pytest`. Compare performance and the fairness gaps with the released values in `reports/metrics.json`.
5. **Sign off.** Only Model owner, Academic leadership may switch the model back on, with a written reason (*done*: the app refuses other roles).
6. **Record.** Add an entry to `governance/change_log.md`.

## 5. Review after an incident (*proposed*)

Within ten working days the Model owner and the Head of student affairs
write a short review: what happened, which students were affected, whether
any decision must be revisited, what control failed, and what changes. The
risk register is re-scored if the incident shows a score was too low.

## 6. Retraining rule (*proposed*)

No retraining has happened; the prototype has one cohort. The proposed rule:

- Re-evaluate once a term, when real outcomes for a scored cohort are known.
- Retrain, or withdraw the model, when recall at the High threshold on new outcomes falls below 0.80, when a fairness gap is above 0.10 on two batches in a row, or when a drift alert is still present on the next batch.
- A retrained model goes through the same pipeline: choices on validation data, one look at a test split, a new model version, and a change-log entry signed off by the Model owner.
