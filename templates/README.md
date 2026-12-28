# Governed, human-in-the-loop early warning for student dropout

*A NIST AI RMF and EU AI Act aligned framework. Course project in AI
Governance and Risk Management.*

A decision-support prototype. A model estimates each student's dropout risk
and routes high-risk and uncertain cases to a human advisor, inside a
documented governance layer: fairness audit, explanations, an override rule,
an append-only audit log, a kill switch, drift monitoring and a risk
register.

> **Prototype on public data. Not real students. Not validated for any
> university. Aligned with the frameworks named below as a benchmark; not
> audited, and no claim of legal conformity is made.**

## Purpose

**Intended use.** {{ settings.intended_use }}

**The model only produces a score and a suggested tier. Every action that
touches a student is taken by a person.**

## Prohibited uses

{{ settings.prohibited_uses }}.

## Setup

Python 3.11 or newer. No GPU, no Docker, no paid service.

```
python -m venv .venv
```

Activate it: `.venv\Scripts\activate` on Windows, `source .venv/bin/activate`
on macOS and Linux. Then:

```
pip install -r requirements.txt
```

## Run

```
python run_all.py
```

Rebuilds everything: data, models, tables, figures, `reports/metrics.json`
and the documents. The first run downloads the dataset to `data/raw/` and
needs an internet connection; later runs use the cached copy. It takes about
two minutes on a laptop.

```
pytest
```

Runs the tests. On a fresh clone the first run also runs the pipeline once.

```
streamlit run app/app.py
```

Starts the prototype at <http://localhost:8501>. It works offline.

```
python run_all.py --docs-only
```

Re-fills the documents from `reports/metrics.json` after you edit a file in
`templates/`, without retraining.

Not in Git, by design: `data/raw/` (the cached dataset), `models/` (the
trained models) and `data/audit/` (the audit log created when the app runs).
`python run_all.py` recreates the first two.

## Dataset

Realinho, V., Vieira Martins, M., Machado, J., and Baptista, L. (2021).
*Predict Students' Dropout and Academic Success*. UCI Machine Learning
Repository. DOI 10.24432/C5MC89. Licence: CC BY 4.0.

{{ data.rows_in_raw_file }} students of the Polytechnic Institute of Portalegre, Portugal, enrolled
2008/2009 to 2018/2019. {{ data.rows_excluded_enrolled }} still-enrolled students are excluded, leaving
{{ data.rows_used }}. Details: `governance/datasheet.md`.

## Results summary

Generated from `reports/metrics.json` (seed {{ run.seed }}, model version {{ run.model_version }}). Test
split of {{ models.A.test.rows }} students, evaluated once. Brackets are {{ settings.confidence_level | .0% }} bootstrap
intervals.

| | Model A, at enrolment | Model B, after semester 1 |
| --- | --- | --- |
| Columns used | {{ models.A.features_used }} | {{ models.B.features_used }} |
| ROC-AUC | {{ models.A.test.roc_auc }} ({{ models.A.test.confidence_intervals.roc_auc | range }}) | {{ models.B.test.roc_auc }} ({{ models.B.test.confidence_intervals.roc_auc | range }}) |
| Recall at the High threshold | {{ models.A.test.recall }} ({{ models.A.test.confidence_intervals.recall | range }}) | {{ models.B.test.recall }} ({{ models.B.test.confidence_intervals.recall | range }}) |
| Precision at the High threshold | {{ models.A.test.precision }} ({{ models.A.test.confidence_intervals.precision | range }}) | {{ models.B.test.precision }} ({{ models.B.test.confidence_intervals.precision | range }}) |
| Brier score | {{ models.A.test.brier }} | {{ models.B.test.brier }} |
| Review queue size | {{ models.A.test.review_queue_size }} | {{ models.B.test.review_queue_size }} |
| Worst false negative rate gap | {{ models.A.test.worst_fnr_gap }} ({{ models.A.test.worst_fnr_gap_attribute }}) | {{ models.B.test.worst_fnr_gap }} ({{ models.B.test.worst_fnr_gap_attribute }}) |
| Fairness target of {{ settings.fnr_gap_target | .2f }} met | {{ fairness.A.deployed_test_target_met }} | {{ fairness.B.deployed_test_target_met }} |

- A majority-class guess is {{ models.A.test.majority_baseline_accuracy }} accurate.
- Where the last row says "no", the fairness target is missed. That is reported as residual risk R1, not hidden.
- Drift monitoring: {{ monitoring.held_out_batch.alerts }} alerts on the unshifted batch, {{ monitoring.shifted_batch.alerts }} on the deliberately shifted one.

Full results: `governance/model_card.md`. Facts for the report: `docs/REPORT_FACTS.md`.

## Known limits

1. Trained and tested on students of one Portuguese institution. Not validated for Pakistani students.
2. The fairness target is not met for every attribute (see the table above).
3. Still-enrolled students are excluded, although they are who a real system would score.
4. Two fee columns may be recorded after enrolment; Model A is reported with and without them.
5. The split is random, not by year, so performance on a later cohort is untested.
6. No real authentication: a reviewer picks a role from a dropdown.
7. No advisor has used the tool, so real override behaviour is unknown.

## Where things are

| Path | What |
| --- | --- |
| `config.yaml` | Seed, feature lists, thresholds, roles, kill switch |
| `run_all.py` | One command: data, models, reports, documents |
| `src/` | The pipeline, one module per build step |
| `app/app.py` | The Streamlit prototype |
| `tests/` | Automated tests |
| `governance/` | Risk register, framework mapping, model card, datasheet, policies, change log |
| `reports/` | `metrics.json`, tables, figures (300 dpi), monitoring report |
| `docs/` | Code walkthrough, viva questions, report facts, demo checklist |
| `templates/` | The source of every generated document |

Frameworks used as a benchmark: NIST AI RMF 1.0, the EU AI Act (Chapter III,
Section 2) and ISO/IEC 42001:2023. Mapping: `governance/framework_mapping.md`.

## Statement on AI assistance

This repository was built with an AI coding assistant (Claude Code, by
Anthropic) working from a written build brief dated 28 December 2026.

- **Drafted with AI assistance:** all code in `src/`, `app/`, `tests/` and `run_all.py`; the templates in `templates/` and the documents generated from them in `governance/`, `docs/` and this README; the figures and tables, which the code produces.
- **Set in the brief, before the build:** the scope and decision rights, the dataset, the timing split between Models A and B, the metrics, the fairness criteria and targets, the list of governance documents and the eight risks.
- **Proposed by the assistant and waiting for the student's confirmation:** the likelihood and impact scores in the risk register, and the rule that the threshold optimizer is compared but not deployed automatically.
- **Not written by the assistant:** the IEEE report and the concept note.
- [TO BE COMPLETED BY THE STUDENT] What you reviewed, changed or decided yourself after the build.

## Open items

- [TO BE SUPPLIED BY THE STUDENT] Group member names, roll numbers and each person's contribution.
- [TO BE SUPPLIED BY THE STUDENT] University and department name.
- [TO BE SUPPLIED BY THE STUDENT] GitHub account and repository name. Nothing has been pushed.
- [TO BE SUPPLIED BY THE STUDENT] Hosted online, or shown on a laptop only.
- [TO BE CONFIRMED BY THE STUDENT] The proposed risk scores and acceptance thresholds in `governance/risk_register.md`.
- [TO BE SUPPLIED BY THE STUDENT] Viva date.
