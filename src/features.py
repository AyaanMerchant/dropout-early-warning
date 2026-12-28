# Role in the governance design: this module decides what each model is
# allowed to see. Model A may use enrolment-time columns only; Model B may add
# the semester 1 results. Semester 2 columns are refused outright, because by
# then a warning is too late to help and those columns leak the outcome
# (risk R6). The lists come from config.yaml so a change is a visible diff.

from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler

MODEL_KEYS = ["A", "B"]

MODEL_DESCRIPTIONS = {
    "A": "Model A - at enrolment (earliest warning, weaker signal)",
    "B": "Model B - after semester 1 (later warning, stronger signal)",
}


def forbidden_columns(config):
    """The semester 2 columns, which no model may ever use."""
    return list(config["features"][config["forbidden_feature_group"]])


def feature_columns(config, model_key, exclude=()):
    """Return the columns that model "A" or "B" may use, in a fixed order.

    `exclude` removes named columns, which is how the fairness variant
    "without sensitive columns" and the fee-timing check are built.
    """
    columns = []
    for group_name in config["feature_sets"][model_key]:
        columns.extend(config["features"][group_name])

    leaked = set(columns) & set(forbidden_columns(config))
    if leaked:
        raise ValueError(f"Model {model_key} must not use semester 2 columns: {sorted(leaked)}")

    excluded = set(exclude)
    return [column for column in columns if column not in excluded]


def split_by_kind(columns, config):
    """Separate category-code columns from numeric (and yes/no) columns."""
    code_columns = set(config["categorical_code_columns"])
    categorical = [column for column in columns if column in code_columns]
    numeric = [column for column in columns if column not in code_columns]
    return categorical, numeric


def build_preprocessor(columns, config):
    """Create the (unfitted) preprocessing step for a list of columns.

    Category codes such as Course are labels, not quantities, so each code
    becomes its own yes/no column. Codes that are rare in the TRAINING split
    are grouped into one "other" column; because the grouping is learned when
    the pipeline is fitted on the training split, validation and test rows can
    never influence it. Numbers are standardised so the logistic regression's
    coefficients are comparable.
    """
    categorical, numeric = split_by_kind(columns, config)
    encoder = OneHotEncoder(
        min_frequency=config["rare_category_min_count"],
        handle_unknown="infrequent_if_exist",  # unseen codes also go to "other"
        sparse_output=False,
    )
    return ColumnTransformer(
        transformers=[
            ("categories", encoder, categorical),
            ("numbers", StandardScaler(), numeric),
        ],
        verbose_feature_names_out=False,
    )


def source_column_of_each_model_input(preprocessor, columns, config):
    """For every column the classifier sees, name the original dataset column.

    One-hot encoding turns "Course" into many inputs ("Course_9500", ...).
    Explanations must talk about "Course", so we need this map to add the
    pieces back together.
    """
    categorical, _ = split_by_kind(columns, config)
    sources = []
    for input_name in preprocessor.get_feature_names_out():
        matches = [column for column in categorical if input_name.startswith(column + "_")]
        if len(matches) > 1:
            raise ValueError(f"Model input {input_name!r} matches several columns: {matches}")
        sources.append(matches[0] if matches else input_name)
    return sources
