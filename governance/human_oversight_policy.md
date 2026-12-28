<!-- GENERATED FILE. Edit templates/governance/human_oversight_policy.md and run `python run_all.py --docs-only`; numbers come from reports/metrics.json. -->
# Human oversight policy

**Purpose.** The model gives a risk score and a suggested tier. It never acts
on a student. This policy says who decides what, how an advisor disagrees
with the model, and how to keep the human decision a real one.

**Status.** The rules marked *done* are enforced by the prototype's code and
tests. The rules marked *proposed* describe how an institution would run the
tool and are not built.

## 1. Decision rights

| Step | Who decides | How the prototype enforces it | Status |
| --- | --- | --- | --- |
| Compute risk score and tier | Automated | Logged with model version and input hash (`src/scoring.py`, `src/audit.py`) | done |
| List top reasons for the score | Automated | An explanation, not a decision (`src/explain.py`) | done |
| Place a student in the review queue | Automated | High tier and uncertain cases only (`src/tiering.py`) | done |
| Offer support, take no action, or escalate | Advisor | Decision form on the Student detail page (`app/app.py`) | done |
| Change thresholds or retrain | Model owner with sign-off | Thresholds are written by `run_all.py` and logged; recorded in `governance/change_log.md` | done for logging; sign-off is proposed |
| Switch the model off | Any accountable role | Kill switch (`config.yaml`, sidebar of the app) | done |
| Switch the model back on | Model owner, Academic leadership | The app refuses other roles | done |

Roles that may open an individual student's score: Academic advisor, Advising lead.
Accountable roles: Advising lead, Head of student affairs, Academic leadership, Model owner, Data protection lead, System administrator.

The prototype has **no real authentication**: a reviewer picks a role from a
dropdown. The role limits therefore show the intended control. In a real
system they would sit behind a login (proposed).

## 2. What the advisor sees, and what it means

- A **risk score** between 0 and 1. It is a score, not a chance of dropout.
- A **suggested tier**: Low, Medium or High.
- An **uncertainty flag** when the score is within 0.05 of the High threshold. A student just above the line and a student just below it are nearly the same case.
- The **five reasons** that moved the score most, in plain language, with direction.
- A notice when a reason is a **sensitive attribute**. It is shown so the explanation is honest. It must not be the basis for the decision.

## 3. The override rule

- The advisor chooses one of: **offer support**, **no action**, **escalate**.
- "No action" on a High-tier student is an **override** of the model and needs a written reason.
- An override without a reason is rejected twice: by the form, and by a rule inside the database (`tests/test_audit.py::test_database_itself_rejects_an_override_without_a_reason`).
- Offering support to a Low- or Medium-tier student is always allowed and needs no justification. The model must never be a reason to withhold help.
- Every decision is stored with the time, the model version, the score, the tier, the reasons, the reviewer's role and the reason given. Records cannot be changed or deleted.

## 4. Escalation path

1. The advisor chooses **escalate** when the case needs more than an offer of support, or when the score looks wrong.
2. The escalation is recorded in the audit log with the advisor's reason (*done*).
3. The **Advising lead** reviews escalated cases and decides the next step (*proposed*: the prototype sends no notification).
4. A suspected misuse, a suspected error in the model, or a complaint from a student goes to the **Head of student affairs** and follows `governance/incident_response.md` (*proposed*).

## 5. Guidance for reviewers: avoiding automation bias

Automation bias is the habit of agreeing with a system because it looks
confident. An advisor who always agrees adds no oversight.

1. **Form your own view first.** Before reading the tier, ask what you would do for this student with what you already know.
2. **Treat the tier as one input.** It is a pattern from past students at another institution, not a fact about this student.
3. **Read the reasons, not only the tier.** If the reasons do not fit what you know about the student, say so in your decision.
4. **Slow down on uncertain cases.** The flag means the model cannot separate this student from one on the other side of the line.
5. **Never decide because of a sensitive attribute**, even when it is listed as a reason.
6. **A score is never grounds for anything punitive.** The only permitted action is a voluntary offer of support.
7. **Disagreeing is expected.** A written reason for an override is a record of your judgment, not a charge against you.

**Known weakness of this design.** A reason is mandatory only when the
advisor disagrees with a High flag, which makes agreeing the easier path.
The override rate on the Audit log page makes this visible: a rate near zero
may mean every flag is being accepted. *Proposed:* the Advising lead reviews
the override rate each term, and the form asks for a short reason on every
High-tier decision.

## 6. What the system must never be used for

Admission decisions, Scholarship or fee decisions, Disciplinary action, Ranking students, Sharing scores with anyone outside the advising role.

Anyone who sees such a use reports it to the Head of student affairs
(risk R2).

## 7. Review of this policy

*Proposed:* the Head of student affairs and the Model owner review this
policy and the risk register once a term, and after every incident. Each
change is recorded in `governance/change_log.md`.
