# Model card: dropout early-warning prototype, version {{ run.model_version }}

This is a student prototype measured against governance frameworks. It is
aligned with them as a benchmark; it is not audited and makes no claim of
legal conformity. Every number below is filled in from `reports/metrics.json`
by `python run_all.py` (seed {{ run.seed }}, code at commit `{{ run.git_commit }}`).

## 1. What the model is for

**Intended use.** {{ settings.intended_use }}

**Prohibited uses.** {{ settings.prohibited_uses }}. The same list is shown on
the app's Overview page.

**Who decides.** The model produces a risk score and a suggested tier. Every
action that touches a student is taken by a person: see
`governance/human_oversight_policy.md`.

| Step | Who decides |
| --- | --- |
| Compute risk score and tier | Automated, logged with the model version |
| List top reasons for the score | Automated; an explanation, not a decision |
| Place a student in the review queue | Automated; High tier and uncertain cases only |
| Offer support, take no action, or escalate | Advisor; a written reason is mandatory to override |
| Change thresholds or retrain | Model owner with sign-off, recorded in the change log |
| Switch the model off | Any accountable role (kill switch) |

## 2. Data

- UCI dataset 697, *Predict Students' Dropout and Academic Success*, licence CC BY 4.0. Details in `governance/datasheet.md`.
- {{ data.rows_in_raw_file }} students in the file; {{ data.rows_excluded_enrolled }} still-enrolled students are excluded because their outcome is unknown, leaving {{ data.rows_used }} ({{ data.dropout_share | .1% }} dropouts).
- Stratified split with one fixed seed: {{ data.split_sizes.train }} training, {{ data.split_sizes.validation }} validation, {{ data.split_sizes.test }} test.
- All students come from one Portuguese polytechnic. **The model is not validated for any other institution or country.**

## 3. The two models

The split by timing is a governance decision: a model may only see what is
known at the moment it is used.

| | Model A, at enrolment | Model B, after semester 1 |
| --- | --- | --- |
| Columns it is allowed to see | {{ models.A.features_allowed }} | {{ models.B.features_allowed }} |
| Columns the deployed variant uses | {{ models.A.features_used }} | {{ models.B.features_used }} |
| Deployed variant | {{ models.A.deployed_variant }} | {{ models.B.deployed_variant }} |
| Algorithm | {{ models.A.algorithm }} | {{ models.B.algorithm }} |
| High-tier threshold | {{ models.A.thresholds.high | .4f }} | {{ models.B.thresholds.high | .4f }} |
| Medium-tier threshold | {{ models.A.thresholds.medium | .4f }} | {{ models.B.thresholds.medium | .4f }} |

Neither model may use the six second-semester columns: by then a warning is
too late, and they risk leaking the outcome. `src/features.py` refuses a
feature set that contains them and `tests/test_features.py` checks it.

**How the algorithm was chosen (validation split only).** A majority-class
baseline, a logistic regression and a random forest were trained for each
feature set, with class weights to handle the imbalance. Written rule: keep
the logistic regression unless the random forest beats its validation
ROC-AUC by more than {{ settings.min_auc_gain_for_tree_ensemble | .2f }}, because a simpler
model is easier to explain and defend.

- Model A: {{ models.A.algorithm_selection_reason }}
- Model B: {{ models.B.algorithm_selection_reason }}

{{ include reports/tables/model_selection.md }}

**Calibration.** Class weighting distorts probabilities. Written rule:
calibrate on the validation split when the validation calibration error is
above {{ settings.max_calibration_error | .2f }}.

- Model A: error {{ models.A.calibration.validation_calibration_error_before }} before, {{ models.A.calibration.validation_calibration_error_after }} after; calibrated: {{ models.A.calibration.calibrated }}. On the test split: {{ models.A.test.calibration_error }}.
- Model B: error {{ models.B.calibration.validation_calibration_error_before }} before, {{ models.B.calibration.validation_calibration_error_after }} after; calibrated: {{ models.B.calibration.calibrated }}. On the test split: {{ models.B.test.calibration_error }}.

The "after" value is measured on the same validation rows the calibrator was
fitted on, so the test value is the honest one. The app still labels the
number a **risk score, not a chance of dropout**.

**Tiers.** The High threshold is the highest one that keeps validation recall
at or above {{ settings.high_min_validation_recall | .2f }}; the Medium threshold keeps it at or above
{{ settings.medium_min_validation_recall | .2f }}. Scores within {{ settings.uncertainty_band | .2f }} of the High threshold are flagged
"uncertain, review carefully". Resulting validation precision at the High
threshold: {{ models.A.validation.precision }} (Model A) and {{ models.B.validation.precision }} (Model B).

## 4. Performance on the test split

The test split ({{ models.A.test.rows }} students) is opened once, in stage 4 of
`run_all.py`, after every choice above is fixed. Brackets are
{{ settings.confidence_level | .0% }} bootstrap intervals from {{ settings.bootstrap_samples }} resamples. Threshold metrics use
each model's High-tier threshold.

{{ include reports/tables/performance_test.md }}

- A majority-class guess is {{ models.A.test.majority_baseline_accuracy }} accurate.
- Confusion matrix, Model A: {{ models.A.test.confusion_matrix.true_positive }} dropouts flagged, {{ models.A.test.confusion_matrix.false_negative }} missed, {{ models.A.test.confusion_matrix.false_positive }} graduates flagged, {{ models.A.test.confusion_matrix.true_negative }} graduates not flagged.
- Confusion matrix, Model B: {{ models.B.test.confusion_matrix.true_positive }} dropouts flagged, {{ models.B.test.confusion_matrix.false_negative }} missed, {{ models.B.test.confusion_matrix.false_positive }} graduates flagged, {{ models.B.test.confusion_matrix.true_negative }} graduates not flagged.
- Review queue on the test split: {{ models.A.test.review_queue_size }} students for Model A, {{ models.B.test.review_queue_size }} for Model B. A weaker signal at enrolment means a lower threshold is needed to keep the recall floor, and a lower threshold means a longer queue: that workload is the cost of warning early.
- Validation minus test ROC-AUC: {{ sanity_checks.validation_minus_test_roc_auc.A }} (A) and {{ sanity_checks.validation_minus_test_roc_auc.B }} (B). No test ROC-AUC is above the {{ sanity_checks.leakage_alarm_roc_auc | .2f }} leakage alarm: {{ sanity_checks.no_test_roc_auc_above_leakage_alarm }}.

Figures: `reports/figures/roc_pr_curves.png`, `reports/figures/calibration_curve.png`,
`reports/figures/confusion_matrices.png`.

## 5. Fairness

**Criteria.** Primary: the false negative rate (FNR) gap between groups,
because a missed at-risk student loses the offer of support. Secondary: the
selection rate gap, because being flagged can stigmatise. Project target: an
FNR gap of at most {{ settings.fnr_gap_target | .2f }} on each attribute. Groups with fewer than
{{ settings.min_group_size }} students in the split are marked "too small to judge" and left out of the gap.

**Sensitive attributes audited.** {{ settings.sensitive_columns }}. Age is audited in bands:
{{ settings.age_bin_labels }}.

**Three variants compared.** (1) the baseline model; (2) the same model
trained without the sensitive columns; (3) the baseline with Fairlearn's
`ThresholdOptimizer`, constraint `false_negative_rate_parity`, fitted on the
validation split for the attribute with the largest validation gap
({{ fairness.A.optimizer_attribute }} for Model A, {{ fairness.B.optimizer_attribute }} for Model B) with a fixed random state.

The trade-off table (test split; `validation_worst_fnr_gap` is what the
choice was made on):

{{ include reports/tables/fairness_tradeoff.md }}

### Which variant is deployed, and why

Written rule, applied on the validation split before the test split was
opened: among the variants that use **one threshold for everybody**
(baseline, no sensitive columns), take the first that meets the gap target;
if none does, take the one with the smallest worst gap, and on a tie the
earlier one.

- Model A: {{ fairness.A.choice_reason }}
- Model B: {{ fairness.B.choice_reason }}

**Design trade-off: the threshold optimizer is compared but never deployed
automatically.** It has three properties that a person has to accept before
it is used on students:

1. It needs the sensitive attribute at prediction time, so the attribute must be collected and kept for every student scored.
2. It sets a different threshold per group, so two students with the same score can be treated differently because of, for example, scholarship status.
3. It can randomise decisions near a threshold, so the same student could be flagged on one run and not on another unless the random state is fixed.

It also equalises only the one attribute it was fitted on. Measured on the
test split: for Model A it left a worst gap of
{{ fairness.A.test.threshold_optimizer.worst_fnr_gap }} on {{ fairness.A.test.threshold_optimizer.worst_fnr_gap_attribute }} with recall
{{ fairness.A.test.threshold_optimizer.recall }} (the recall floor is {{ settings.high_min_validation_recall | .2f }}). For Model B it gave a worst gap of
{{ fairness.B.test.threshold_optimizer.worst_fnr_gap }} against {{ fairness.B.test.baseline.worst_fnr_gap }} for the baseline, with recall
{{ fairness.B.test.threshold_optimizer.recall }} and precision {{ fairness.B.test.threshold_optimizer.precision }} (baseline precision
{{ fairness.B.test.baseline.precision }}), which means {{ fairness.B.test.threshold_optimizer.confusion_matrix.false_positive }} graduates flagged instead of
{{ fairness.B.test.baseline.confusion_matrix.false_positive }}. Adopting it for Model B is a decision for the Model owner with
sign-off, recorded in `governance/change_log.md`.

### Result against the target

| | Model A (deployed) | Model B (deployed) |
| --- | --- | --- |
| Target met on every judged attribute | {{ fairness.A.deployed_test_target_met }} | {{ fairness.B.deployed_test_target_met }} |
| Attributes above the target | {{ fairness.A.deployed_test_attributes_above_target }} | {{ fairness.B.deployed_test_attributes_above_target }} |
| Worst FNR gap (test) | {{ models.A.test.worst_fnr_gap }} on {{ models.A.test.worst_fnr_gap_attribute }} | {{ models.B.test.worst_fnr_gap }} on {{ models.B.test.worst_fnr_gap_attribute }} |
| Worst selection rate gap (test) | {{ models.A.test.worst_selection_rate_gap }} on {{ models.A.test.worst_selection_rate_gap_attribute }} | {{ models.B.test.worst_selection_rate_gap }} on {{ models.B.test.worst_selection_rate_gap_attribute }} |
| Too small to judge | {{ fairness.A.deployed_test_attributes_not_judged }} | {{ fairness.B.deployed_test_attributes_not_judged }} |

**Wherever the first row says "no", the target is missed. A missed target is
residual risk R1** in `governance/risk_register.md`; it is not hidden and it
is not explained away.

Three honest caveats:

- On the test split, Model B's no-sensitive-columns variant had a smaller worst gap ({{ fairness.B.test.no_sensitive_columns.worst_fnr_gap }}) than the deployed baseline ({{ fairness.B.test.baseline.worst_fnr_gap }}). The choice was **not** changed, because choosing on test results would break the one-look rule.
- Part of a selection rate gap reflects real differences in dropout rates between groups in this dataset, so that gap alone does not prove unfair treatment; it does mean some groups are flagged more often, which is the stigma risk.
- The small-group rule counts students, not dropouts. A group can pass the rule and still have few dropouts, so its FNR is imprecise (see `dropouts_in_group` in `reports/tables/fairness_groups_A.md`). No confidence intervals are computed for the gaps.

Per-group numbers: `reports/tables/fairness_groups_A.md`, `reports/tables/fairness_groups_B.md`.
Per-attribute gaps for all variants: `reports/tables/fairness_gaps_A.md`, `reports/tables/fairness_gaps_B.md`.
Figures: `reports/figures/fairness_fnr_by_group_A.png`, `reports/figures/fairness_fnr_by_group_B.png`,
`reports/figures/fairness_tradeoff.png`.

## 6. The fee-timing check (risk R6)

"Tuition fees up to date" and "Debtor" are grouped with enrolment-time data
in the source paper, but they may record payment status later. Model A was
therefore trained with and without them:

{{ include reports/tables/fee_timing_check.md }}

Removing the two columns lowers test ROC-AUC from {{ fee_timing_check.with_fee_columns.test.roc_auc }} to
{{ fee_timing_check.without_fee_columns.test.roc_auc }}. The deployed Model A still uses "Tuition fees up to date" (see
its place in the importance ranking below). If that column is recorded after
enrolment, Model A's performance as an enrolment-time warning is overstated
by about that much. The timing cannot be settled from the public metadata.

## 7. Explanations

- Method: {{ explanations.A.method }}, grouped back to the original columns and shown with plain-language labels (`src/explain.py`).
- Most important columns, Model A: {{ explanations.A.top_five_columns }}.
- Most important columns, Model B: {{ explanations.B.top_five_columns }}.
- Each student's page lists the five columns that moved the score most, with direction.
- Students in the demo cohort with a sensitive attribute among their top five reasons: {{ explanations.A.students_with_sensitive_top_reason }} of {{ explanations.A.cohort_size }} for Model A, {{ explanations.B.students_with_sensitive_top_reason }} of {{ explanations.B.cohort_size }} for Model B. The app shows these honestly with a notice that they must not be the basis for the advisor's decision.
- The reasons describe what moved the model's score. They are not causes of dropout.

Figure: `reports/figures/feature_importance.png`.

## 8. Limits

1. **Portuguese data.** One institution, 2008/2009 to 2018/2019. Not validated for Pakistani students (risk R3).
2. **Fairness target.** Met on every judged attribute: Model A {{ fairness.A.deployed_test_target_met }}, Model B {{ fairness.B.deployed_test_target_met }} (risk R1).
3. **"Enrolled" students are excluded**, so the model has never seen a student whose outcome is still open, which is exactly who it would score in real use.
4. **Fee columns** may be recorded after enrolment (risk R6).
5. **Random split, not a split by year.** The dataset has no enrolment-year column, so performance on a later cohort is untested (risk R7).
6. **Model A's review queue is large** relative to the cohort.
7. **Some sensitive attributes cannot be judged** because their groups are too small: {{ fairness.A.deployed_test_attributes_not_judged }}.
8. **No real users.** No advisor has used the tool, so override behaviour is unmeasured (risk R4).
9. **No real authentication, encryption or access control** (out of scope).

## 9. Proposed work (not done)

- Validation on local student data before any real use.
- A decision, with sign-off, on further mitigation for Model B.
- Confidence intervals for the fairness gaps.
- A re-evaluation each term against real outcomes, and the retraining rule in `governance/incident_response.md`.
