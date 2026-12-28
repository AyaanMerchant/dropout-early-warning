# Role in the governance design: this module is the fairness audit (risk R1).
# It measures, for every sensitive attribute, how often each group's at-risk
# students are missed (false negative rate) and how often each group is
# flagged (selection rate), compares three variants of the model, and picks
# one by a written rule. Groups too small to judge are marked, not hidden.

import numpy as np
import pandas as pd
from fairlearn.metrics import (
    MetricFrame,
    count,
    false_negative_rate,
    false_positive_rate,
    selection_rate,
    true_positive_rate,
)
from fairlearn.postprocessing import ThresholdOptimizer

from src import reporting
from src.data import TARGET_NAME
from src.reporting import COLOURS, plt

AGE_COLUMN = "Age at enrollment"
AGE_BAND = "Age band"
OTHER_GROUP = "other (small groups)"

BASELINE = "baseline"
NO_SENSITIVE = "no_sensitive_columns"
THRESHOLD_OPTIMIZER = "threshold_optimizer"
VARIANT_LABELS = {
    BASELINE: "Baseline",
    NO_SENSITIVE: "No sensitive columns",
    THRESHOLD_OPTIMIZER: "Threshold optimizer",
}
VARIANT_MARKERS = {BASELINE: "o", NO_SENSITIVE: "s", THRESHOLD_OPTIMIZER: "D"}
VARIANT_COLOURS = {
    BASELINE: COLOURS["A"],
    NO_SENSITIVE: COLOURS["B"],
    THRESHOLD_OPTIMIZER: COLOURS["third"],
}


# --------------------------------------------------------------------------
# Groups
# --------------------------------------------------------------------------
def describe_groups(frame, config, codebooks):
    """Return one readable column per audited attribute for each student.

    Codes become the names from the UCI codebook (1 -> "male"), and age
    becomes a documented band, so the audit tables can be read directly.
    """
    settings = config["fairness"]
    groups = pd.DataFrame(index=frame.index)
    for column in settings["sensitive_columns"]:
        if column == AGE_COLUMN:
            bands = pd.cut(
                frame[column],
                bins=settings["age_bin_edges"],
                labels=settings["age_bin_labels"],
            )
            groups[AGE_BAND] = bands.astype(str)
        else:
            names = codebooks.get(column, {})
            groups[column] = [names.get(code, f"code {code}") for code in frame[column]]
    return groups


# --------------------------------------------------------------------------
# Group metrics and gaps
# --------------------------------------------------------------------------
def group_table(truth, flagged, groups, min_group_size):
    """Fairness metrics for each group of one attribute.

    Uses Fairlearn's MetricFrame. `judged` is False for groups below the
    minimum size: their numbers are shown but excluded from the gaps, because
    a rate computed on a handful of students is mostly noise.
    """
    truth = np.asarray(truth)
    flagged = np.asarray(flagged).astype(int)
    groups = pd.Series(np.asarray(groups), name="group")

    frame = MetricFrame(
        metrics={
            "group_size": count,
            "recall": true_positive_rate,
            "false_negative_rate": false_negative_rate,
            "false_positive_rate": false_positive_rate,
            "selection_rate": selection_rate,
        },
        y_true=truth,
        y_pred=flagged,
        sensitive_features=groups,
    )
    table = frame.by_group.reset_index()
    table["group"] = table["group"].astype(str)
    table["group_size"] = table["group_size"].astype(int)

    dropouts_by_group = pd.Series(truth).groupby(groups.to_numpy()).sum()
    table["dropouts_in_group"] = [int(dropouts_by_group[name]) for name in table["group"]]

    # A group with no dropouts has no false negative rate; say so instead of 0.
    no_dropouts = table["dropouts_in_group"] == 0
    table.loc[no_dropouts, ["recall", "false_negative_rate"]] = np.nan
    no_graduates = table["dropouts_in_group"] == table["group_size"]
    table.loc[no_graduates, "false_positive_rate"] = np.nan

    table["judged"] = table["group_size"] >= min_group_size
    return table


def gap(values):
    """Largest minus smallest value, or None when fewer than two groups."""
    values = values.dropna()
    if len(values) < 2:
        return None
    return float(values.max() - values.min())


def gaps_for_attribute(table):
    """The two fairness gaps for one attribute, over judged groups only."""
    judged = table[table["judged"]]
    return {
        "fnr_gap": gap(judged["false_negative_rate"]),
        "selection_rate_gap": gap(judged["selection_rate"]),
        "groups_judged": int(len(judged)),
        "groups_too_small": int((~table["judged"]).sum()),
    }


def audit(truth, flagged, groups_frame, config):
    """Audit every sensitive attribute. Returns (long table, gaps by attribute)."""
    min_group_size = config["fairness"]["min_group_size"]
    tables = []
    gaps = {}
    for attribute in groups_frame.columns:
        table = group_table(truth, flagged, groups_frame[attribute], min_group_size)
        table.insert(0, "attribute", attribute)
        tables.append(table)
        gaps[attribute] = gaps_for_attribute(table)
    return pd.concat(tables, ignore_index=True), gaps


def worst_gap(gaps, gap_name):
    """Return (largest gap, its attribute) across attributes that can be judged."""
    judged = {name: values[gap_name] for name, values in gaps.items() if values[gap_name] is not None}
    if not judged:
        return None, None
    attribute = max(judged, key=judged.get)
    return judged[attribute], attribute


# --------------------------------------------------------------------------
# Mitigation: Fairlearn ThresholdOptimizer
# --------------------------------------------------------------------------
def large_groups(groups, min_group_size):
    """Names of the groups with at least `min_group_size` rows."""
    sizes = pd.Series(np.asarray(groups)).value_counts()
    return set(sizes.index[sizes >= min_group_size])


def merge_small_groups(groups, groups_to_keep):
    """Put every group outside `groups_to_keep` into one "other" group.

    The optimizer sets one threshold per group and cannot learn one from a
    handful of students, so small groups share a threshold.
    """
    return [name if name in groups_to_keep else OTHER_GROUP for name in np.asarray(groups)]


def fit_threshold_optimizer(scorer, validation, columns, groups, config):
    """Fit Fairlearn's ThresholdOptimizer for equal false negative rates.

    Design trade-off (recorded in the model card): this method needs the
    sensitive attribute at prediction time, sets a different threshold for
    each group, and may randomise decisions near a threshold. It is fitted on
    the validation split; the trained model itself is left unchanged.
    """
    optimizer = ThresholdOptimizer(
        estimator=scorer,
        constraints="false_negative_rate_parity",
        objective="balanced_accuracy_score",
        prefit=True,
        predict_method="predict_proba",
    )
    optimizer.fit(validation[columns], validation[TARGET_NAME], sensitive_features=groups)
    return optimizer


def threshold_optimizer_flags(optimizer, frame, columns, groups, config):
    """Return 0/1 flags from the fitted optimizer, with a fixed random state."""
    flags = optimizer.predict(
        frame[columns], sensitive_features=groups, random_state=config["seed"]
    )
    return np.asarray(flags).astype(int)


# --------------------------------------------------------------------------
# Choosing the final variant
# --------------------------------------------------------------------------
def choose_variant(validation_worst_fnr_gaps, config):
    """Pick the variant to deploy by a written rule and return (name, reason).

    Only the variants listed as deployable in config.yaml are candidates, in
    order of increasing governance cost: the baseline needs nothing extra and
    dropping the sensitive columns costs predictive signal. Rule: take the
    first candidate whose worst validation FNR gap meets the target. If none
    does, take the one with the smallest worst gap (a tie goes to the earlier
    one) and record the missed target as a residual risk.

    The threshold optimizer is compared but never chosen here, because it
    treats groups differently on purpose; adopting it is a human decision.
    """
    settings = config["fairness"]
    target = settings["fnr_gap_target"]
    candidates = [name for name in settings["deployable_variants"] if name in validation_worst_fnr_gaps]

    for name in candidates:
        if validation_worst_fnr_gaps[name] <= target:
            reason = (
                f"'{name}' is the first deployable variant whose worst validation "
                f"FNR gap ({validation_worst_fnr_gaps[name]:.3f}) meets the {target} target."
            )
            return name, reason

    best = min(candidates, key=lambda name: validation_worst_fnr_gaps[name])
    reason = (
        f"No deployable variant meets the {target} FNR gap target on validation. "
        f"'{best}' has the smallest worst gap ({validation_worst_fnr_gaps[best]:.3f}); "
        f"the missed target is recorded as a residual risk."
    )
    return best, reason


# --------------------------------------------------------------------------
# Figures
# --------------------------------------------------------------------------
def plot_fnr_by_group(tables_by_variant, model_key, path):
    """False negative rate of each judged group, for every variant.

    `tables_by_variant` is {variant name: long audit table}. One row per
    group; one marker per variant, so "before" (baseline) and "after"
    (the two mitigations) can be compared directly.
    """
    reporting.apply_figure_style()
    baseline = tables_by_variant[BASELINE]
    rows = baseline[baseline["judged"] & baseline["false_negative_rate"].notna()]
    labels = [f"{row.attribute}: {row.group}" for row in rows.itertuples()]
    positions = np.arange(len(labels))[::-1]

    figure, axis = plt.subplots(figsize=(reporting.PAGE_WIDTH_IN, 0.24 * len(labels) + 1.0))
    for variant, table in tables_by_variant.items():
        lookup = table.set_index(["attribute", "group"])["false_negative_rate"]
        values = [lookup.get((row.attribute, row.group), np.nan) for row in rows.itertuples()]
        axis.scatter(
            values,
            positions,
            marker=VARIANT_MARKERS[variant],
            s=22,
            color=VARIANT_COLOURS[variant],
            edgecolors="white",
            linewidths=0.6,
            label=VARIANT_LABELS[variant],
            zorder=3,
        )
    axis.set_yticks(positions, labels)
    axis.set_xlim(0, max(0.6, axis.get_xlim()[1]))
    axis.set_xlabel("False negative rate (share of the group's dropouts not flagged)")
    axis.set_title(f"Missed at-risk students by group, Model {model_key} (test split)", loc="left")
    axis.legend(loc="lower right")
    figure.tight_layout()
    reporting.save_figure(figure, path)


def plot_tradeoff(tradeoff, target, path):
    """Performance against fairness: recall vs. worst FNR gap, per variant."""
    reporting.apply_figure_style()
    figure, axis = plt.subplots(figsize=(reporting.COLUMN_WIDTH_IN, 3.2))
    axis.axvline(target, color=COLOURS["muted"], linewidth=0.8, linestyle=":")
    axis.text(target, 1.0, " gap target", color=COLOURS["muted"], fontsize=7, va="top",
              transform=axis.get_xaxis_transform())

    for row in tradeoff.itertuples():
        axis.scatter(
            row.worst_fnr_gap,
            row.recall,
            marker=VARIANT_MARKERS[row.variant],
            s=30,
            color=COLOURS[row.model],
            edgecolors="white",
            linewidths=0.6,
            zorder=3,
        )
        axis.annotate(
            f"{row.model}: {VARIANT_LABELS[row.variant]}",
            (row.worst_fnr_gap, row.recall),
            textcoords="offset points",
            xytext=(5, 3),
            fontsize=6.5,
        )
    axis.set_xlabel("Worst false negative rate gap across attributes")
    axis.set_ylabel("Recall (share of dropouts flagged)")
    axis.set_title("Performance against fairness (test split)", loc="left")
    axis.margins(x=0.25, y=0.2)
    figure.tight_layout()
    reporting.save_figure(figure, path)
