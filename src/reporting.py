# Role in the governance design: every number in the repository must be
# traceable to a file. This module writes reports/metrics.json (the single
# source of truth), saves figures and tables, and fills the numbers into the
# README, the model card and the fact sheets from that one file - so no result
# is ever typed by hand.

import json
import platform
import re
import subprocess
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # draw to files; no window needed
import matplotlib.pyplot as plt  # noqa: E402

from src.config import REPO_ROOT  # noqa: E402

# IEEE two-column page: one column is 3.5 in wide, the full page 7.16 in.
COLUMN_WIDTH_IN = 3.5
PAGE_WIDTH_IN = 7.16
FIGURE_DPI = 300

# One fixed colour per thing, so a colour always means the same in every
# figure. Colours are a colour-blind-checked set; line styles and labels
# repeat the meaning for black-and-white printing.
COLOURS = {
    "A": "#257de0",  # blue
    "B": "#f47230",  # orange
    "third": "#00b894",  # aqua
    "text": "#191919",
    "muted": "#666666",
    "grid": "#e7e7e7",
    "axis": "#c2c2c2",
    "warning": "#fbb315",
    "alert": "#dc3c3d",
    "ok": "#0aac23",
}
LINE_STYLES = {"A": "-", "B": "--"}

PACKAGES_TO_RECORD = [
    "pandas",
    "numpy",
    "scikit-learn",
    "fairlearn",
    "shap",
    "streamlit",
    "matplotlib",
    "ucimlrepo",
    "PyYAML",
    "pytest",
]


# --------------------------------------------------------------------------
# Figures
# --------------------------------------------------------------------------
def apply_figure_style():
    """Set one quiet, print-friendly style for every figure."""
    plt.rcParams.update(
        {
            "font.size": 8,
            "axes.titlesize": 8,
            "axes.labelsize": 8,
            "xtick.labelsize": 7,
            "ytick.labelsize": 7,
            "legend.fontsize": 7,
            "text.color": COLOURS["text"],
            "axes.labelcolor": COLOURS["muted"],
            "xtick.color": COLOURS["muted"],
            "ytick.color": COLOURS["muted"],
            "axes.edgecolor": COLOURS["axis"],
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.color": COLOURS["grid"],
            "grid.linewidth": 0.5,
            "axes.axisbelow": True,
            "lines.linewidth": 1.5,
            "legend.frameon": False,
            "figure.dpi": 100,
            "savefig.dpi": FIGURE_DPI,
            "savefig.bbox": "tight",
        }
    )


def save_figure(figure, path):
    """Save a figure as a 300 dpi PNG and close it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=FIGURE_DPI, facecolor="white")
    plt.close(figure)


def plot_architecture(path):
    """Draw the system architecture: the pipeline, its controls and oversight."""
    from matplotlib.patches import FancyBboxPatch

    apply_figure_style()
    figure, axis = plt.subplots(figsize=(PAGE_WIDTH_IN, 3.4))
    axis.set_xlim(0, 102)
    axis.set_ylim(0, 50)
    axis.axis("off")

    automated_fill, human_fill = "#cce3fd", "#fde3d3"
    steps = [
        ("Public dataset", "UCI id 697,\nno real students", automated_fill),
        ("Data gate", "schema check,\nfixed seeded splits", automated_fill),
        ("Models A and B", "risk score,\ncalibrated", automated_fill),
        ("Tiering", "Low / Medium / High,\nuncertainty band", automated_fill),
        ("Advisor review", "a person decides\nand gives a reason", human_fill),
    ]
    controls = [
        "Datasheet,\ndata minimisation",
        "Leakage tests,\nfeature lists in config",
        "Fairness audit,\nmodel card",
        "Reasons in plain words,\nkill switch",
        "Override needs reason,\nappend-only audit log",
    ]
    width, gap, left = 17.0, 3.5, 1.0

    def box(x, y, height, fill, edge):
        axis.add_patch(
            FancyBboxPatch((x, y), width, height, boxstyle="round,pad=0.2,rounding_size=1.2",
                           facecolor=fill, edgecolor=edge, linewidth=0.8)
        )

    for position, (title, detail, fill) in enumerate(steps):
        x = left + position * (width + gap)
        box(x, 31, 13, fill, COLOURS["axis"])
        axis.text(x + width / 2, 40.3, title, ha="center", va="center", fontsize=7.5, fontweight="bold")
        axis.text(x + width / 2, 35.0, detail, ha="center", va="center", fontsize=6.0)
        if position < len(steps) - 1:
            axis.annotate("", xy=(x + width + gap - 0.3, 37.5), xytext=(x + width + 0.3, 37.5),
                          arrowprops={"arrowstyle": "->", "color": COLOURS["muted"], "linewidth": 0.9})
        box(x, 16, 9, "white", COLOURS["axis"])
        axis.text(x + width / 2, 20.5, controls[position], ha="center", va="center",
                  fontsize=6.0, color=COLOURS["muted"])
        axis.plot([x + width / 2, x + width / 2], [25.4, 30.6], color=COLOURS["axis"],
                  linewidth=0.8, linestyle=":")

    axis.text(left, 47.5, "Automated steps (blue) end at a score and a suggested tier; "
              "every action on a student is taken by a person (orange).", fontsize=6.8)
    axis.text(left + width / 2 + 1.0, 27.6, "control on each step", fontsize=6.0,
              color=COLOURS["muted"])

    full_width = len(steps) * width + (len(steps) - 1) * gap
    for y, text in (
        (8.0, "Monitoring on every new batch: feature drift (PSI) and fairness gaps  ->  "
              "alert  ->  incident response, kill switch"),
        (1.0, "Governance: risk register, framework mapping (NIST AI RMF, EU AI Act, "
              "ISO/IEC 42001), oversight policy, change log"),
    ):
        axis.add_patch(
            FancyBboxPatch((left, y), full_width, 4.6, boxstyle="round,pad=0.2,rounding_size=1.2",
                           facecolor="#f4f4f4", edgecolor=COLOURS["axis"], linewidth=0.8)
        )
        axis.text(left + full_width / 2, y + 2.3, text, ha="center", va="center", fontsize=6.5)

    save_figure(figure, path)


# --------------------------------------------------------------------------
# Tables
# --------------------------------------------------------------------------
def format_cell(value, digits=3):
    """Format one table cell: floats to a fixed number of decimals."""
    if isinstance(value, float):
        if value != value:  # NaN is the only value not equal to itself
            return "n/a"
        return f"{value:.{digits}f}"
    return str(value)


def frame_to_markdown(frame, digits=3):
    """Turn a DataFrame into a Markdown table (no extra library needed)."""
    header = "| " + " | ".join(str(column) for column in frame.columns) + " |"
    divider = "| " + " | ".join("---" for _ in frame.columns) + " |"
    lines = [header, divider]
    for _, row in frame.iterrows():
        cells = [format_cell(value, digits).replace("|", "/") for value in row.tolist()]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def write_table(frame, folder, name, digits=3):
    """Save a table as both CSV (for analysis) and Markdown (for reading)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    frame.to_csv(folder / f"{name}.csv", index=False, encoding="utf-8", lineterminator="\n")
    markdown = frame_to_markdown(frame, digits)
    (folder / f"{name}.md").write_text(markdown + "\n", encoding="utf-8", newline="\n")


# --------------------------------------------------------------------------
# metrics.json
# --------------------------------------------------------------------------
def git_commit_hash():
    """Return the current Git commit hash, or 'unknown' outside a repository."""
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        return completed.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def environment_info(config):
    """Record what produced the numbers: versions, seed, commit and time.

    `timestamp_utc` and `git_commit` are the only two values allowed to differ
    between two runs with the same seed (see tests/test_reproducibility.py).
    """
    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git_commit": git_commit_hash(),
        "seed": config["seed"],
        "model_version": config["model_version"],
        "python_version": platform.python_version(),
        "package_versions": {name: metadata.version(name) for name in PACKAGES_TO_RECORD},
    }


def write_metrics(metrics, path):
    """Write the metrics dictionary as readable, sorted JSON."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(metrics, indent=2, sort_keys=True)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


def load_metrics(path):
    """Read reports/metrics.json."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


# --------------------------------------------------------------------------
# Templates: documents whose numbers are filled in from metrics.json
# --------------------------------------------------------------------------
PLACEHOLDER = re.compile(r"\{\{\s*([^}|]+?)\s*(?:\|\s*([^}]+?)\s*)?\}\}")
INCLUDE = re.compile(r"\{\{\s*include\s+([^}]+?)\s*\}\}")
GENERATED_NOTE = (
    "<!-- GENERATED FILE. Edit templates/{name} and run `python run_all.py --docs-only`; "
    "numbers come from reports/metrics.json. -->\n"
)


def look_up(metrics, dotted_path):
    """Follow a path such as 'models.B.test.roc_auc' into the metrics dict."""
    value = metrics
    for part in dotted_path.split("."):
        if not isinstance(value, dict) or part not in value:
            raise KeyError(f"Template asks for '{dotted_path}', which is not in the metrics.")
        value = value[part]
    return value


def format_value(value, number_format):
    """Turn one value from the metrics into the text a document shows."""
    if number_format == "range":  # a confidence interval stored as [low, high]
        return f"{value[0]:.3f} to {value[1]:.3f}"
    if number_format:
        return format(value, number_format)
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:.3f}"
    if isinstance(value, list):
        return ", ".join(str(item) for item in value) if value else "none"
    return str(value)


def render_template(text, metrics, root=None):
    """Replace every {{ path }} or {{ path | format }} with the real value.

    A missing value raises an error instead of leaving a gap, so a document
    can never quietly show a blank or a stale number. With `root` given,
    {{ include some/file.md }} is replaced by that generated file's text.
    """

    def include(match):
        return (Path(root) / match.group(1)).read_text(encoding="utf-8").strip()

    def replace(match):
        return format_value(look_up(metrics, match.group(1)), match.group(2))

    if root is not None:
        text = INCLUDE.sub(include, text)
    return PLACEHOLDER.sub(replace, text)


def render_all_templates(metrics, output_root, templates_dir=REPO_ROOT / "templates"):
    """Fill every file under templates/ and write it to the same relative path."""
    written = []
    for template_path in sorted(Path(templates_dir).rglob("*.md")):
        relative = template_path.relative_to(templates_dir)
        body = render_template(template_path.read_text(encoding="utf-8"), metrics, output_root)
        note = GENERATED_NOTE.format(name=relative.as_posix())
        target = Path(output_root) / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(note + body, encoding="utf-8", newline="\n")
        written.append(relative.as_posix())
    return written
