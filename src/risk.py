# Role in the governance design: the risk register is the project's list of
# what can go wrong, how serious it is before and after the controls, and
# which role owns it. This module keeps the scoring rule in code. A person
# proposes a likelihood and an impact for each risk; the score, and whether
# that score is accepted, is then computed the same way every time and can
# be tested. The register's source is templates/governance/risk_register.csv.

import io

import pandas as pd

from src import reporting

ACCEPTED = "accepted"
SIGN_OFF = "needs owner sign-off and monitoring"
NOT_ACCEPTABLE = "not acceptable without further controls"

LOWEST, HIGHEST = 1, 5  # likelihood and impact are both scored 1 to 5

INPUT_COLUMNS = [
    "id",
    "risk_event",
    "cause",
    "controls",
    "controls_status",
    "owner_role",
    "inherent_likelihood",
    "inherent_impact",
    "inherent_rationale",
    "residual_likelihood",
    "residual_impact",
    "residual_rationale",
    "evidence",
    "scores_status",
]
OUTPUT_COLUMNS = [
    "id",
    "risk_event",
    "cause",
    "controls",
    "controls_status",
    "owner_role",
    "inherent_likelihood",
    "inherent_impact",
    "inherent_score",
    "inherent_rationale",
    "residual_likelihood",
    "residual_impact",
    "residual_score",
    "residual_status",
    "residual_rationale",
    "evidence",
    "scores_status",
]


def risk_score(likelihood, impact):
    """Likelihood (1-5) times impact (1-5), so a score from 1 to 25."""
    for name, value in (("likelihood", likelihood), ("impact", impact)):
        if int(value) != value or not LOWEST <= value <= HIGHEST:
            raise ValueError(f"{name} must be a whole number from {LOWEST} to {HIGHEST}, got {value}.")
    return int(likelihood) * int(impact)


def acceptance_band(score, config):
    """Say what a residual score means under the project's acceptance rule."""
    limits = config["risk_register"]
    if score <= limits["accept_max_score"]:
        return ACCEPTED
    if score <= limits["sign_off_max_score"]:
        return SIGN_OFF
    return NOT_ACCEPTABLE


def known_roles(config):
    """Every role named in config.yaml. Owners must be roles, never people."""
    roles = config["roles"]
    return set(roles["advising"]) | set(roles["accountable"])


def check_register(register, config):
    """Fail loudly if the register breaks one of its own rules."""
    missing = [column for column in INPUT_COLUMNS if column not in register.columns]
    if missing:
        raise ValueError(f"Risk register is missing column(s): {missing}")
    if register["id"].duplicated().any():
        raise ValueError("Risk register has a repeated risk ID.")
    unknown_owners = set(register["owner_role"]) - known_roles(config)
    if unknown_owners:
        raise ValueError(f"Risk owners must be roles from config.yaml, got: {sorted(unknown_owners)}")
    empty = register[INPUT_COLUMNS].isna().any(axis=1)
    if empty.any():
        raise ValueError(f"Risk register has an empty cell in: {list(register.loc[empty, 'id'])}")


def build_register(template_path, metrics, config):
    """Read the register source, fill in measured numbers and compute scores.

    The source file holds {{ placeholders }} wherever a rationale quotes a
    result, so the evidence in the register always matches metrics.json.
    """
    text = reporting.render_template(template_path.read_text(encoding="utf-8"), metrics)
    register = pd.read_csv(io.StringIO(text))
    check_register(register, config)

    register["inherent_score"] = [
        risk_score(row.inherent_likelihood, row.inherent_impact) for row in register.itertuples()
    ]
    register["residual_score"] = [
        risk_score(row.residual_likelihood, row.residual_impact) for row in register.itertuples()
    ]
    worse = register[register["residual_score"] > register["inherent_score"]]
    if not worse.empty:
        raise ValueError(f"Residual score is above the inherent score for: {list(worse['id'])}")
    register["residual_status"] = [acceptance_band(score, config) for score in register["residual_score"]]
    return register[OUTPUT_COLUMNS]


def register_facts(register):
    """The scores per risk, for metrics.json and the documents that quote them."""
    facts = {}
    for row in register.itertuples():
        facts[row.id] = {
            "risk_event": row.risk_event,
            "owner_role": row.owner_role,
            "inherent_likelihood": int(row.inherent_likelihood),
            "inherent_impact": int(row.inherent_impact),
            "inherent_score": int(row.inherent_score),
            "residual_likelihood": int(row.residual_likelihood),
            "residual_impact": int(row.residual_impact),
            "residual_score": int(row.residual_score),
            "residual_status": row.residual_status,
            "scores_status": row.scores_status,
        }
    return facts


def register_to_markdown(register, config):
    """Write the register as a readable document: a summary table, then one section per risk."""
    limits = config["risk_register"]
    lines = [
        "<!-- GENERATED FILE. Edit templates/governance/risk_register.csv and run "
        "`python run_all.py --docs-only`. -->",
        "# Risk register",
        "",
        f"**Method.** Likelihood ({LOWEST} to {HIGHEST}) times impact ({LOWEST} to {HIGHEST}) "
        f"gives a score of {LOWEST * LOWEST} to {HIGHEST * HIGHEST}. A residual score of "
        f"{limits['accept_max_score']} or less is accepted; above that and up to "
        f"{limits['sign_off_max_score']} needs owner sign-off and monitoring; anything higher is "
        "not acceptable without further controls. *Inherent* means before the controls, "
        "*residual* means with the controls that exist in this prototype.",
        "",
        "**Status of the scores.** Every likelihood and impact below is a *proposed* judgment "
        "with a one-line rationale. The scores and the acceptance labels are computed from them "
        "by `src/risk.py`. The numbers quoted in the rationales come from `reports/metrics.json`. "
        "Owners are roles, not people.",
        "",
        "| ID | Risk event | Owner role | Inherent (L x I) | Residual (L x I) | Residual status |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in register.itertuples():
        lines.append(
            f"| {row.id} | {row.risk_event} | {row.owner_role} | "
            f"{row.inherent_likelihood} x {row.inherent_impact} = {row.inherent_score} | "
            f"{row.residual_likelihood} x {row.residual_impact} = {row.residual_score} | "
            f"{row.residual_status} |"
        )
    for row in register.itertuples():
        lines += [
            "",
            f"## {row.id}. {row.risk_event}",
            "",
            f"- **Cause:** {row.cause}",
            f"- **Owner role:** {row.owner_role}",
            f"- **Controls:** {row.controls}",
            f"- **Which controls exist:** {row.controls_status}",
            f"- **Inherent score:** {row.inherent_likelihood} x {row.inherent_impact} = "
            f"{row.inherent_score}. {row.inherent_rationale}",
            f"- **Residual score:** {row.residual_likelihood} x {row.residual_impact} = "
            f"{row.residual_score} ({row.residual_status}). {row.residual_rationale}",
            f"- **Evidence:** {row.evidence}",
            f"- **Scores:** {row.scores_status}",
        ]
    return "\n".join(lines) + "\n"


def write_register(register, config, governance_dir):
    """Write governance/risk_register.csv and governance/risk_register.md."""
    governance_dir.mkdir(parents=True, exist_ok=True)
    register.to_csv(governance_dir / "risk_register.csv", index=False, lineterminator="\n")
    (governance_dir / "risk_register.md").write_text(
        register_to_markdown(register, config), encoding="utf-8", newline="\n"
    )
