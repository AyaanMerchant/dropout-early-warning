<!-- GENERATED FILE. Edit templates/governance/risk_register.csv and run `python run_all.py --docs-only`. -->
# Risk register

**Method.** Likelihood (1 to 5) times impact (1 to 5) gives a score of 1 to 25. A residual score of 6 or less is accepted; above that and up to 12 needs owner sign-off and monitoring; anything higher is not acceptable without further controls. *Inherent* means before the controls, *residual* means with the controls that exist in this prototype.

**Status of the scores.** Every likelihood and impact below is a *proposed* judgment with a one-line rationale. The scores and the acceptance labels are computed from them by `src/risk.py`. The numbers quoted in the rationales come from `reports/metrics.json`. Owners are roles, not people.

| ID | Risk event | Owner role | Inherent (L x I) | Residual (L x I) | Residual status |
| --- | --- | --- | --- | --- | --- |
| R1 | At-risk students in one group are missed more often | Model owner | 5 x 4 = 20 | 4 x 3 = 12 | needs owner sign-off and monitoring |
| R2 | Scores are reused for punitive or admission decisions | Head of student affairs | 3 x 5 = 15 | 2 x 5 = 10 | needs owner sign-off and monitoring |
| R3 | Predictions are wrong for local students | Academic leadership | 5 x 4 = 20 | 3 x 4 = 12 | needs owner sign-off and monitoring |
| R4 | Advisors accept every flag | Advising lead | 4 x 3 = 12 | 3 x 3 = 9 | needs owner sign-off and monitoring |
| R5 | Sensitive student data is exposed | Data protection lead | 3 x 5 = 15 | 1 x 2 = 2 | accepted |
| R6 | Reported performance is inflated | Model owner | 4 x 4 = 16 | 3 x 3 = 9 | needs owner sign-off and monitoring |
| R7 | Performance decays over time | Model owner | 4 x 3 = 12 | 4 x 2 = 8 | needs owner sign-off and monitoring |
| R8 | Decisions cannot be reconstructed | System administrator | 3 x 4 = 12 | 2 x 4 = 8 | needs owner sign-off and monitoring |

## R1. At-risk students in one group are missed more often

- **Cause:** Error rates differ by group
- **Owner role:** Model owner
- **Controls:** Fairness audit on every sensitive attribute; three mitigation variants compared; false negative rate gap target of 0.10; gaps recomputed on every monitored batch
- **Which controls exist:** Done: audit, three-variant comparison, gap target, monitoring. Proposed: further mitigation for Model B and a human decision on whether to adopt the threshold optimizer
- **Inherent score:** 5 x 4 = 20. Without mitigation the gap is measured, not hypothetical: the baseline models' worst false negative rate gaps on the test split are 0.441 (Model A, Scholarship holder) and 0.248 (Model B, Scholarship holder). A missed student is not offered support, and the misses fall on one group.
- **Residual score:** 4 x 3 = 12 (needs owner sign-off and monitoring). Likelihood stays high because the target is still missed: the deployed Model A's worst gap is 0.130 (Age band) and the deployed Model B's is 0.248 (Scholarship holder), and these attributes cannot be judged at all because their groups are too small: International, Educational special needs, Nacionality. Impact is one level lower because a flag only adds an offer of support, so a missed flag takes away nothing a student already has, and the gaps are re-measured on every batch. If impact is judged to stay at 4, the score moves into the 'not acceptable' band and Model B must not be used without further controls.
- **Evidence:** reports/tables/fairness_tradeoff.md; reports/tables/fairness_gaps_A.md; reports/tables/fairness_gaps_B.md; reports/figures/fairness_fnr_by_group_A.png; reports/figures/fairness_fnr_by_group_B.png; tests/test_fairness.py; reports/monitoring.md
- **Scores:** Proposed - awaiting the student's confirmation

## R2. Scores are reused for punitive or admission decisions

- **Cause:** Nothing stops function creep
- **Owner role:** Head of student affairs
- **Controls:** Prohibited-use notice on the Overview page and in the model card; student-level scores shown to advising roles only; append-only audit log of every decision; human oversight policy
- **Which controls exist:** Done: notice, role-limited views, audit log, policy text. Limit: the role is picked from a dropdown, so the role limit demonstrates the intended control and cannot be enforced without real authentication (out of scope for the prototype)
- **Inherent score:** 3 x 5 = 15. Any office that holds a per-student risk score can be asked to use it for something else. A punitive or admission use would harm the student severely and is hard to reverse.
- **Residual score:** 2 x 5 = 10 (needs owner sign-off and monitoring). Likelihood drops one level: roles outside advising are shown no student score in the app (tested) and every decision is logged with the reviewer role. It does not drop further because the prototype has no real authentication. Impact is unchanged, because the controls make misuse harder and visible, not less harmful.
- **Evidence:** app/app.py; tests/test_app.py::test_roles_outside_advising_cannot_see_student_scores; tests/test_app.py::test_overview_states_the_uses_and_the_missing_authentication; governance/human_oversight_policy.md; governance/model_card.md
- **Scores:** Proposed - awaiting the student's confirmation

## R3. Predictions are wrong for local students

- **Cause:** The model was trained on Portuguese data
- **Owner role:** Academic leadership
- **Controls:** Limit stated in the app, the model card and the datasheet; no deployment claim; local validation plan; drift check on every batch
- **Which controls exist:** Done: stated limit, no deployment claim, drift check. Proposed: validation on local (Pakistani) student data before any real use
- **Inherent score:** 5 x 4 = 20. All 3630 students used for training and testing come from one Portuguese polytechnic, enrolled 2008/2009 to 2018/2019. Used on local students without any check, wrong predictions are close to certain and would send support to the wrong people.
- **Residual score:** 3 x 4 = 12 (needs owner sign-off and monitoring). There is no measurement on local students, so there is no evidence that the model transfers. Likelihood is lower only because the prototype is not used on real students and says so on its first page. The drift check raised 3 alert(s) on the deliberately shifted batch and 0 on the unshifted one, so a different population would show up in the inputs. For any real deployment the residual score equals the inherent score until local validation is done.
- **Evidence:** governance/model_card.md; governance/datasheet.md; reports/monitoring.md; tests/test_monitor.py; app/app.py
- **Scores:** Proposed - awaiting the student's confirmation

## R4. Advisors accept every flag

- **Cause:** Automation bias
- **Owner role:** Advising lead
- **Controls:** A written reason is mandatory to override a High-tier flag; scores near the threshold carry an 'uncertain, review carefully' flag; the override rate is shown on the Audit log page; reviewer guidance in the oversight policy
- **Which controls exist:** Done: mandatory reason (in the form and as a database rule), uncertainty flag, override-rate display, written guidance. Proposed: a review of the override rate each term by the Advising lead once real advisors use the tool
- **Inherent score:** 4 x 3 = 12. People tend to follow a confident-looking score. An advisor who always agrees adds no oversight, so wrong flags and missing context pass straight through.
- **Residual score:** 3 x 3 = 9 (needs owner sign-off and monitoring). Likelihood drops one level: 134 of 726 test students (Model A) and 29 of 726 (Model B) carry the uncertainty flag, and an override without a reason is rejected by the database itself (tested). It does not drop further because no real advisor has used the tool, so the real override rate is unmeasured, and because asking for a reason only when disagreeing makes agreeing the easier path.
- **Evidence:** src/audit.py; src/tiering.py; tests/test_audit.py::test_database_itself_rejects_an_override_without_a_reason; tests/test_app.py::test_override_without_a_reason_is_rejected_then_accepted_with_one; governance/human_oversight_policy.md
- **Scores:** Proposed - awaiting the student's confirmation

## R5. Sensitive student data is exposed

- **Cause:** Scores and socio-economic fields sit in one place
- **Owner role:** Data protection lead
- **Controls:** Public data only in the prototype; generated student IDs and no real identifiers; data minimisation (the audit log stores a hash of the input row, not the row)
- **Which controls exist:** Done for the prototype. Not built, out of scope: real authentication, encryption and access logging, which a real deployment would need
- **Inherent score:** 3 x 5 = 15. A real early-warning system keeps risk scores next to family and socio-economic data. A leak would expose both for every student, and Pakistan has no enacted comprehensive data protection law to fall back on.
- **Residual score:** 1 x 2 = 2 (accepted). The prototype holds only the public CC BY 4.0 dataset with generated IDs, so no real person's data can be exposed. The deployed Model A uses 15 of its 24 allowed columns. This score is valid for the prototype only and must be re-scored before real data is used: the audit log stores each student's top reasons, which would be personal data in a real deployment.
- **Evidence:** src/scoring.py; src/audit.py; tests/test_audit.py::test_demo_cohort_has_generated_ids_and_no_names; tests/test_audit.py::test_input_hash_is_stable_and_sensitive_to_any_change; governance/datasheet.md
- **Scores:** Proposed - awaiting the student's confirmation

## R6. Reported performance is inflated

- **Cause:** Late features leak the outcome
- **Owner role:** Model owner
- **Controls:** Feature sets fixed in config.yaml; leakage tests; Model A trained with and without the two fee columns; alarm on any test ROC-AUC above 0.98
- **Which controls exist:** Done. Open question: when 'Tuition fees up to date' and 'Debtor' are recorded cannot be settled from the public metadata
- **Inherent score:** 4 x 4 = 16. The dataset ships six second-semester columns that nearly reveal the outcome and two fee columns whose recording date is unclear. Used carelessly, they would overstate what an early warning can do.
- **Residual score:** 3 x 3 = 9 (needs owner sign-off and monitoring). Second-semester columns cannot enter either model (tested) and no test ROC-AUC is above the alarm level. Likelihood stays at 3 because the fee-timing check is not clean: removing the two fee columns lowers Model A's test ROC-AUC from 0.856 to 0.792, and the deployed Model A still uses 'Tuition fees up to date'. If that column is recorded after enrolment, Model A's enrolment-time performance is overstated by about that much. Impact is lower because both results are reported side by side.
- **Evidence:** config.yaml; src/features.py; tests/test_features.py; reports/tables/fee_timing_check.md; reports/metrics.json
- **Scores:** Proposed - awaiting the student's confirmation

## R7. Performance decays over time

- **Cause:** Cohorts change
- **Owner role:** Model owner
- **Controls:** Population stability index for every feature on every batch; fairness gaps recomputed on every batch; scheduled re-evaluation; retraining rule
- **Which controls exist:** Done: stability index, alert bands, fairness re-check, shifted-batch demonstration. Proposed: a re-evaluation each term against real outcomes, and the retraining rule in governance/incident_response.md; neither can run without new cohorts
- **Inherent score:** 4 x 3 = 12. The training data covers 2008/2009 to 2018/2019. Student populations, fees and the economy change, and an unmonitored model would decay without anyone noticing.
- **Residual score:** 4 x 2 = 8 (needs owner sign-off and monitoring). Monitoring does not stop cohorts from changing, so likelihood is unchanged. Impact drops because a change in the inputs is now detected and acted on: the unshifted batch raised 0 alert(s) (largest index 0.032) and the deliberately shifted batch raised 3 (Age at enrollment, Unemployment rate, Tuition fees up to date), which starts the incident procedure and the kill switch. The index sees input drift only; a change in outcomes needs the proposed re-evaluation.
- **Evidence:** src/monitor.py; reports/monitoring.md; reports/figures/psi_shifted_batch.png; tests/test_monitor.py; governance/incident_response.md
- **Scores:** Proposed - awaiting the student's confirmation

## R8. Decisions cannot be reconstructed

- **Cause:** Logs are edited or missing
- **Owner role:** System administrator
- **Controls:** Append-only audit log (database triggers block updates and deletes); hash of the input row, model version and reviewer role in every record; every threshold, model or kill-switch change logged
- **Which controls exist:** Done. Proposed: an off-machine backup of the log file and restricted file permissions, which a single-laptop prototype does not have
- **Inherent score:** 3 x 4 = 12. An ordinary table can be edited or tidied up afterwards. Without the record, nobody can show who decided what about a student, or which model version produced the score.
- **Residual score:** 2 x 4 = 8 (needs owner sign-off and monitoring). Likelihood drops one level: updates and deletes are rejected by the database itself, also after the file is reopened (tested), and each record carries the input hash and the model version. It does not drop further because the log is one local SQLite file that anyone with file access can delete or replace. Impact is unchanged.
- **Evidence:** src/audit.py; tests/test_audit.py::test_records_cannot_be_updated; tests/test_audit.py::test_records_cannot_be_deleted; tests/test_audit.py::test_guards_survive_reopening_the_database; tests/test_audit.py::test_threshold_and_model_changes_are_logged
- **Scores:** Proposed - awaiting the student's confirmation
