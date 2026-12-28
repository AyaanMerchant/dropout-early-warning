<!-- GENERATED FILE. Edit templates/governance/model_card.md and run `python run_all.py --docs-only`; numbers come from reports/metrics.json. -->
# Model card: dropout early-warning prototype, version 1.0.0

This is a student prototype measured against governance frameworks. It is
aligned with them as a benchmark; it is not audited and makes no claim of
legal conformity. Every number below is filled in from `reports/metrics.json`
by `python run_all.py` (seed 42, code at commit `6d5f16afe285fec1bca2a3f94c414b87783cd478`).

## 1. What the model is for

**Intended use.** Offering voluntary academic or financial support to students who may need it. The model produces a risk score and a suggested tier; every action that touches a student is taken by a human advisor.

**Prohibited uses.** Admission decisions, Scholarship or fee decisions, Disciplinary action, Ranking students, Sharing scores with anyone outside the advising role. The same list is shown on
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
- 4424 students in the file; 794 still-enrolled students are excluded because their outcome is unknown, leaving 3630 (39.1% dropouts).
- Stratified split with one fixed seed: 2178 training, 726 validation, 726 test.
- All students come from one Portuguese polytechnic. **The model is not validated for any other institution or country.**

## 3. The two models

The split by timing is a governance decision: a model may only see what is
known at the moment it is used.

| | Model A, at enrolment | Model B, after semester 1 |
| --- | --- | --- |
| Columns it is allowed to see | 24 | 30 |
| Columns the deployed variant uses | 15 | 30 |
| Deployed variant | no_sensitive_columns | baseline |
| Algorithm | logistic_regression | logistic_regression |
| High-tier threshold | 0.2582 | 0.5374 |
| Medium-tier threshold | 0.1460 | 0.0747 |

Neither model may use the six second-semester columns: by then a warning is
too late, and they risk leaking the outcome. `src/features.py` refuses a
feature set that contains them and `tests/test_features.py` checks it.

**How the algorithm was chosen (validation split only).** A majority-class
baseline, a logistic regression and a random forest were trained for each
feature set, with class weights to handle the imbalance. Written rule: keep
the logistic regression unless the random forest beats its validation
ROC-AUC by more than 0.01, because a simpler
model is easier to explain and defend.

- Model A: Logistic regression kept: the random forest's validation ROC-AUC gain (+0.0062) does not exceed the 0.01 margin, so the simpler model wins.
- Model B: Logistic regression kept: the random forest's validation ROC-AUC gain (-0.0076) does not exceed the 0.01 margin, so the simpler model wins.

| model | feature_set | columns | candidate | validation_roc_auc | validation_pr_auc | chosen |
| --- | --- | --- | --- | --- | --- | --- |
| A | baseline | 24 | majority_baseline | 0.500 | 0.391 | no |
| A | baseline | 24 | logistic_regression | 0.838 | 0.821 | yes |
| A | baseline | 24 | random_forest | 0.841 | 0.813 | no |
| A | no_sensitive_columns | 15 | majority_baseline | 0.500 | 0.391 | no |
| A | no_sensitive_columns | 15 | logistic_regression | 0.821 | 0.805 | yes |
| A | no_sensitive_columns | 15 | random_forest | 0.827 | 0.802 | no |
| B | baseline | 30 | majority_baseline | 0.500 | 0.391 | no |
| B | baseline | 30 | logistic_regression | 0.927 | 0.924 | yes |
| B | baseline | 30 | random_forest | 0.920 | 0.915 | no |
| B | no_sensitive_columns | 21 | majority_baseline | 0.500 | 0.391 | no |
| B | no_sensitive_columns | 21 | logistic_regression | 0.929 | 0.923 | yes |
| B | no_sensitive_columns | 21 | random_forest | 0.914 | 0.901 | no |
| A | without_fee_columns | 22 | majority_baseline | 0.500 | 0.391 | no |
| A | without_fee_columns | 22 | logistic_regression | 0.788 | 0.710 | yes |
| A | without_fee_columns | 22 | random_forest | 0.791 | 0.704 | no |

**Calibration.** Class weighting distorts probabilities. Written rule:
calibrate on the validation split when the validation calibration error is
above 0.05.

- Model A: error 0.074 before, 0.040 after; calibrated: yes. On the test split: 0.040.
- Model B: error 0.061 before, 0.032 after; calibrated: yes. On the test split: 0.032.

The "after" value is measured on the same validation rows the calibrator was
fitted on, so the test value is the honest one. The app still labels the
number a **risk score, not a chance of dropout**.

**Tiers.** The High threshold is the highest one that keeps validation recall
at or above 0.80; the Medium threshold keeps it at or above
0.95. Scores within 0.05 of the High threshold are flagged
"uncertain, review carefully". Resulting validation precision at the High
threshold: 0.564 (Model A) and 0.934 (Model B).

## 4. Performance on the test split

The test split (726 students) is opened once, in stage 4 of
`run_all.py`, after every choice above is fixed. Brackets are
95% bootstrap intervals from 1000 resamples. Threshold metrics use
each model's High-tier threshold.

| metric | model_A | model_B |
| --- | --- | --- |
| accuracy | 0.711 [0.679, 0.742] | 0.894 [0.871, 0.915] |
| precision | 0.593 [0.549, 0.641] | 0.903 [0.867, 0.937] |
| recall | 0.827 [0.784, 0.874] | 0.817 [0.771, 0.860] |
| f1 | 0.691 [0.651, 0.731] | 0.858 [0.827, 0.888] |
| roc_auc | 0.832 [0.802, 0.863] | 0.949 [0.933, 0.965] |
| pr_auc | 0.796 [0.754, 0.836] | 0.939 [0.920, 0.958] |
| brier | 0.158 [0.142, 0.173] | 0.080 [0.067, 0.093] |

- A majority-class guess is 0.609 accurate.
- Confusion matrix, Model A: 235 dropouts flagged, 49 missed, 161 graduates flagged, 281 graduates not flagged.
- Confusion matrix, Model B: 232 dropouts flagged, 52 missed, 25 graduates flagged, 417 graduates not flagged.
- Review queue on the test split: 478 students for Model A, 267 for Model B. A weaker signal at enrolment means a lower threshold is needed to keep the recall floor, and a lower threshold means a longer queue: that workload is the cost of warning early.
- Validation minus test ROC-AUC: -0.011 (A) and -0.022 (B). No test ROC-AUC is above the 0.98 leakage alarm: yes.

Figures: `reports/figures/roc_pr_curves.png`, `reports/figures/calibration_curve.png`,
`reports/figures/confusion_matrices.png`.

## 5. Fairness

**Criteria.** Primary: the false negative rate (FNR) gap between groups,
because a missed at-risk student loses the offer of support. Secondary: the
selection rate gap, because being flagged can stigmatise. Project target: an
FNR gap of at most 0.10 on each attribute. Groups with fewer than
30 students in the split are marked "too small to judge" and left out of the gap.

**Sensitive attributes audited.** Gender, Age at enrollment, Scholarship holder, Debtor, Displaced, International, Educational special needs, Marital Status, Nacionality. Age is audited in bands:
20 or younger, 21 to 25, 26 to 35, 36 or older.

**Three variants compared.** (1) the baseline model; (2) the same model
trained without the sensitive columns; (3) the baseline with Fairlearn's
`ThresholdOptimizer`, constraint `false_negative_rate_parity`, fitted on the
validation split for the attribute with the largest validation gap
(Scholarship holder for Model A, Scholarship holder for Model B) with a fixed random state.

The trade-off table (test split; `validation_worst_fnr_gap` is what the
choice was made on):

| model | variant | deployed | validation_worst_fnr_gap | recall | precision | f1 | roc_auc | worst_fnr_gap | worst_fnr_gap_attribute | worst_selection_rate_gap | worst_selection_rate_gap_attribute |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | baseline | no | 0.400 | 0.806 | 0.634 | 0.710 | 0.856 | 0.441 | Scholarship holder | 0.541 | Scholarship holder |
| A | no_sensitive_columns | yes | 0.256 | 0.827 | 0.593 | 0.691 | 0.832 | 0.130 | Age band | 0.447 | Age band |
| A | threshold_optimizer | no | 0.462 | 0.620 | 0.765 | 0.685 | n/a | 0.456 | Debtor | 0.613 | Debtor |
| B | baseline | yes | 0.306 | 0.817 | 0.903 | 0.858 | 0.949 | 0.248 | Scholarship holder | 0.571 | Debtor |
| B | no_sensitive_columns | no | 0.306 | 0.820 | 0.869 | 0.844 | 0.946 | 0.210 | Age band | 0.475 | Age band |
| B | threshold_optimizer | no | 0.187 | 0.856 | 0.743 | 0.795 | n/a | 0.206 | Age band | 0.491 | Debtor |

### Which variant is deployed, and why

Written rule, applied on the validation split before the test split was
opened: among the variants that use **one threshold for everybody**
(baseline, no sensitive columns), take the first that meets the gap target;
if none does, take the one with the smallest worst gap, and on a tie the
earlier one.

- Model A: No deployable variant meets the 0.1 FNR gap target on validation. 'no_sensitive_columns' has the smallest worst gap (0.256); the missed target is recorded as a residual risk.
- Model B: No deployable variant meets the 0.1 FNR gap target on validation. 'baseline' has the smallest worst gap (0.306); the missed target is recorded as a residual risk.

**Design trade-off: the threshold optimizer is compared but never deployed
automatically.** It has three properties that a person has to accept before
it is used on students:

1. It needs the sensitive attribute at prediction time, so the attribute must be collected and kept for every student scored.
2. It sets a different threshold per group, so two students with the same score can be treated differently because of, for example, scholarship status.
3. It can randomise decisions near a threshold, so the same student could be flagged on one run and not on another unless the random state is fixed.

It also equalises only the one attribute it was fitted on. Measured on the
test split: for Model A it left a worst gap of
0.456 on Debtor with recall
0.620 (the recall floor is 0.80). For Model B it gave a worst gap of
0.206 against 0.248 for the baseline, with recall
0.856 and precision 0.743 (baseline precision
0.903), which means 84 graduates flagged instead of
25. Adopting it for Model B is a decision for the Model owner with
sign-off, recorded in `governance/change_log.md`.

### Result against the target

| | Model A (deployed) | Model B (deployed) |
| --- | --- | --- |
| Target met on every judged attribute | no | no |
| Attributes above the target | Age band, Debtor | Gender, Age band, Scholarship holder, Debtor, Displaced, Marital Status |
| Worst FNR gap (test) | 0.130 on Age band | 0.248 on Scholarship holder |
| Worst selection rate gap (test) | 0.447 on Age band | 0.571 on Debtor |
| Too small to judge | International, Educational special needs, Nacionality | International, Educational special needs, Nacionality |

**Wherever the first row says "no", the target is missed. A missed target is
residual risk R1** in `governance/risk_register.md`; it is not hidden and it
is not explained away.

Three honest caveats:

- On the test split, Model B's no-sensitive-columns variant had a smaller worst gap (0.210) than the deployed baseline (0.248). The choice was **not** changed, because choosing on test results would break the one-look rule.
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

| model_a | split | features | roc_auc | pr_auc | recall | precision |
| --- | --- | --- | --- | --- | --- | --- |
| with_fee_columns | validation | 24 | 0.838 | 0.821 | 0.803 | 0.620 |
| with_fee_columns | test | 24 | 0.856 | 0.818 | 0.806 | 0.634 |
| without_fee_columns | validation | 22 | 0.788 | 0.710 | 0.803 | 0.555 |
| without_fee_columns | test | 22 | 0.792 | 0.684 | 0.820 | 0.564 |

Removing the two columns lowers test ROC-AUC from 0.856 to
0.792. The deployed Model A still uses "Tuition fees up to date" (see
its place in the importance ranking below). If that column is recorded after
enrolment, Model A's performance as an enrolment-time warning is overstated
by about that much. The timing cannot be settled from the public metadata.

## 7. Explanations

- Method: mean absolute SHAP contribution, grouped back to the original columns and shown with plain-language labels (`src/explain.py`).
- Most important columns, Model A: Tuition fees paid up to date, Course, How the student applied, Admission grade (0-200), Mother's occupation.
- Most important columns, Model B: Semester 1: course units passed, Semester 1: course units enrolled in, Tuition fees paid up to date, Course, Semester 1: course units credited.
- Each student's page lists the five columns that moved the score most, with direction.
- Students in the demo cohort with a sensitive attribute among their top five reasons: 0 of 726 for Model A, 520 of 726 for Model B. The app shows these honestly with a notice that they must not be the basis for the advisor's decision.
- The reasons describe what moved the model's score. They are not causes of dropout.

Figure: `reports/figures/feature_importance.png`.

## 8. Limits

1. **Portuguese data.** One institution, 2008/2009 to 2018/2019. Not validated for Pakistani students (risk R3).
2. **Fairness target.** Met on every judged attribute: Model A no, Model B no (risk R1).
3. **"Enrolled" students are excluded**, so the model has never seen a student whose outcome is still open, which is exactly who it would score in real use.
4. **Fee columns** may be recorded after enrolment (risk R6).
5. **Random split, not a split by year.** The dataset has no enrolment-year column, so performance on a later cohort is untested (risk R7).
6. **Model A's review queue is large** relative to the cohort.
7. **Some sensitive attributes cannot be judged** because their groups are too small: International, Educational special needs, Nacionality.
8. **No real users.** No advisor has used the tool, so override behaviour is unmeasured (risk R4).
9. **No real authentication, encryption or access control** (out of scope).

## 9. Proposed work (not done)

- Validation on local student data before any real use.
- A decision, with sign-off, on further mitigation for Model B.
- Confidence intervals for the fairness gaps.
- A re-evaluation each term against real outcomes, and the retraining rule in `governance/incident_response.md`.
