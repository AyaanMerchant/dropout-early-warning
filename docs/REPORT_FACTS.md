<!-- GENERATED FILE. Edit templates/docs/REPORT_FACTS.md and run `python run_all.py --docs-only`; numbers come from reports/metrics.json. -->
# Report facts

Facts, not prose, for the concept note and the IEEE report. Each line ends
with the file that proves it and a status: **[completed]** is built and
tested, **[proposed]** is described but not built. Numbers come from
`reports/metrics.json` (seed 42, model version 1.0.0).

## 1. Problem and users

- Universities usually notice a struggling student too late to help; a risk model can flag earlier, but an ungoverned one can miss whole groups, stigmatise others or be reused punitively. Source: project brief. [completed]
- Users: academic advisors and the student affairs office. Affected: students, who are scored but do not operate the system. Accountable: academic leadership, represented by roles. `governance/human_oversight_policy.md` [completed]
- Intended use: Offering voluntary academic or financial support to students who may need it. The model produces a risk score and a suggested tier; every action that touches a student is taken by a human advisor. `config.yaml` [completed]
- Prohibited uses: Admission decisions, Scholarship or fee decisions, Disciplinary action, Ranking students, Sharing scores with anyone outside the advising role. `config.yaml`; `app/app.py` [completed]
- The prototype is not deployed and uses no real student data. `governance/datasheet.md` [completed]

## 2. Models and data

- Dataset: UCI id 697, CC BY 4.0, 4424 students, 36 feature columns, one Portuguese polytechnic, 2008/2009 to 2018/2019. `governance/datasheet.md` [completed]
- Binary target: dropout = 1, graduate = 0; 794 "enrolled" students excluded; 3630 used; 39.1% dropouts. `src/data.py`; `tests/test_data.py` [completed]
- Split: 2178 / 726 / 726, stratified, seed 42. `src/data.py` [completed]
- Model A (at enrolment) may see 24 columns; Model B (after semester 1) may see 30. Neither may see the six second-semester columns. `config.yaml`; `tests/test_features.py` [completed]
- Candidates per feature set: majority baseline, logistic regression, random forest; class weights for imbalance. `src/train.py` [completed]
- Chosen algorithm: logistic_regression (A), logistic_regression (B), by a written rule on validation ROC-AUC. `reports/tables/model_selection.md` [completed]
- Deployed variants: no_sensitive_columns with 15 columns (A); baseline with 30 columns (B). `governance/model_card.md` [completed]
- Calibrated on the validation split: A yes, B yes. `src/evaluate.py` [completed]
- Explanations: mean absolute SHAP contribution; top columns A: Tuition fees paid up to date, Course, How the student applied, Admission grade (0-200), Mother's occupation; top columns B: Semester 1: course units passed, Semester 1: course units enrolled in, Tuition fees paid up to date, Course, Semester 1: course units credited. `reports/figures/feature_importance.png` [completed]

## 3. Automated against human decisions

- Automated: score, tier, top five reasons, placing High-tier and uncertain students in the review queue. `src/scoring.py`; `src/tiering.py` [completed]
- Human: offer support, take no action, or escalate. `app/app.py` [completed]
- "No action" on a High-tier student is an override and needs a written reason; the database itself rejects one without. `src/audit.py`; `tests/test_audit.py` [completed]
- Thresholds: High 0.2582 (A) and 0.5374 (B), set so validation recall is at least 0.80; scores within 0.05 are "uncertain". `config.yaml`; `src/tiering.py` [completed]
- Review queue on the test split: 478 of 726 students (A), 267 of 726 (B). `reports/metrics.json` [completed]
- Kill switch: any accountable role can switch the model off; no score is then computed or shown. `src/scoring.py`; `tests/test_app.py` [completed]
- Roles outside advising see no student score. No real authentication. `app/app.py`; `tests/test_app.py` [completed]
- Named approvers, advisor training, notifications on escalation. `governance/human_oversight_policy.md` [proposed]

## 4. Frameworks and controls

- NIST AI RMF 1.0 (NIST AI 100-1): controls mapped to Govern, Map, Measure, Manage. `governance/framework_mapping.md` [completed]
- EU AI Act: controls mapped to Articles 9 to 15, applied voluntarily as a benchmark; a support-only dropout warning does not clearly match any of the four education uses in Annex III, point 3. `governance/framework_mapping.md` [completed]
- Annex III obligations apply from 2 December 2027 after the Digital Omnibus on AI. `governance/framework_mapping.md` (sources checked) [completed]
- ISO/IEC 42001:2023: mapped at theme level to clauses 5.2, 6.1.2, 6.1.3, 6.1.4, 8, 9 and 10. `governance/framework_mapping.md` [completed]
- Pakistan: National AI Policy 2025 referenced; no enacted comprehensive data protection law found, stated as a governance gap. `governance/framework_mapping.md` [completed]
- Wording: "aligned with", never a claim of conformity. `tests/test_docs.py` [completed]
- Cybersecurity controls, a separate impact assessment document, an organisation-wide AI policy. `governance/framework_mapping.md` [proposed]

## 5. The three top risks, with scores

Scores are likelihood x impact. They are proposed and wait for the
student's confirmation. `governance/risk_register.md`; `src/risk.py`

| Risk | Inherent | Residual | Residual status | Key evidence |
| --- | --- | --- | --- | --- |
| R1 At-risk students in one group are missed more often | 5 x 4 = 20 | 4 x 3 = 12 | needs owner sign-off and monitoring | Worst FNR gap 0.130 (A) and 0.248 (B) against a target of 0.10 |
| R2 Scores are reused for punitive or admission decisions | 3 x 5 = 15 | 2 x 5 = 10 | needs owner sign-off and monitoring | Role-limited views tested; no real authentication |
| R3 Predictions are wrong for local students | 5 x 4 = 20 | 3 x 4 = 12 | needs owner sign-off and monitoring | No measurement on local students exists |

- Acceptance rule: 6 or less accepted; up to 12 owner sign-off and monitoring; above that not acceptable. `config.yaml` [completed]
- Owners: Model owner (R1), Head of student affairs (R2), Academic leadership (R3). [completed]
- Five more risks (R4 to R8) are in the register. [completed]

## 6. Metrics and test conditions

- Test split: 726 students, evaluated once after all choices were fixed on validation. `run_all.py` (stage 4) [completed]
- Intervals: 95% bootstrap, 1000 resamples. `src/evaluate.py` [completed]

| Metric (test) | Model A | Model B |
| --- | --- | --- |
| ROC-AUC | 0.832 (0.802 to 0.863) | 0.949 (0.933 to 0.965) |
| PR-AUC | 0.796 (0.754 to 0.836) | 0.939 (0.920 to 0.958) |
| Recall | 0.827 (0.784 to 0.874) | 0.817 (0.771 to 0.860) |
| Precision | 0.593 (0.549 to 0.641) | 0.903 (0.867 to 0.937) |
| F1 | 0.691 (0.651 to 0.731) | 0.858 (0.827 to 0.888) |
| Accuracy | 0.711 (0.679 to 0.742) | 0.894 (0.871 to 0.915) |
| Brier score | 0.158 (0.142 to 0.173) | 0.080 (0.067 to 0.093) |
| Calibration error | 0.040 | 0.032 |
| Worst FNR gap | 0.130 (Age band) | 0.248 (Scholarship holder) |
| Worst selection rate gap | 0.447 (Age band) | 0.571 (Debtor) |

- Majority-class accuracy: 0.609. `reports/metrics.json` [completed]
- Fairness target (0.10) met on every judged attribute: A no, B no. Above target, A: Age band, Debtor. Above target, B: Gender, Age band, Scholarship holder, Debtor, Displaced, Marital Status. `reports/tables/fairness_gaps_A.md`; `reports/tables/fairness_gaps_B.md` [completed]
- Too small to judge: International, Educational special needs, Nacionality. [completed]
- Sanity checks: models beat the baseline on validation: yes; B above A on validation: yes; no test ROC-AUC above 0.98: yes. `reports/metrics.json` [completed]
- Reproducibility: two runs with one seed give identical metric values. `tests/test_reproducibility.py` [completed]
- Environment: Python 3.12.8, scikit-learn 1.10.0, Fairlearn 0.16.0, SHAP 0.54.1, Streamlit 1.69.0. `reports/metrics.json`; `requirements.txt` [completed]

## 7. Limits and one design trade-off

- Portuguese data from one institution; not validated for Pakistani students. `governance/model_card.md` [completed as a stated limit]
- Fairness target missed where section 6 says "no"; recorded as residual risk R1. `governance/risk_register.md` [completed]
- "Enrolled" students excluded; random split, not by year; some attributes too small to audit. `governance/datasheet.md` [completed]
- Fee-timing finding (R6): without "Tuition fees up to date" and "Debtor", Model A's test ROC-AUC is 0.792 instead of 0.856. `reports/tables/fee_timing_check.md` [completed]
- Sensitive attribute among a student's top five reasons: 0 of 726 students (A), 520 of 726 (B). `app/app.py` (Fairness page) [completed]
- **Design trade-off:** the threshold optimizer is compared but not deployed automatically, because it needs the sensitive attribute at prediction time, sets a different threshold per group and can randomise decisions. On the test split it gave Model B a worst FNR gap of 0.206 against 0.248, with precision 0.743 against 0.903. `governance/model_card.md`; `reports/figures/fairness_tradeoff.png` [completed]
- Second trade-off, earliness against accuracy: Model A warns at enrolment with ROC-AUC 0.832; Model B waits a semester for 0.949. `reports/figures/roc_pr_curves.png` [completed]
- Local validation on Pakistani student data. [proposed]

## 8. Monitoring and incident response

- Stability index per feature against the training data, with bin edges fixed from training; bands 0.10 and 0.25, a convention that depends on sample size and binning. `src/monitor.py` [completed]
- Unshifted batch: 0 alerts, largest index 0.032, over 30 columns. `reports/monitoring.md` [completed]
- Deliberately shifted batch: 3 alerts (Age at enrollment, Unemployment rate, Tuition fees up to date). `reports/figures/psi_shifted_batch.png` [completed]
- Fairness gaps recomputed on each batch. `reports/monitoring.md` [completed]
- Kill-switch procedure, who is told, recovery and review steps. `governance/incident_response.md` [completed as a document; notifications proposed]
- Only Model owner, Academic leadership may switch the model back on. `app/app.py` [completed]
- Re-evaluation each term against real outcomes; retraining rule. `governance/incident_response.md` [proposed]

## 9. Evidence links

| Evidence | File |
| --- | --- |
| All numbers | `reports/metrics.json` |
| Architecture diagram | `reports/figures/system_architecture.png` |
| ROC and precision-recall curves | `reports/figures/roc_pr_curves.png` |
| Calibration curve | `reports/figures/calibration_curve.png` |
| Confusion matrices | `reports/figures/confusion_matrices.png` |
| False negative rate by group, all variants | `reports/figures/fairness_fnr_by_group_A.png`, `reports/figures/fairness_fnr_by_group_B.png` |
| Performance against fairness | `reports/figures/fairness_tradeoff.png` |
| Feature importance | `reports/figures/feature_importance.png` |
| Stability index, shifted batch | `reports/figures/psi_shifted_batch.png` |
| Result tables | `reports/tables/performance_test.md`, `reports/tables/fairness_tradeoff.md`, `reports/tables/model_selection.md`, `reports/tables/fee_timing_check.md` |
| Risk register | `governance/risk_register.md`, `governance/risk_register.csv` |
| Framework mapping | `governance/framework_mapping.md` |
| Model card and datasheet | `governance/model_card.md`, `governance/datasheet.md` |
| Policies | `governance/human_oversight_policy.md`, `governance/incident_response.md`, `governance/change_log.md` |
| Demo results | `docs/DEMO_CHECKLIST.md` |

## Open items the student must supply

- [TO BE SUPPLIED BY THE STUDENT] Group member names, roll numbers and each person's contribution.
- [TO BE SUPPLIED BY THE STUDENT] University and department name, if it should appear anywhere.
- [TO BE SUPPLIED BY THE STUDENT] GitHub account and repository name for the final push.
- [TO BE SUPPLIED BY THE STUDENT] Whether the app is also hosted online or shown only on a laptop.
- [TO BE CONFIRMED BY THE STUDENT] The proposed risk scores and acceptance thresholds.
- [TO BE SUPPLIED BY THE STUDENT] Viva date.
