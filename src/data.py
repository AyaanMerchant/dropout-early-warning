# Role in the governance design: this module is the data gate. Nothing reaches
# a model unless the dataset has the expected columns and class counts, the
# "enrolled" rows (outcome unknown) are removed, and the rows are split once,
# with a fixed seed, into train / validation / test. A wrong or changed
# dataset stops the pipeline loudly instead of producing quiet nonsense.

import re
from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

from src.config import REPO_ROOT

RAW_DATA_FILE = "uci_697_students.csv"
VARIABLES_FILE = "uci_697_variables.csv"
TARGET_NAME = "dropout"  # our binary target: 1 = dropout, 0 = graduate


class SchemaError(Exception):
    """Raised when the dataset does not look like the one this project expects."""


# --------------------------------------------------------------------------
# Download and cache
# --------------------------------------------------------------------------
def raw_dir(config):
    """Folder that holds the cached copy of the dataset (kept out of Git)."""
    return REPO_ROOT / config["data"]["raw_dir"]


def download_raw_data(config):
    """Fetch the dataset from the UCI repository and save it to data/raw/.

    We cache the data so the pipeline and the app work offline afterwards and
    so every run reads exactly the same file. The UCI variable table is saved
    next to it because it is our source for column codings.
    """
    from ucimlrepo import fetch_ucirepo  # imported here: only needed online

    dataset = fetch_ucirepo(id=config["data"]["uci_id"])
    students = pd.concat([dataset.data.features, dataset.data.targets], axis=1)

    folder = raw_dir(config)
    folder.mkdir(parents=True, exist_ok=True)
    students.to_csv(folder / RAW_DATA_FILE, index=False, encoding="utf-8")
    dataset.variables.to_csv(folder / VARIABLES_FILE, index=False, encoding="utf-8")
    print(f"Downloaded UCI dataset {config['data']['uci_id']} to {folder}")


def load_raw_data(config):
    """Return the raw dataset, downloading it first if there is no cached copy."""
    path = raw_dir(config) / RAW_DATA_FILE
    if not path.exists():
        download_raw_data(config)
    return pd.read_csv(path, encoding="utf-8")


def load_variable_table(config):
    """Return the UCI variable table (name, type, description) from the cache."""
    path = raw_dir(config) / VARIABLES_FILE
    if not path.exists():
        download_raw_data(config)
    return pd.read_csv(path, encoding="utf-8")


# --------------------------------------------------------------------------
# Schema check
# --------------------------------------------------------------------------
def all_feature_columns(config):
    """Every feature column named in config.yaml, in group order."""
    columns = []
    for group_columns in config["features"].values():
        columns.extend(group_columns)
    return columns


def check_schema(raw, config):
    """Stop with a clear error if the dataset differs from what we expect.

    A renamed or missing column must fail loudly here. Otherwise a later step
    could silently train on the wrong inputs and the reported numbers would be
    meaningless.
    """
    target_column = config["data"]["target_column"]
    expected = set(all_feature_columns(config)) | {target_column}
    actual = set(raw.columns)

    missing = sorted(expected - actual)
    unexpected = sorted(actual - expected)
    if missing:
        raise SchemaError(f"Dataset is missing expected column(s): {missing}")
    if unexpected:
        raise SchemaError(f"Dataset has unexpected column(s): {unexpected}")

    columns_with_gaps = sorted(raw.columns[raw.isna().any()])
    if columns_with_gaps:
        raise SchemaError(f"Column(s) contain missing values: {columns_with_gaps}")

    feature_frame = raw[all_feature_columns(config)]
    not_numeric = sorted(feature_frame.select_dtypes(exclude="number").columns)
    if not_numeric:
        raise SchemaError(f"Feature column(s) are not numeric: {not_numeric}")


def parse_codebook(description):
    """Turn a UCI description like '1 - single 2 - married' into {1: 'single', ...}.

    The advisor-facing explanations need readable names instead of raw codes,
    and the UCI metadata is the authoritative source for them. Some separators
    arrive as a damaged character (shown as U+FFFD), so we accept that too.
    Returns an empty dictionary when the text is not a code list.
    """
    if not isinstance(description, str):
        return {}
    separator = re.compile(r"(?<!\S)(\d+)\s+[-\u2013\ufffd]\s+")
    pieces = separator.split(description)
    # pieces = [text before first code, code, label, code, label, ...]
    codebook = {}
    for position in range(1, len(pieces) - 1, 2):
        code = int(pieces[position])
        label = pieces[position + 1].strip().rstrip(";").strip()
        codebook[code] = label
    return codebook


def load_codebooks(config):
    """Return {column name: {code: label}} for every column with a code list."""
    variables = load_variable_table(config)
    codebooks = {}
    for _, row in variables.iterrows():
        codebook = parse_codebook(row["description"])
        if codebook:
            codebooks[row["name"]] = codebook
    return codebooks


def describe_schema(raw, config):
    """Build (and print) a table of the real column names, types and codings.

    The brief requires the code to confirm the schema at run time, not to
    trust a document. This table is saved to reports/tables/schema_check.md.
    """
    variables = load_variable_table(config).set_index("name")
    rows = []
    for column in raw.columns:
        description = variables["description"].get(column, "")
        rows.append(
            {
                "column": column,
                "dtype": str(raw[column].dtype),
                "distinct_values": int(raw[column].nunique()),
                "uci_description": str(description)[:120],
            }
        )
    table = pd.DataFrame(rows)
    print(f"Dataset has {len(raw)} rows and {len(raw.columns)} columns:")
    print(table[["column", "dtype", "distinct_values"]].to_string(index=False))
    return table


# --------------------------------------------------------------------------
# Target
# --------------------------------------------------------------------------
def build_binary_target(raw, config):
    """Return the modelling table: features plus `dropout` (1 or 0).

    "Enrolled" students are removed because their final outcome is unknown.
    This is a documented limitation: the model never learns from students who
    were still studying when the data was collected. The published class
    counts are asserted so a changed dataset cannot slip through.
    """
    settings = config["data"]
    labels = raw[settings["target_column"]].astype(str).str.strip().str.lower()

    actual_counts = labels.value_counts().to_dict()
    expected_counts = settings["expected_class_counts"]
    if actual_counts != expected_counts:
        raise SchemaError(
            f"Class counts {actual_counts} differ from the published counts "
            f"{expected_counts}."
        )

    keep = labels != settings["excluded_label"]
    data = raw.loc[keep, all_feature_columns(config)].copy()
    data[TARGET_NAME] = (labels[keep] == settings["positive_label"]).astype(int)
    data.index.name = "row_id"  # the row number in the raw file
    return data


# --------------------------------------------------------------------------
# Splits
# --------------------------------------------------------------------------
def split_data(data, config):
    """Split into train / validation / test, stratified on the target.

    One fixed seed from config.yaml makes the split identical on every run.
    Train fits the models, validation is used for every choice (model,
    calibration, thresholds, fairness variant), and test is touched once at
    the very end.
    """
    seed = config["seed"]
    shares = config["split"]

    train, rest = train_test_split(
        data,
        train_size=shares["train"],
        stratify=data[TARGET_NAME],
        random_state=seed,
    )
    validation_share_of_rest = shares["validation"] / (
        shares["validation"] + shares["test"]
    )
    validation, test = train_test_split(
        rest,
        train_size=validation_share_of_rest,
        stratify=rest[TARGET_NAME],
        random_state=seed,
    )
    return {"train": train, "validation": validation, "test": test}


def load_splits(config):
    """Run the whole data gate: load, check, build the target and split."""
    raw = load_raw_data(config)
    check_schema(raw, config)
    data = build_binary_target(raw, config)
    return split_data(data, config)


if __name__ == "__main__":
    # `python -m src.data` downloads the dataset and prints the real schema.
    from src.config import load_config

    project_config = load_config()
    raw_data = load_raw_data(project_config)
    check_schema(raw_data, project_config)
    describe_schema(raw_data, project_config)
    split_sizes = {name: len(part) for name, part in load_splits(project_config).items()}
    print(f"Schema check passed. Split sizes: {split_sizes}")
