# Role in the governance design: this module is the post-deployment control
# (risk R7). A model trained on one cohort can quietly go stale when the next
# cohort looks different. The population stability index (PSI) compares each
# feature in a new batch with the training data and raises a warning or an
# alert. The bands are a common rule of thumb, not a statistical test: they
# depend on sample size and on how the bins are drawn, and the report says so.

import numpy as np
import pandas as pd

from src import reporting
from src.reporting import COLOURS, plt

STABLE = "stable"
WARNING = "warning"
ALERT = "alert"
OTHER = "other"
SHARE_FLOOR = 1e-4  # a bin with no rows would make the formula divide by zero


# --------------------------------------------------------------------------
# Bins fixed from the training data
# --------------------------------------------------------------------------
def is_treated_as_categories(column, train_values, config):
    """Category codes and yes/no columns get one bin per value; the rest are numeric."""
    if column in config["categorical_code_columns"]:
        return True
    return train_values.nunique() <= 2


def build_reference(train, columns, config):
    """Fix the bins and the expected share per bin, using training data only.

    Fixing the bins once means every later batch is measured with the same
    ruler. Numeric columns use training quantiles as bin edges; category
    columns use the categories that are common in training, plus "other".
    """
    reference = {}
    for column in columns:
        values = train[column]
        if is_treated_as_categories(column, values, config):
            counts = values.value_counts()
            common = sorted(counts.index[counts >= config["rare_category_min_count"]].tolist())
            reference[column] = {"kind": "categories", "categories": common}
        else:
            quantiles = np.linspace(0, 1, config["monitoring"]["n_bins"] + 1)[1:-1]
            edges = np.unique(np.quantile(values, quantiles))
            reference[column] = {"kind": "numeric", "edges": edges.tolist()}
        reference[column]["expected"] = bin_shares(values, reference[column])
    return reference


def bin_shares(values, bins):
    """Share of `values` that falls into each fixed bin."""
    values = np.asarray(values)
    if bins["kind"] == "categories":
        shares = [float(np.mean(values == category)) for category in bins["categories"]]
        shares.append(float(1.0 - sum(shares)))  # everything else is "other"
        return shares
    bin_of_each_value = np.digitize(values, bins["edges"], right=True)
    counts = np.bincount(bin_of_each_value, minlength=len(bins["edges"]) + 1)
    return (counts / len(values)).tolist()


# --------------------------------------------------------------------------
# Population stability index
# --------------------------------------------------------------------------
def population_stability_index(expected_shares, actual_shares):
    """PSI = sum over bins of (actual - expected) * ln(actual / expected).

    It is 0 when the two distributions match and grows as they move apart.
    Empty bins are given a tiny share so the logarithm is defined.
    """
    expected = np.maximum(np.asarray(expected_shares, dtype=float), SHARE_FLOOR)
    actual = np.maximum(np.asarray(actual_shares, dtype=float), SHARE_FLOOR)
    return float(np.sum((actual - expected) * np.log(actual / expected)))


def status_for(psi_value, config):
    """Map a PSI value to stable / warning / alert using the configured bands."""
    settings = config["monitoring"]
    if psi_value > settings["psi_alert"]:
        return ALERT
    if psi_value >= settings["psi_warning"]:
        return WARNING
    return STABLE


def psi_table(reference, batch, config):
    """PSI and status for every monitored column, largest shift first."""
    rows = []
    for column, bins in reference.items():
        actual = bin_shares(batch[column], bins)
        value = population_stability_index(bins["expected"], actual)
        rows.append({"column": column, "psi": value, "status": status_for(value, config)})
    table = pd.DataFrame(rows)
    return table.sort_values("psi", ascending=False, kind="stable").reset_index(drop=True)


def summarise(table):
    """Counts and names that go into metrics.json and the monitoring report."""
    return {
        "columns_monitored": int(len(table)),
        "alerts": int((table["status"] == ALERT).sum()),
        "warnings": int((table["status"] == WARNING).sum()),
        "max_psi": float(table["psi"].max()),
        "alert_columns": table.loc[table["status"] == ALERT, "column"].tolist(),
        "warning_columns": table.loc[table["status"] == WARNING, "column"].tolist(),
    }


# --------------------------------------------------------------------------
# The deliberately shifted demo batch
# --------------------------------------------------------------------------
def make_shifted_batch(batch, config):
    """Return a copy of `batch` with a known, documented shift applied.

    This imitates a future cohort that is older, enrols in a worse job
    market, and falls behind on fees more often. It exists only to show the
    alert firing; the shift sizes are in config.yaml.
    """
    settings = config["monitoring"]["shifted_batch"]
    generator = np.random.default_rng(config["seed"])
    shifted = batch.copy()

    shifted["Age at enrollment"] = shifted["Age at enrollment"] + settings["age_years_added"]
    shifted["Unemployment rate"] = (
        shifted["Unemployment rate"] + settings["unemployment_points_added"]
    )
    now_overdue = generator.random(len(shifted)) < settings["share_fees_set_to_overdue"]
    shifted.loc[now_overdue, "Tuition fees up to date"] = 0
    return shifted


# --------------------------------------------------------------------------
# Report and figure
# --------------------------------------------------------------------------
def fairness_lines(gaps, target):
    """One line per attribute comparing its FNR gap with the project target."""
    lines = []
    for attribute, values in gaps.items():
        fnr_gap = values["fnr_gap"]
        if fnr_gap is None:
            lines.append(f"- {attribute}: too few students per group to judge")
        elif fnr_gap > target:
            lines.append(f"- {attribute}: FNR gap {fnr_gap:.3f} - ABOVE the {target} target")
        else:
            lines.append(f"- {attribute}: FNR gap {fnr_gap:.3f} - within the {target} target")
    return lines


def write_monitoring_report(path, batches, config):
    """Write reports/monitoring.md.

    `batches` is a list of dictionaries with keys: name, description,
    psi_table, and fairness_gaps (one entry per model key).
    """
    settings = config["monitoring"]
    target = config["fairness"]["fnr_gap_target"]
    lines = [
        "# Monitoring report",
        "",
        "Generated by `python run_all.py`. Do not edit by hand.",
        "",
        "Each feature of a new batch is compared with the training data using the",
        "population stability index (PSI). Bin edges are fixed from the training data.",
        f"Bands: below {settings['psi_warning']} stable, {settings['psi_warning']} to "
        f"{settings['psi_alert']} warning, above {settings['psi_alert']} alert.",
        "",
        "These bands are a widely used convention, not a statistical test. PSI grows",
        "with the number of bins and shrinks with sample size, so a small batch can",
        "cross a band by chance. An alert means \"a person must look\", not \"the model",
        "is wrong\".",
        "",
    ]
    for batch in batches:
        summary = summarise(batch["psi_table"])
        lines += [
            f"## {batch['name']}",
            "",
            batch["description"],
            "",
            f"- Columns monitored: {summary['columns_monitored']}",
            f"- Alerts: {summary['alerts']}",
            f"- Warnings: {summary['warnings']}",
            "",
        ]
        if summary["alerts"]:
            lines.append("**ALERT - drift detected in:** " + ", ".join(summary["alert_columns"]))
            lines.append("")
            lines.append("Action: follow `governance/incident_response.md`.")
            lines.append("")
        noteworthy = batch["psi_table"][batch["psi_table"]["status"] != STABLE]
        if noteworthy.empty:
            lines.append("No column is outside the stable band.")
        else:
            lines.append(reporting.frame_to_markdown(noteworthy))
        lines.append("")
        for model_key, gaps in batch["fairness_gaps"].items():
            lines.append(f"### Fairness gaps on this batch, Model {model_key}")
            lines.append("")
            lines += fairness_lines(gaps, target)
            lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def plot_psi(table, config, path, how_many=12):
    """Dot plot of the largest PSI values for the shifted batch.

    The axis is logarithmic because a deliberate shift produces values far
    above the bands; on a linear axis the warning and alert lines would
    vanish. Values below the left edge are drawn at the edge.
    """
    reporting.apply_figure_style()
    settings = config["monitoring"]
    left_edge = 0.001
    top = table.head(how_many).iloc[::-1]
    status_colours = {STABLE: COLOURS["muted"], WARNING: COLOURS["warning"], ALERT: COLOURS["alert"]}

    figure, axis = plt.subplots(figsize=(reporting.COLUMN_WIDTH_IN, 3.2))
    axis.scatter(
        np.maximum(top["psi"], left_edge),
        top["column"],
        s=26,
        color=[status_colours[status] for status in top["status"]],
        zorder=3,
    )
    axis.set_xscale("log")
    axis.set_xlim(left_edge, max(10.0, top["psi"].max() * 3))
    axis.axvline(settings["psi_warning"], color=COLOURS["muted"], linewidth=0.8, linestyle=":")
    axis.axvline(settings["psi_alert"], color=COLOURS["muted"], linewidth=0.8, linestyle=":")
    axis.text(settings["psi_warning"], 1.01, "warning ", color=COLOURS["muted"], fontsize=6.5,
              ha="right", transform=axis.get_xaxis_transform())
    axis.text(settings["psi_alert"], 1.01, " alert", color=COLOURS["muted"], fontsize=6.5,
              ha="left", transform=axis.get_xaxis_transform())
    for position, row in enumerate(top.itertuples()):
        if row.status != STABLE:
            axis.annotate(f"{row.status} ({row.psi:.2f})", (row.psi, position),
                          textcoords="offset points", xytext=(-6, 0), ha="right", va="center",
                          fontsize=6.5)
    axis.set_xlabel("Population stability index against training data (log scale)")
    axis.set_title("Drift in the deliberately shifted batch", loc="left", pad=12)
    axis.grid(axis="y", visible=False)
    axis.tick_params(axis="y", labelsize=6.5)
    figure.tight_layout()
    reporting.save_figure(figure, path)
