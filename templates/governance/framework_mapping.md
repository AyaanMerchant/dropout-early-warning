# Framework mapping

Each row links a framework requirement to a control in this repository and
to the file that proves the control exists. **Status** is *done* when the
control is implemented and tested in the prototype, and *proposed* when it is
described but not built.

The prototype is **aligned with** these frameworks as a benchmark. It is a
student project: it has not been audited, and it makes no claim of legal
conformity with any of them.

## 1. NIST AI Risk Management Framework 1.0 (NIST AI 100-1)

Mapped to the four core functions of version 1.0, published in January 2023.
NIST is revising the framework (see "Sources checked"), so version 1.0 is
cited by name.

| Function | Control implemented | Evidence | Status |
| --- | --- | --- | --- |
| Govern | Accountable roles are named as roles, with who may see scores, who may switch the model off and who may switch it back on | `config.yaml` (roles); `governance/human_oversight_policy.md` | done |
| Govern | Intended use and prohibited uses are written down and shown to every user | `config.yaml`; `app/app.py` (Overview page); `governance/model_card.md` | done |
| Govern | A risk acceptance rule exists before the scores are read: {{ settings.risk_accept_max_score }} or less accepted, up to {{ settings.risk_sign_off_max_score }} owner sign-off, above that not acceptable | `config.yaml` (risk_register); `src/risk.py`; `tests/test_risk.py` | done |
| Govern | Named people for each role, and advisor training | none | proposed |
| Map | Context, users, affected people and limits are documented | `governance/model_card.md`; `governance/datasheet.md` | done |
| Map | Risks are identified with cause, owner and inherent score | `governance/risk_register.md` | done |
| Map | What is automated and what a person decides is fixed and shown | `governance/human_oversight_policy.md`; `app/app.py` (Overview page) | done |
| Measure | Performance with confidence intervals, and calibration, on a test split used once | `src/evaluate.py`; `reports/tables/performance_test.md`; `reports/figures/calibration_curve.png` | done |
| Measure | Error rates per group for every sensitive attribute, with a gap target | `src/fairness.py`; `reports/tables/fairness_gaps_A.md`; `reports/tables/fairness_gaps_B.md` | done |
| Measure | Leakage tests and a with/without check on two columns of unclear timing | `tests/test_features.py`; `reports/tables/fee_timing_check.md` | done |
| Measure | Results are reproducible from one command and one seed | `run_all.py`; `tests/test_reproducibility.py`; `reports/metrics.json` | done |
| Measure | Validation on local students | none | proposed |
| Manage | Risks are treated, re-scored and compared with the acceptance rule | `governance/risk_register.md` | done |
| Manage | A person decides every action; an override needs a written reason | `src/audit.py`; `app/app.py` (Student detail page); `tests/test_audit.py` | done |
| Manage | Drift and fairness are re-checked on every new batch, with alerts | `src/monitor.py`; `reports/monitoring.md` | done |
| Manage | The model can be switched off at once, and every change is recorded | `src/scoring.py`; `governance/incident_response.md`; `governance/change_log.md` | done |
| Manage | Re-evaluation each term against real outcomes, and retraining | `governance/incident_response.md` | proposed |

## 2. EU Artificial Intelligence Act, Regulation (EU) 2024/1689

### Classification, argued honestly

Annex III, point 3 lists four education uses as high-risk: (a) deciding
access or admission, or assigning people to institutions; (b) evaluating
learning outcomes; (c) assessing the level of education a person will receive
or can access; (d) monitoring and detecting prohibited behaviour during
tests. **A support-only dropout warning does not clearly match any of the
four.**

The project therefore applies the high-risk requirements of Chapter III,
Section 2 **voluntarily, as a benchmark**. Two further points:

- The Act would not apply to a system built and used only inside Pakistan with no output used in the Union. This is a reading of the scope article, not legal advice.
- If the scores were reused for admission or to decide which programme a student may enter, the use would move towards points 3(a) or 3(c). That is exactly risk R2 in the risk register.

Application date: the obligations for Annex III systems apply from
**2 December 2027**. The original date was 2 August 2026; it was moved by the
Digital Omnibus on AI, Regulation (EU) 2026/1744.

### Mapping to Chapter III, Section 2

Mapped at article level. No paragraph is cited.

| Article | Control implemented | Evidence | Status |
| --- | --- | --- | --- |
| Art. 9, risk management system | Risk register with inherent and residual scores, an acceptance rule and owners; risks re-measured by monitoring | `governance/risk_register.md`; `src/risk.py`; `reports/monitoring.md` | done |
| Art. 9 | Review of the register on a fixed schedule | `governance/human_oversight_policy.md` | proposed |
| Art. 10, data and data governance | Datasheet; schema check on every load; fixed, seeded splits; bias examined per group; known gaps listed | `governance/datasheet.md`; `src/data.py`; `tests/test_data.py`; `src/fairness.py` | done |
| Art. 11, technical documentation | Model card, datasheet, code walkthrough, and the environment recorded with the results | `governance/model_card.md`; `governance/datasheet.md`; `docs/CODE_WALKTHROUGH.md`; `reports/metrics.json` | done, as project documents; not a documentation file in the format the Act sets out |
| Art. 12, record-keeping | Append-only log of every scoring event, decision and change, with model version and input hash | `src/audit.py`; `tests/test_audit.py` | done |
| Art. 13, transparency and provision of information to deployers | Overview page with uses, limits and data origin; reasons in plain language; the number is labelled a risk score, not a chance | `app/app.py`; `src/explain.py`; `governance/model_card.md` | done |
| Art. 14, human oversight | Decision form, mandatory reason for an override, uncertainty flag, kill switch, guidance against automation bias | `app/app.py`; `src/tiering.py`; `src/scoring.py`; `governance/human_oversight_policy.md` | done |
| Art. 14 | Training for advisors before use | none | proposed |
| Art. 15, accuracy, robustness and cybersecurity | Accuracy: test metrics with intervals. Robustness: reproducibility test, drift monitoring, shifted-batch demonstration | `reports/tables/performance_test.md`; `tests/test_reproducibility.py`; `src/monitor.py` | done |
| Art. 15 | Cybersecurity: authentication, encryption, access control | none; the prototype has no real login | proposed |

## 3. ISO/IEC 42001:2023

Mapped at theme level. Requirements sit in clauses 4 to 10, with reference
controls in Annex A.

| Clause | Theme | Control implemented | Evidence | Status |
| --- | --- | --- | --- | --- |
| 5.2 | AI policy | A project-level policy: intended use, prohibited uses, decision rights | `governance/human_oversight_policy.md`; `config.yaml` | done at project level; an organisation-wide AI policy approved by top management is proposed |
| 6.1.2 | AI risk assessment | Risks identified and scored by one written method | `governance/risk_register.md`; `src/risk.py` | done |
| 6.1.3 | AI risk treatment | Controls per risk, residual scores, acceptance rule | `governance/risk_register.md` | done |
| 6.1.4 | AI system impact assessment | Affected people and possible harms are described; error rates per group are measured | `governance/model_card.md`; `reports/tables/fairness_gaps_A.md`; `reports/tables/fairness_gaps_B.md` | partly done; a separate impact assessment document is proposed |
| 8 | Operation | One command rebuilds everything; decisions are logged; kill switch; incident procedure | `run_all.py`; `src/audit.py`; `governance/incident_response.md` | done |
| 9 | Performance evaluation | Performance, fairness and drift are measured and reported | `src/evaluate.py`; `src/fairness.py`; `src/monitor.py`; `reports/metrics.json` | done; internal audit and management review are proposed |
| 10 | Improvement | Change log; post-incident review steps | `governance/change_log.md`; `governance/incident_response.md` | process defined; no real incident has occurred |

## 4. Pakistan

| Topic | Position | Status |
| --- | --- | --- |
| National AI Policy 2025 | Approved by the federal cabinet on 30 July 2025. The project is aligned with its direction of responsible AI use; the policy sets no specific technical requirement that this prototype was tested against | referenced |
| Personal data protection law | No comprehensive personal data protection law had been enacted when this was checked; the Personal Data Protection Bill is still a draft. **This is a governance gap**: a real deployment would have no national law defining lawful use of student data, so the project uses the frameworks above as its benchmark and keeps to public data | gap, stated |
| Local validation | The model has never been tested on Pakistani students | proposed |

## 5. Sources checked

Checked on 28 December 2026. Re-check every row before the viva, because
several of these are moving.

| Fact | Source used | Note |
| --- | --- | --- |
| Four core functions of AI RMF 1.0 | NIST AI 100-1 | Version 1.0 is still the final version |
| NIST revision in progress, under a new name | NIST's framework page, <https://www.nist.gov/itl/ai-risk-management-framework>: the initial public draft of the first update was released on 9 December 2026 as the "Super Intelligence Risk Management Framework (SI RMF 2.0)", open for public comment until 8 February 2027 | Draft only; cite AI RMF 1.0. The draft itself was not read for this project, so say nothing about its contents |
| Titles of Articles 9 to 15; Annex III point 3 | Text of Regulation (EU) 2024/1689 | Article level only |
| Annex III date of 2 December 2027; Regulation (EU) 2026/1744 | National Law Review, <https://natlawreview.com/article/eu-digital-omnibus-ai-enters-force>; European Parliament legislative train, <https://www.europarl.europa.eu/legislative-train/package-digital-package/file-digital-omnibus-on-ai> | Secondary sources; confirm in the Official Journal before citing |
| ISO/IEC 42001:2023 clause numbers and titles | ISO's published preview of the standard | The full standard is paid; confirm against it before citing |
| National AI Policy 2025 approval date | Dawn, 30 July 2025 | |
| No enacted data protection law | No enactment found in a web check | A negative finding; re-check |
| Stability index bands of {{ settings.psi_warning | .2f }} and {{ settings.psi_alert | .2f }} | Yurdakul, B. and Naranjo, J. (2020). Statistical properties of the population stability index. *Journal of Risk Model Validation*, 14(4), 89-100. DOI 10.21314/JRMV.2020.227 | A convention, not a statistical test |
| Dataset size, columns, licence | UCI Machine Learning Repository, dataset 697 | Confirmed again at run time by the schema check |

Project choices, not sourced facts: the {{ settings.fnr_gap_target | .2f }} gap target, the
{{ settings.min_group_size }}-student small-group rule, the {{ settings.high_min_validation_recall | .2f }} recall floor and the
{{ settings.uncertainty_band | .2f }} uncertainty band.
