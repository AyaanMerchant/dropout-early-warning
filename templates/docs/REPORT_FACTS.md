# Report facts

Facts, not prose, for the concept note and the IEEE report. Each line ends
with the file that proves it and a status: **[completed]** is built and
tested, **[proposed]** is described but not built. Numbers come from
`reports/metrics.json` (seed {{ run.seed }}, model version {{ run.model_version }}).

## 1. Problem and users

- Universities usually notice a struggling student too late to help; a risk model can flag earlier, but an ungoverned one can miss whole groups, stigmatise others or be reused punitively. Source: project brief. [completed]
- Users: academic advisors and the student affairs office. Affected: students, who are scored but do not operate the system. Accountable: academic leadership, represented by roles. `governance/human_oversight_policy.md` [completed]
- Intended use: {{ settings.intended_use }} `config.yaml` [completed]
- Prohibited uses: {{ settings.prohibited_uses }}. `config.yaml`; `app/app.py` [completed]
- The prototype is not deployed and uses no real student data. `governance/datasheet.md` [completed]

## 2. Models and data

- Dataset: UCI id 697, CC BY 4.0, {{ data.rows_in_raw_file }} students, {{ data.feature_columns_in_dataset }} feature columns, one Portuguese polytechnic, 2008/2009 to 2018/2019. `governance/datasheet.md` [completed]
- Binary target: dropout = 1, graduate = 0; {{ data.rows_excluded_enrolled }} "enrolled" students excluded; {{ data.rows_used }} used; {{ data.dropout_share | .1% }} dropouts. `src/data.py`; `tests/test_data.py` [completed]
- Split: {{ data.split_sizes.train }} / {{ data.split_sizes.validation }} / {{ data.split_sizes.test }}, stratified, seed {{ run.seed }}. `src/data.py` [completed]
- Model A (at enrolment) may see {{ models.A.features_allowed }} columns; Model B (after semester 1) may see {{ models.B.features_allowed }}. Neither may see the six second-semester columns. `config.yaml`; `tests/test_features.py` [completed]
- Candidates per feature set: majority baseline, logistic regression, random forest; class weights for imbalance. `src/train.py` [completed]
- Chosen algorithm: {{ models.A.algorithm }} (A), {{ models.B.algorithm }} (B), by a written rule on validation ROC-AUC. `reports/tables/model_selection.md` [completed]
- Deployed variants: {{ models.A.deployed_variant }} with {{ models.A.features_used }} columns (A); {{ models.B.deployed_variant }} with {{ models.B.features_used }} columns (B). `governance/model_card.md` [completed]
- Calibrated on the validation split: A {{ models.A.calibration.calibrated }}, B {{ models.B.calibration.calibrated }}. `src/evaluate.py` [completed]
- Explanations: {{ explanations.A.method }}; top columns A: {{ explanations.A.top_five_columns }}; top columns B: {{ explanations.B.top_five_columns }}. `reports/figures/feature_importance.png` [completed]

## 3. Automated against human decisions

- Automated: score, tier, top five reasons, placing High-tier and uncertain students in the review queue. `src/scoring.py`; `src/tiering.py` [completed]
- Human: offer support, take no action, or escalate. `app/app.py` [completed]
- "No action" on a High-tier student is an override and needs a written reason; the database itself rejects one without. `src/audit.py`; `tests/test_audit.py` [completed]
- Thresholds: High {{ models.A.thresholds.high | .4f }} (A) and {{ models.B.thresholds.high | .4f }} (B), set so validation recall is at least {{ settings.high_min_validation_recall | .2f }}; scores within {{ settings.uncertainty_band | .2f }} are "uncertain". `config.yaml`; `src/tiering.py` [completed]
- Review queue on the test split: {{ models.A.test.review_queue_size }} of {{ models.A.test.rows }} students (A), {{ models.B.test.review_queue_size }} of {{ models.B.test.rows }} (B). `reports/metrics.json` [completed]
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
| R1 {{ risk_register.R1.risk_event }} | {{ risk_register.R1.inherent_likelihood }} x {{ risk_register.R1.inherent_impact }} = {{ risk_register.R1.inherent_score }} | {{ risk_register.R1.residual_likelihood }} x {{ risk_register.R1.residual_impact }} = {{ risk_register.R1.residual_score }} | {{ risk_register.R1.residual_status }} | Worst FNR gap {{ models.A.test.worst_fnr_gap }} (A) and {{ models.B.test.worst_fnr_gap }} (B) against a target of {{ settings.fnr_gap_target | .2f }} |
| R2 {{ risk_register.R2.risk_event }} | {{ risk_register.R2.inherent_likelihood }} x {{ risk_register.R2.inherent_impact }} = {{ risk_register.R2.inherent_score }} | {{ risk_register.R2.residual_likelihood }} x {{ risk_register.R2.residual_impact }} = {{ risk_register.R2.residual_score }} | {{ risk_register.R2.residual_status }} | Role-limited views tested; no real authentication |
| R3 {{ risk_register.R3.risk_event }} | {{ risk_register.R3.inherent_likelihood }} x {{ risk_register.R3.inherent_impact }} = {{ risk_register.R3.inherent_score }} | {{ risk_register.R3.residual_likelihood }} x {{ risk_register.R3.residual_impact }} = {{ risk_register.R3.residual_score }} | {{ risk_register.R3.residual_status }} | No measurement on local students exists |

- Acceptance rule: {{ settings.risk_accept_max_score }} or less accepted; up to {{ settings.risk_sign_off_max_score }} owner sign-off and monitoring; above that not acceptable. `config.yaml` [completed]
- Owners: {{ risk_register.R1.owner_role }} (R1), {{ risk_register.R2.owner_role }} (R2), {{ risk_register.R3.owner_role }} (R3). [completed]
- Five more risks (R4 to R8) are in the register. [completed]

## 6. Metrics and test conditions

- Test split: {{ models.A.test.rows }} students, evaluated once after all choices were fixed on validation. `run_all.py` (stage 4) [completed]
- Intervals: {{ settings.confidence_level | .0% }} bootstrap, {{ settings.bootstrap_samples }} resamples. `src/evaluate.py` [completed]

| Metric (test) | Model A | Model B |
| --- | --- | --- |
| ROC-AUC | {{ models.A.test.roc_auc }} ({{ models.A.test.confidence_intervals.roc_auc | range }}) | {{ models.B.test.roc_auc }} ({{ models.B.test.confidence_intervals.roc_auc | range }}) |
| PR-AUC | {{ models.A.test.pr_auc }} ({{ models.A.test.confidence_intervals.pr_auc | range }}) | {{ models.B.test.pr_auc }} ({{ models.B.test.confidence_intervals.pr_auc | range }}) |
| Recall | {{ models.A.test.recall }} ({{ models.A.test.confidence_intervals.recall | range }}) | {{ models.B.test.recall }} ({{ models.B.test.confidence_intervals.recall | range }}) |
| Precision | {{ models.A.test.precision }} ({{ models.A.test.confidence_intervals.precision | range }}) | {{ models.B.test.precision }} ({{ models.B.test.confidence_intervals.precision | range }}) |
| F1 | {{ models.A.test.f1 }} ({{ models.A.test.confidence_intervals.f1 | range }}) | {{ models.B.test.f1 }} ({{ models.B.test.confidence_intervals.f1 | range }}) |
| Accuracy | {{ models.A.test.accuracy }} ({{ models.A.test.confidence_intervals.accuracy | range }}) | {{ models.B.test.accuracy }} ({{ models.B.test.confidence_intervals.accuracy | range }}) |
| Brier score | {{ models.A.test.brier }} ({{ models.A.test.confidence_intervals.brier | range }}) | {{ models.B.test.brier }} ({{ models.B.test.confidence_intervals.brier | range }}) |
| Calibration error | {{ models.A.test.calibration_error }} | {{ models.B.test.calibration_error }} |
| Worst FNR gap | {{ models.A.test.worst_fnr_gap }} ({{ models.A.test.worst_fnr_gap_attribute }}) | {{ models.B.test.worst_fnr_gap }} ({{ models.B.test.worst_fnr_gap_attribute }}) |
| Worst selection rate gap | {{ models.A.test.worst_selection_rate_gap }} ({{ models.A.test.worst_selection_rate_gap_attribute }}) | {{ models.B.test.worst_selection_rate_gap }} ({{ models.B.test.worst_selection_rate_gap_attribute }}) |

- Majority-class accuracy: {{ models.A.test.majority_baseline_accuracy }}. `reports/metrics.json` [completed]
- Fairness target ({{ settings.fnr_gap_target | .2f }}) met on every judged attribute: A {{ fairness.A.deployed_test_target_met }}, B {{ fairness.B.deployed_test_target_met }}. Above target, A: {{ fairness.A.deployed_test_attributes_above_target }}. Above target, B: {{ fairness.B.deployed_test_attributes_above_target }}. `reports/tables/fairness_gaps_A.md`; `reports/tables/fairness_gaps_B.md` [completed]
- Too small to judge: {{ fairness.A.deployed_test_attributes_not_judged }}. [completed]
- Sanity checks: models beat the baseline on validation: {{ sanity_checks.trained_models_beat_majority_baseline_on_validation }}; B above A on validation: {{ sanity_checks.model_b_beats_model_a_on_validation_roc_auc }}; no test ROC-AUC above {{ sanity_checks.leakage_alarm_roc_auc | .2f }}: {{ sanity_checks.no_test_roc_auc_above_leakage_alarm }}. `reports/metrics.json` [completed]
- Reproducibility: two runs with one seed give identical metric values. `tests/test_reproducibility.py` [completed]
- Environment: Python {{ run.python_version }}, scikit-learn {{ run.package_versions.scikit-learn }}, Fairlearn {{ run.package_versions.fairlearn }}, SHAP {{ run.package_versions.shap }}, Streamlit {{ run.package_versions.streamlit }}. `reports/metrics.json`; `requirements.txt` [completed]

## 7. Limits and one design trade-off

- Portuguese data from one institution; not validated for Pakistani students. `governance/model_card.md` [completed as a stated limit]
- Fairness target missed where section 6 says "no"; recorded as residual risk R1. `governance/risk_register.md` [completed]
- "Enrolled" students excluded; random split, not by year; some attributes too small to audit. `governance/datasheet.md` [completed]
- Fee-timing finding (R6): without "Tuition fees up to date" and "Debtor", Model A's test ROC-AUC is {{ fee_timing_check.without_fee_columns.test.roc_auc }} instead of {{ fee_timing_check.with_fee_columns.test.roc_auc }}. `reports/tables/fee_timing_check.md` [completed]
- Sensitive attribute among a student's top five reasons: {{ explanations.A.students_with_sensitive_top_reason }} of {{ explanations.A.cohort_size }} students (A), {{ explanations.B.students_with_sensitive_top_reason }} of {{ explanations.B.cohort_size }} (B). `app/app.py` (Fairness page) [completed]
- **Design trade-off:** the threshold optimizer is compared but not deployed automatically, because it needs the sensitive attribute at prediction time, sets a different threshold per group and can randomise decisions. On the test split it gave Model B a worst FNR gap of {{ fairness.B.test.threshold_optimizer.worst_fnr_gap }} against {{ fairness.B.test.baseline.worst_fnr_gap }}, with precision {{ fairness.B.test.threshold_optimizer.precision }} against {{ fairness.B.test.baseline.precision }}. `governance/model_card.md`; `reports/figures/fairness_tradeoff.png` [completed]
- Second trade-off, earliness against accuracy: Model A warns at enrolment with ROC-AUC {{ models.A.test.roc_auc }}; Model B waits a semester for {{ models.B.test.roc_auc }}. `reports/figures/roc_pr_curves.png` [completed]
- Local validation on Pakistani student data. [proposed]

## 8. Monitoring and incident response

- Stability index per feature against the training data, with bin edges fixed from training; bands {{ settings.psi_warning | .2f }} and {{ settings.psi_alert | .2f }}, a convention that depends on sample size and binning. `src/monitor.py` [completed]
- Unshifted batch: {{ monitoring.held_out_batch.alerts }} alerts, largest index {{ monitoring.held_out_batch.max_psi }}, over {{ monitoring.held_out_batch.columns_monitored }} columns. `reports/monitoring.md` [completed]
- Deliberately shifted batch: {{ monitoring.shifted_batch.alerts }} alerts ({{ monitoring.shifted_batch.alert_columns }}). `reports/figures/psi_shifted_batch.png` [completed]
- Fairness gaps recomputed on each batch. `reports/monitoring.md` [completed]
- Kill-switch procedure, who is told, recovery and review steps. `governance/incident_response.md` [completed as a document; notifications proposed]
- Only {{ settings.may_re_enable_roles }} may switch the model back on. `app/app.py` [completed]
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
