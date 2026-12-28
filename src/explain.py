# Role in the governance design: an advisor must be able to see WHY a student
# was scored as they were, in plain words, before deciding anything. This
# module turns the model's arithmetic into "the five things that pushed this
# score up or down most", and marks any reason that is a sensitive attribute
# so the advisor knows it must not be the basis for the decision.

import numpy as np
import pandas as pd
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression

from src import features, reporting
from src.data import TARGET_NAME
from src.reporting import COLOURS, plt

try:
    import shap
except ImportError:  # the brief's fallback: permutation importance only
    shap = None

RAISES = "raises risk"
LOWERS = "lowers risk"

# Plain-language names an advisor can read, for every column a model may use.
PLAIN_LABELS = {
    "Marital Status": "Marital status",
    "Nacionality": "Nationality",
    "Displaced": "Living away from home (displaced)",
    "Gender": "Gender",
    "Age at enrollment": "Age when enrolling",
    "International": "International student",
    "Mother's qualification": "Mother's education level",
    "Father's qualification": "Father's education level",
    "Mother's occupation": "Mother's occupation",
    "Father's occupation": "Father's occupation",
    "Educational special needs": "Educational special needs",
    "Debtor": "Has unpaid debt to the institution",
    "Tuition fees up to date": "Tuition fees paid up to date",
    "Scholarship holder": "Holds a scholarship",
    "Unemployment rate": "National unemployment rate in the entry year (%)",
    "Inflation rate": "National inflation rate in the entry year (%)",
    "GDP": "National GDP growth in the entry year",
    "Application mode": "How the student applied",
    "Application order": "Rank of this course among the student's choices (0 = first)",
    "Course": "Course",
    "Daytime/evening attendance": "Daytime or evening classes",
    "Previous qualification": "Previous qualification",
    "Previous qualification (grade)": "Grade of previous qualification (0-200)",
    "Admission grade": "Admission grade (0-200)",
    "Curricular units 1st sem (credited)": "Semester 1: course units credited",
    "Curricular units 1st sem (enrolled)": "Semester 1: course units enrolled in",
    "Curricular units 1st sem (evaluations)": "Semester 1: number of assessments taken",
    "Curricular units 1st sem (approved)": "Semester 1: course units passed",
    "Curricular units 1st sem (grade)": "Semester 1: average grade (0-20)",
    "Curricular units 1st sem (without evaluations)": "Semester 1: course units with no assessment",
}


# --------------------------------------------------------------------------
# Contributions
# --------------------------------------------------------------------------
def build_explainer(pipeline, background, columns):
    """Create a SHAP explainer for the classifier inside a fitted pipeline.

    SHAP splits one prediction into a contribution per input, relative to the
    average student in `background` (the training split). Logistic regression
    uses the exact linear explainer; the random forest uses the tree
    explainer. The explainer always looks at the uncalibrated model:
    calibration only rescales the score and does not change what pushed it.
    """
    if shap is None:
        return None
    classifier = pipeline.named_steps["classifier"]
    if isinstance(classifier, LogisticRegression):
        background_inputs = pipeline.named_steps["preprocess"].transform(background[columns])
        return shap.LinearExplainer(classifier, background_inputs)
    return shap.TreeExplainer(classifier)


def contributions_by_column(pipeline, explainer, frame, columns, config):
    """Return one row per student and one column per ORIGINAL dataset column.

    The classifier works on one-hot inputs ("Course_9500", ...). We add the
    pieces that belong to the same original column back together, so a reason
    reads "Course", not a code. Positive values push the risk score up.
    """
    preprocess = pipeline.named_steps["preprocess"]
    inputs = preprocess.transform(frame[columns])
    values = np.asarray(explainer.shap_values(inputs))
    if values.ndim == 3:  # tree explainer: one slice per class, keep "dropout"
        values = values[:, :, 1]

    sources = np.array(features.source_column_of_each_model_input(preprocess, columns, config))
    summed = {column: values[:, sources == column].sum(axis=1) for column in columns}
    return pd.DataFrame(summed, index=frame.index)


def describe_value(column, value, codebooks):
    """Write a student's value in words where the UCI codebook has a name."""
    names = codebooks.get(column, {})
    if value in names:
        return str(names[value])
    if float(value).is_integer():
        return str(int(value))
    return f"{float(value):.1f}"


def top_reasons(contribution_row, student_row, codebooks, sensitive_columns, how_many=5):
    """The `how_many` columns that moved this student's score the most.

    Each reason says what the column is, what this student's value is, and
    whether it raised or lowered the score. `sensitive` is True for audited
    attributes: the app shows those with a warning instead of hiding them.
    """
    strongest = contribution_row.abs().sort_values(ascending=False, kind="stable").head(how_many)
    reasons = []
    for column in strongest.index:
        contribution = float(contribution_row[column])
        reasons.append(
            {
                "column": column,
                "label": PLAIN_LABELS.get(column, column),
                "value": describe_value(column, student_row[column], codebooks),
                "direction": RAISES if contribution > 0 else LOWERS,
                "contribution": round(contribution, 4),
                "sensitive": column in sensitive_columns,
            }
        )
    return reasons


def count_students_with_sensitive_reason(contributions, sensitive_columns, how_many=5):
    """How many students have at least one sensitive attribute in their top reasons."""
    sensitive = set(sensitive_columns)
    count = 0
    for _, row in contributions.iterrows():
        strongest = row.abs().sort_values(ascending=False, kind="stable").head(how_many).index
        if sensitive & set(strongest):
            count += 1
    return count


# --------------------------------------------------------------------------
# Global importance
# --------------------------------------------------------------------------
def global_importance(pipeline, explainer, frame, columns, config):
    """Rank the columns by how much they move scores on average.

    With SHAP: the mean absolute contribution of each column. Without SHAP
    (fallback): scikit-learn's permutation importance, the drop in ROC-AUC
    when one column is shuffled. Returns a table sorted from most important.
    """
    if explainer is not None:
        contributions = contributions_by_column(pipeline, explainer, frame, columns, config)
        importance = contributions.abs().mean()
        method = "mean absolute SHAP contribution"
    else:
        result = permutation_importance(
            pipeline,
            frame[columns],
            frame[TARGET_NAME],
            scoring="roc_auc",
            n_repeats=10,
            random_state=config["seed"],
        )
        importance = pd.Series(result.importances_mean, index=columns)
        method = "permutation importance (drop in ROC-AUC)"

    table = importance.sort_values(ascending=False, kind="stable").reset_index()
    table.columns = ["column", "importance"]
    table["label"] = [PLAIN_LABELS.get(column, column) for column in table["column"]]
    table["method"] = method
    return table


def plot_global_importance(tables, path, how_many=10):
    """Bar chart of the most important columns for Models A and B.

    `tables` is {model_key: table from `global_importance`}.
    """
    reporting.apply_figure_style()
    figure, axes = plt.subplots(1, len(tables), figsize=(reporting.PAGE_WIDTH_IN, 3.2))

    for axis, (model_key, table) in zip(np.atleast_1d(axes), tables.items()):
        top = table.head(how_many).iloc[::-1]  # largest at the top of the chart
        axis.barh(top["label"], top["importance"], color=COLOURS[model_key], height=0.6)
        method = table["method"].iloc[0]
        axis.set_xlabel(method[0].upper() + method[1:])
        axis.set_title(f"Model {model_key}: what moves the score most", loc="left")
        axis.grid(axis="y", visible=False)
        axis.tick_params(axis="y", labelsize=6.5)

    figure.tight_layout()
    reporting.save_figure(figure, path)
