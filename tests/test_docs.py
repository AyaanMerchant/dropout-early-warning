"""Tests that keep the documents honest.

Every file a document points to must exist, every test it names must exist,
no placeholder may be left unfilled, and the wording rule from the brief
("aligned with", never a claim of conformity) is checked.
"""

import re

import pytest

from src.config import REPO_ROOT

REQUIRED_DOCUMENTS = [
    "README.md",
    "governance/framework_mapping.md",
    "governance/risk_register.md",
    "governance/risk_register.csv",
    "governance/model_card.md",
    "governance/datasheet.md",
    "governance/human_oversight_policy.md",
    "governance/incident_response.md",
    "governance/change_log.md",
    "docs/CODE_WALKTHROUGH.md",
    "docs/VIVA_QA.md",
    "docs/REPORT_FACTS.md",
    "docs/DEMO_CHECKLIST.md",
]
PATH_PATTERN = re.compile(
    r"\b((?:src|tests|app|governance|reports|docs|templates)/[\w./-]+\.(?:py|md|csv|json|png)"
    r"|config\.yaml|run_all\.py|requirements\.txt|README\.md)"
)
TEST_PATTERN = re.compile(r"(tests/test_\w+\.py)::(test_\w+)")
FORBIDDEN_CLAIMS = re.compile(r"compliant with|compliance with|certified", re.IGNORECASE)
NEGATIONS = ("not ", "never", "no claim", "nor ")


@pytest.fixture(scope="module")
def documents(built_artifacts):
    return {
        name: (REPO_ROOT / name).read_text(encoding="utf-8")
        for name in REQUIRED_DOCUMENTS
        if (REPO_ROOT / name).exists()
    }


def test_every_required_document_exists(documents):
    assert sorted(documents) == sorted(REQUIRED_DOCUMENTS)


def test_no_placeholder_is_left_unfilled(documents):
    for name, text in documents.items():
        assert "{{" not in text and "}}" not in text, name


def test_every_file_a_document_points_to_exists(documents):
    missing = []
    for name, text in documents.items():
        for path in set(PATH_PATTERN.findall(text)):
            if not (REPO_ROOT / path).exists():
                missing.append(f"{name} -> {path}")
    assert missing == []


def test_every_test_a_document_names_exists(documents):
    missing = []
    for name, text in documents.items():
        for test_file, test_name in set(TEST_PATTERN.findall(text)):
            source = (REPO_ROOT / test_file).read_text(encoding="utf-8")
            if f"def {test_name}(" not in source:
                missing.append(f"{name} -> {test_file}::{test_name}")
    assert missing == []


def test_no_document_claims_conformity_or_certification(documents):
    """The brief's rule: say "aligned with", never claim to be compliant or certified."""
    offending = []
    for name, text in documents.items():
        for line in text.splitlines():
            if FORBIDDEN_CLAIMS.search(line) and not any(word in line.lower() for word in NEGATIONS):
                offending.append(f"{name}: {line.strip()}")
    assert offending == []


def test_owners_and_approvers_in_the_change_log_are_roles(documents, config):
    roles = set(config["roles"]["advising"]) | set(config["roles"]["accountable"])
    rows = [
        line for line in documents["governance/change_log.md"].splitlines()
        if line.startswith("| 20")
    ]
    assert rows, "the change log has no dated entries"
    for row in rows:
        approver = [cell.strip() for cell in row.strip("|").split("|")][4]
        assert approver in roles, row


def test_open_items_are_marked_as_placeholders_not_invented(documents):
    """Every item that is still open is a marked placeholder.

    An item leaves the list when the student supplies it (the repository link
    did), so this checks how the remaining items are marked, not how many
    there are.
    """
    readme = documents["README.md"]
    if "## Open items" not in readme:
        return  # every item has been supplied
    section = readme.split("## Open items")[1].split("\n## ")[0]
    open_items = [line for line in section.splitlines() if line.startswith("- ")]
    markers = ("- [TO BE SUPPLIED BY THE STUDENT]", "- [TO BE CONFIRMED BY THE STUDENT]")
    for item in open_items:
        assert item.startswith(markers), item
