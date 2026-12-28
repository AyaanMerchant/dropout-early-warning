# Change log

Every model, threshold or policy change, with its date and the role that
approves it. To add an entry, edit `templates/governance/change_log.md` and
run `python run_all.py --docs-only`.

Changes made while the app is running (the kill switch, and the thresholds
written by `run_all.py`) are also stored automatically in the append-only
audit log, where they can be seen on the app's Audit log page.

**Sign-off.** The prototype has no real approvers. "Pending" below means the
student who owns the project has not yet confirmed the entry in the role
shown.

| Date | Type | Change | Why | Approver role | Sign-off |
| --- | --- | --- | --- | --- | --- |
| 2026-12-28 | Policy | Intended use, prohibited uses, decision rights and roles fixed in `config.yaml` | Taken from the project brief before any model was trained | Head of student affairs | pending |
| 2026-12-28 | Policy | Feature sets A and B fixed; second-semester columns forbidden in both | Timing is a governance decision: a model may only see what is known when it is used | Model owner | pending |
| 2026-12-28 | Policy | Fairness variant rule narrowed: only variants with one threshold for everybody can be deployed automatically; the threshold optimizer is compared but needs human sign-off | The first version of the rule picked the variant with the smallest validation gap, which would have deployed group-specific, partly random thresholds for Model B without anyone deciding to. Changed on validation results, before the test split was evaluated | Model owner | pending |
| 2026-12-28 | Model | Model A version {{ run.model_version }} released: {{ models.A.algorithm }}, variant {{ models.A.deployed_variant }}, {{ models.A.features_used }} columns, calibrated: {{ models.A.calibration.calibrated }} | First release. Choices made on the validation split by the written rules in `governance/model_card.md` | Model owner | pending |
| 2026-12-28 | Model | Model B version {{ run.model_version }} released: {{ models.B.algorithm }}, variant {{ models.B.deployed_variant }}, {{ models.B.features_used }} columns, calibrated: {{ models.B.calibration.calibrated }} | First release. Same rules | Model owner | pending |
| 2026-12-28 | Threshold | Model A: High {{ models.A.thresholds.high | .4f }}, Medium {{ models.A.thresholds.medium | .4f }} | Highest thresholds that keep validation recall at or above {{ settings.high_min_validation_recall | .2f }} (High) and {{ settings.medium_min_validation_recall | .2f }} (Medium) | Model owner | pending |
| 2026-12-28 | Threshold | Model B: High {{ models.B.thresholds.high | .4f }}, Medium {{ models.B.thresholds.medium | .4f }} | Same rule | Model owner | pending |
| 2026-12-28 | Monitoring | Stability index: a numeric column with few distinct values is now binned as a number, not treated as a set of categories | In the first shifted-batch run every shifted value counted as an unseen category, which inflated the index. Only coded and yes/no columns are categories now. This changed the monitoring report only; no model, threshold or fairness choice changed | Model owner | pending |
| 2026-12-28 | Policy | Risk acceptance rule set: {{ settings.risk_accept_max_score }} or less accepted, up to {{ settings.risk_sign_off_max_score }} owner sign-off and monitoring, above that not acceptable | Proposed in the project brief | Academic leadership | pending |

## The one-look rule, as it was actually kept

`run_all.py` evaluates the test split in its fourth stage, after the
algorithm, calibration, thresholds and fairness variant are fixed. The
pipeline was run more than once during the build, and each run evaluates the
test split again with the same seed and the same result. After the first
test evaluation, the changes were to figure layout, the monitoring rule
above, the app and the documents. No model, threshold or mitigation choice was changed
after test results were seen.
