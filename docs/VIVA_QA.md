<!-- GENERATED FILE. Edit templates/docs/VIVA_QA.md and run `python run_all.py --docs-only`; numbers come from reports/metrics.json. -->
# Likely viva questions

Short answers with a pointer to the code or evidence. Numbers are filled in
from `reports/metrics.json`. Read the pointed-to file before the viva: an
examiner may ask you to open it.

## The project

**1. What does your system do, in one sentence?**
It estimates each student's dropout risk, puts High-tier and uncertain cases
in front of a human advisor with reasons, and records the advisor's decision;
it never acts on a student by itself. *See* `reports/figures/system_architecture.png`.

**2. Where is the novelty, if the model is a logistic regression?**
In the governance layer: a timing rule for what each model may see, a
fairness audit with a written selection rule, an override rule enforced by
the database, an append-only log, a kill switch, drift monitoring, and a
risk register whose evidence is filled in from measured results. *See*
`governance/framework_mapping.md`.

**3. Why two models?**
Timing. Model A warns at enrolment with weaker signal (test ROC-AUC
0.832); Model B waits one semester for a stronger one
(0.949). A model may only use what is known when it is used. *See*
`config.yaml` (feature_sets).

**4. Why not use the second-semester columns? They would raise accuracy.**
By then the warning is too late to help, and those columns nearly reveal the
outcome. `src/features.py` raises an error if one enters a feature set. *See*
`tests/test_features.py::test_adding_semester_two_to_a_feature_set_is_refused`.

## Data

**5. Your data is Portuguese. Why should anyone trust this in Pakistan?**
They should not, yet. It is the main limit, stated on the app's first page,
in the model card and as risk R3. The project shows a governance method, not
a model ready for a Pakistani university. Local validation is proposed work.
*See* `governance/model_card.md` (limits), `governance/risk_register.md` (R3).

**6. Why did you drop the "enrolled" students?**
Their final outcome is unknown, so they cannot be labelled. 794 of
4424 were excluded. It is a limitation: those are the students a real
system would score. *See* `src/data.py` (`build_binary_target`).

**7. How do you know the data is what you think it is?**
A schema check runs on every load and fails loudly on a missing or renamed
column, a missing value or changed class counts. *See* `src/data.py`
(`check_schema`), `tests/test_data.py`.

**8. What is the fee-timing problem?**
"Tuition fees up to date" and "Debtor" may be recorded after enrolment.
Model A was trained with and without them: test ROC-AUC 0.856 with,
0.792 without. If they are late data, Model A's enrolment-time
performance is overstated by about that difference. Recorded under R6. *See*
`reports/tables/fee_timing_check.md`.

## Modelling

**9. Why logistic regression and not the random forest?**
A written rule, fixed before the comparison: keep the simpler model unless
the forest beats its validation ROC-AUC by more than 0.01.
Logistic regression kept: the random forest's validation ROC-AUC gain (+0.0062) does not exceed the 0.01 margin, so the simpler model wins. *See* `reports/tables/model_selection.md`.

**10. How did you handle class imbalance?**
Class weights during training, and the threshold. Nothing was resampled.
*See* `src/train.py` (`make_estimators`).

**11. Why do you call it a "risk score" and not a probability?**
Class weights distort probabilities. Calibrated on the validation split:
A yes, B yes (test calibration error 0.040 for A and
0.032 for B), but calibration on Portuguese students says nothing
about local ones, so the app does not promise a chance of dropout. *See*
`reports/figures/calibration_curve.png`.

**12. How was the High threshold chosen?**
The highest threshold that keeps validation recall at or above 0.80:
0.2582 for A and 0.5374 for B. The resulting validation precision
is 0.564 (A) and 0.934 (B). *See* `src/tiering.py`.

**13. Did you tune on the test set?**
No. Every choice is made on validation in stages 2 and 3 of `run_all.py`;
the test split is evaluated in stage 4. Git history shows the fairness rule
was committed before the script that evaluates the test split existed. On the
test split the variant of Model B that was not deployed has a worst gap of
0.210 against 0.248 for the deployed one; whatever the test split
shows, the choice is not revisited. *See*
`governance/change_log.md` (the one-look rule).

**14. What do the confidence intervals mean?**
The test split was resampled 1000 times with replacement. Recall for
Model B is 0.817, with a 95% interval of
0.771 to 0.860. They show sampling uncertainty on this dataset only.
*See* `src/evaluate.py` (`bootstrap_intervals`).

## Fairness

**15. Why is the false negative rate gap your main fairness measure?**
The tool offers support. A false negative is an at-risk student who is not
offered it, so unequal false negative rates mean one group loses help more
often. The selection rate gap is second, because being flagged can
stigmatise. *See* `governance/model_card.md` (section 5).

**16. Did you meet your fairness target?**
Target: a gap of at most 0.10 per attribute. Met on every judged
attribute: Model A no, Model B no. Worst gap:
0.130 on Age band (A) and 0.248 on
Scholarship holder (B). A missed target is reported as residual risk R1,
not hidden. *See* `reports/tables/fairness_gaps_A.md`, `reports/tables/fairness_gaps_B.md`.

**17. Removing the sensitive columns should fix bias. Did it?**
Not by itself, because other columns carry related information. Worst test
gap for Model A: 0.441 with the sensitive columns, 0.130 without.
For Model B: 0.248 with, 0.210 without (on validation, where the
choice was made: 0.306 and 0.306). *See*
`reports/tables/fairness_tradeoff.md`.

**18. Why not deploy the threshold optimizer?**
It needs the sensitive attribute at prediction time, sets a different
threshold per group, and can randomise decisions. It also equalises only the
attribute it was fitted on. Those are choices a person must sign off, so the
pipeline compares it but never picks it automatically. *See*
`src/fairness.py` (`choose_variant`),
`tests/test_fairness.py::test_threshold_optimizer_is_never_chosen_automatically`.

**19. Which groups could you not assess?**
International, Educational special needs, Nacionality: fewer than 30 students per group in the
test split. Saying "too small to judge" is more honest than reporting a gap
from a handful of students.

**20. A sensitive attribute appears among a student's reasons. Is that a problem?**
It happens for 520 of 726 students with Model B and
0 with Model A. The app shows it with a notice that it must not be
the basis for the decision, and counts it on the Fairness page. Hiding it
would make the explanation dishonest.

## Human oversight

**21. What stops an advisor from just clicking through?**
An uncertainty flag near the threshold, a mandatory written reason to
override a High flag, guidance in the oversight policy, and the override
rate on the Audit log page. Known weakness: a reason is needed only to
disagree, which makes agreeing easier. *See*
`governance/human_oversight_policy.md` (section 5).

**22. What exactly is an override, and how is the reason enforced?**
"No action" on a High-tier student. The form rejects it without a reason,
and so does a `CHECK` rule inside the database, so no other code path can
store one. *See* `src/audit.py` (`SCHEMA`),
`tests/test_audit.py::test_database_itself_rejects_an_override_without_a_reason`.

**23. How is the audit log "append-only"?**
Two SQLite triggers raise an error on any `UPDATE` or `DELETE`. Each record
has the time, model version, a hash of the input row, score, tier, reasons,
reviewer role, decision and reason. Limit: it is one local file that someone
with file access could delete. *See* `tests/test_audit.py`.

**24. What does the kill switch do?**
`model_enabled: false` in `config.yaml`, or the button in the sidebar. No
score is computed or shown; advisors review manually. Any accountable role
can switch it off; only Model owner, Academic leadership can switch it back on.
*See* `src/scoring.py` (`score_cohort`), `governance/incident_response.md`.

**25. Is there real access control?**
No. A reviewer picks a role from a dropdown and the Overview page says so.
The role limit shows the intended control. Real authentication is out of
scope and listed as proposed.

## Monitoring and risk

**26. How would you notice the model going stale?**
The population stability index compares each feature of a new batch with the
training data. The unshifted batch gave 0 alerts; the deliberately
shifted one gave 3 (Age at enrollment, Unemployment rate, Tuition fees up to date). The bands are a
convention, not a statistical test, and the index sees input drift only.
*See* `reports/monitoring.md`.

**27. How did you score the risks?**
Likelihood times impact, each 1 to 5. A residual score of 6 or less is
accepted, up to 12 needs owner sign-off and monitoring, above that is not
acceptable. The scores are proposed judgments; the arithmetic and the labels
are computed by `src/risk.py`. *See* `governance/risk_register.md`.

**28. Which risk worries you most?**
R1: residual 12 (needs owner sign-off and monitoring), because the gap
between groups is measured, not hypothetical (question 16). R3 comes next: residual 12 only
while the tool is not used on real students.

**29. Is your system high-risk under the EU AI Act?**
A support-only dropout warning does not clearly match any of the four
education uses in Annex III, point 3, and the Act would not apply to a
system built and used only in Pakistan. The project applies the high-risk
requirements voluntarily as a benchmark. If scores were reused for
admission, that would change, which is risk R2. *See*
`governance/framework_mapping.md`.

**30. Do you claim conformity with these frameworks?**
No, and the project never says so. It is aligned with them as a benchmark:
each requirement is mapped to a control and a file, marked done or proposed.
Nothing has been audited.

## Engineering and honesty

**31. How do I know these numbers are real?**
`python run_all.py` rebuilds every one of them from the dataset and writes
`reports/metrics.json`; documents are filled in from that file. Two runs with
the same seed give identical values. *See* `tests/test_reproducibility.py`.

**32. Which parts were built with AI assistance?**
See the statement in `README.md`. Be ready to explain any function in your
own words; `docs/CODE_WALKTHROUGH.md` is the map.

**33. What would you do next?**
Validate on local data; decide with sign-off on further mitigation for
Model B; add confidence intervals to the fairness gaps; run a re-evaluation
each term against real outcomes; put real authentication in front of the
role limits.
