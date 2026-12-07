"""Generate the user manual's parameter and keyboard-shortcut tables from the code.

Usage::

    python scripts/docs_tables.py [--check]

Replaces the text between the ``<!-- BEGIN GENERATED: <name> -->`` / ``<!-- END GENERATED:
<name> -->`` markers in ``docs/user_manual.md``. Tables: ``parameters`` (one row per editable
field, from ``radtherm.services.parameters.SPECS``, with the ``pwr_reference`` value) and
``shortcuts`` (from ``radtherm.interface.shortcuts.SHORTCUTS``). ``--check`` exits 1 if the
manual is out of date instead of writing it (used by the tests).
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANUAL = ROOT / "docs" / "user_manual.md"
REFERENCE_PRESET = "pwr_reference"


def _number(value: float, decimals: int) -> str:
    text = f"{value:.{decimals}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def parameters_table() -> str:
    """Markdown table of every editable field."""
    from radtherm.services.parameters import SPECS, case_values, spec_key
    from radtherm.services.presets import PresetService

    values = case_values(PresetService().load(REFERENCE_PRESET))
    rows = [
        f"| Group | Parameter | Unit | `{REFERENCE_PRESET}` | Editor range / choices |",
        "|---|---|---|---|---|",
    ]
    for spec in SPECS:
        value = values[spec_key(spec)]
        if spec.kind == "choice":
            labels = dict(spec.choices)
            shown = labels.get(str(value), str(value)) if value is not None else "—"
            limits = ", ".join(label for _, label in spec.choices)
        else:
            shown = "—" if value is None else _number(float(value), spec.decimals)
            lo = _number(spec.minimum, spec.decimals)
            hi = _number(spec.maximum, spec.decimals)
            limits = f"{lo} … {hi}"
        group = spec.group if spec.scenario is None else f"{spec.group} ({spec.scenario})"
        label = spec.label + (" (optional)" if spec.optional else "")
        unit = spec.unit or "—"
        rows.append(f"| {group} | {label} | {unit} | {shown} | {limits} |")
    return "\n".join(rows)


def shortcuts_table() -> str:
    """Markdown table of the keyboard shortcuts."""
    from radtherm.interface.shortcuts import SHORTCUTS

    rows = ["| Keys | Action |", "|---|---|"]
    rows += [f"| `{s.key}` | {s.description} |" for s in SHORTCUTS]
    return "\n".join(rows)


TABLES = {"parameters": parameters_table, "shortcuts": shortcuts_table}


def render(text: str) -> str:
    """``text`` with every generated block replaced by its current table."""
    for name, build in TABLES.items():
        pattern = re.compile(
            rf"(<!-- BEGIN GENERATED: {name} -->\n)(?:.*?\n)?(<!-- END GENERATED: {name} -->)",
            re.DOTALL,
        )
        if not pattern.search(text):
            raise SystemExit(f"markers for '{name}' not found in {MANUAL}")
        table = build()
        text = pattern.sub(lambda m, t=table: m.group(1) + t + "\n" + m.group(2), text)
    return text


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    current = MANUAL.read_text(encoding="utf-8")
    updated = render(current)
    if args.check:
        if updated != current:
            print(f"{MANUAL} is out of date: run python scripts/docs_tables.py", file=sys.stderr)
            return 1
        return 0
    MANUAL.write_text(updated, encoding="utf-8", newline="\n")
    print(f"updated {MANUAL}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
