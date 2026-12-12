"""Prompt files (`<name>.md`) and a minimal `{{placeholder}}` renderer."""

from __future__ import annotations

import re
from pathlib import Path

PROMPT_DIR = Path(__file__).resolve().parent

_PLACEHOLDER = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")


def load_prompt(name: str) -> str:
    """Return the text of `prompts/<name>.md` (UTF-8)."""
    path = PROMPT_DIR / f"{name}.md"
    if not path.is_file():
        raise FileNotFoundError(f"Prompt-Datei fehlt: {path.name}")
    return path.read_text(encoding="utf-8").strip() + "\n"


def render_prompt(name: str, **values: object) -> str:
    """Fill every `{{key}}` of the prompt; missing or unused values raise KeyError."""
    template = load_prompt(name)
    wanted = set(_PLACEHOLDER.findall(template))
    missing = wanted - values.keys()
    unused = values.keys() - wanted
    if missing or unused:
        raise KeyError(
            f"Prompt {name}: fehlende Werte {sorted(missing)}, unbekannte Werte {sorted(unused)}"
        )
    return _PLACEHOLDER.sub(lambda match: str(values[match.group(1)]), template)
