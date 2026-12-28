# Role in the governance design: config.yaml is the single, reviewable place
# for feature lists, thresholds and the kill switch. This module is the only
# code that reads or changes that file, so every setting has one source.

import re
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO_ROOT / "config.yaml"


def load_config(path=CONFIG_PATH):
    """Read config.yaml into a dictionary.

    The file is read fresh on every call so that a change to the kill switch
    takes effect the next time the app refreshes, without a restart.
    """
    with open(path, "r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def format_yaml_value(value):
    """Write a Python value the way it should appear in config.yaml."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def set_config_value(key, value, path=CONFIG_PATH):
    """Change the value on the one line that starts with `key:`.

    Why not just dump the whole dictionary back with PyYAML? That would delete
    every comment, and the comments explain the governance reason for each
    setting. So we replace one line and leave the rest of the file untouched.
    The key must appear exactly once, otherwise we refuse to guess.
    """
    text = Path(path).read_text(encoding="utf-8")
    pattern = re.compile(
        rf"^(?P<start>\s*{re.escape(key)}:\s*)(?P<value>[^#\n]*?)(?P<end>\s*(#.*)?)$",
        flags=re.MULTILINE,
    )
    matches = pattern.findall(text)
    if len(matches) != 1:
        raise KeyError(
            f"Expected exactly one '{key}:' line in {path}, found {len(matches)}."
        )
    new_value = format_yaml_value(value)
    new_text = pattern.sub(
        lambda match: match.group("start") + new_value + match.group("end"), text
    )
    # Same line endings on every platform, like every file run_all.py writes,
    # so Git does not report an unchanged file as modified (see .gitattributes).
    Path(path).write_text(new_text, encoding="utf-8", newline="\n")
