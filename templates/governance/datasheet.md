# Datasheet: the dataset behind the prototype

## Origin and licence

- **Name.** Predict Students' Dropout and Academic Success, UCI Machine Learning Repository, dataset id 697.
- **Citation.** Realinho, V., Vieira Martins, M., Machado, J., and Baptista, L. (2021). *Predict Students' Dropout and Academic Success*. UCI Machine Learning Repository. DOI 10.24432/C5MC89.
- **Related paper.** Realinho, V., Machado, J., Baptista, L., and Martins, M. V. (2022). Predicting Student Dropout and Academic Success. *Data*, 7(11), 146. DOI 10.3390/data7110146. Cite the UCI page, not the paper, for the count of {{ data.feature_columns_in_dataset }} feature columns.
- **Licence.** CC BY 4.0. Reuse is allowed with attribution.
- **Where the records come from.** The Polytechnic Institute of Portalegre, Portugal: students enrolled from 2008/2009 to 2018/2019 across 17 undergraduate degrees.
- **Personal data.** The public file has no names and no student numbers. The prototype adds only generated IDs (`STU-0001`, ...) in `src/scoring.py`.

## How the project obtains and stores it

- `python -m src.data` (or the first `python run_all.py`) downloads the data with `ucimlrepo` and caches it in `data/raw/`, which is kept out of Git.
- Every later run reads the cached copy, so the app works offline.
- A schema check runs on every load (`src/data.py`, `check_schema`). It fails loudly on a missing column, a renamed column, a missing value or changed class counts. Tests: `tests/test_data.py`.

## Size and target

| | Count |
| --- | --- |
| Students in the file | {{ data.rows_in_raw_file }} |
| Feature columns in the file | {{ data.feature_columns_in_dataset }} |
| "Enrolled" students, excluded | {{ data.rows_excluded_enrolled }} |
| Students used | {{ data.rows_used }} |
| Training / validation / test | {{ data.split_sizes.train }} / {{ data.split_sizes.validation }} / {{ data.split_sizes.test }} |

- The original label has three classes. The project builds a binary target: dropout = 1, graduate = 0. Labels are compared without regard to upper or lower case.
- "Enrolled" students are excluded from training and testing because their final outcome is unknown. This is a limitation: they are the students a real system would score.
- The share of dropouts among the students used is {{ data.dropout_share | .1% }}; the split is stratified so each part keeps that share.
- No missing values. The schema check confirms this on every load, which also means the code's behaviour on missing data is untested.

## Columns and how they are used

Names are exactly as in the UCI metadata, including the spelling
"Nacionality". The real names, types, number of distinct values and codings
are printed at run time and saved in `reports/tables/schema_check.md`.

| Group | Columns | Model A | Model B |
| --- | --- | --- | --- |
| Demographic | Marital Status, Nacionality, Displaced, Gender, Age at enrollment, International | allowed | allowed |
| Socio-economic | Mother's qualification, Father's qualification, Mother's occupation, Father's occupation, Educational special needs, Debtor, Tuition fees up to date, Scholarship holder | allowed | allowed |
| Macroeconomic | Unemployment rate, Inflation rate, GDP | allowed | allowed |
| Academic at enrolment | Application mode, Application order, Course, Daytime/evening attendance, Previous qualification, Previous qualification (grade), Admission grade | allowed | allowed |
| End of semester 1 | Curricular units 1st sem: credited, enrolled, evaluations, approved, grade, without evaluations | never | allowed |
| End of semester 2 | Curricular units 2nd sem: the same six measures | never | never |
| Target | Target | never a feature | never a feature |

"Allowed" is the ceiling. The deployed Model A uses {{ models.A.features_used }} of its {{ models.A.features_allowed }}
allowed columns and the deployed Model B uses {{ models.B.features_used }} of {{ models.B.features_allowed }}
(see `governance/model_card.md`). The lists live in `config.yaml`.

**Category codes.** These integer columns are codes, not quantities, and are
one-hot encoded: Marital Status, Application mode, Course, Previous
qualification, Nacionality, Mother's qualification, Father's qualification,
Mother's occupation, Father's occupation. Codes seen fewer than
{{ settings.rare_category_min_count }} times **in the training split** are grouped into "other", so the
validation and test splits never influence the grouping
(`tests/test_features.py`).

**Macroeconomic columns** describe the economy in the student's cohort year,
not the student.

## Sensitive attributes used in the fairness audit

| Column | Coding | How it is grouped |
| --- | --- | --- |
| Gender | 1 = male, 0 = female | two groups |
| Age at enrollment | years | bands: {{ settings.age_bin_labels }} |
| Scholarship holder | 1 = yes, 0 = no | two groups |
| Debtor | 1 = yes, 0 = no | two groups |
| Displaced | 1 = yes, 0 = no | two groups |
| International | 1 = yes, 0 = no | two groups |
| Educational special needs | 1 = yes, 0 = no | two groups |
| Marital Status | category code, see `reports/tables/schema_check.md` | one group per code |
| Nacionality | category code, see `reports/tables/schema_check.md` | one group per code |

- A group with fewer than {{ settings.min_group_size }} students in a split is "too small to judge".
- On the test split this leaves these attributes without a judged gap: {{ fairness.A.deployed_test_attributes_not_judged }}.
- Group sizes and metrics: `reports/tables/fairness_groups_A.md` and `reports/tables/fairness_groups_B.md`.

## Known gaps

1. **One institution in Portugal.** This is the main validity limit for a Pakistani university: different admission system, fee structure, grading scale, economy and reasons for leaving.
2. **No enrolment-year column**, so the split is random, not by time. A later cohort may behave differently.
3. **Timing of two columns is unclear.** "Tuition fees up to date" and "Debtor" may be recorded after enrolment (see the fee-timing check in the model card).
4. **"Enrolled" students are excluded** (see above).
5. **Small groups.** International students, students with special educational needs and most nationality codes are too few to audit.
6. **Gender is recorded as two codes only.**
7. **Damaged characters in the metadata.** In the UCI variable descriptions some separator characters between a code and its label arrive as the Unicode replacement character. `src/data.py` (`parse_codebook`) reads both the normal and the damaged separator, and `tests/test_data.py` checks that every code in the data has a label.
8. **Labels reflect one institution's definition of dropout**, which may not match another university's.
