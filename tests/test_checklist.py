"""Tests for the checklist builder. No network, no credentials.

Run with:
  python -m pytest tests/
  python tests/test_checklist.py      # also works without pytest
"""

import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import onboard

HERE = os.path.dirname(__file__)
FULL = os.path.join(HERE, "..", "examples", "intake.example.json")
PARTIAL = os.path.join(HERE, "..", "examples", "intake.incomplete.json")


def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def test_full_intake_has_no_blocked_items():
    rows = onboard.build_checklist(_load(FULL))
    assert all(not missing for _, _, missing in rows)


def test_missing_ein_blocks_a2p():
    intake = _load(FULL)
    del intake["ein"]
    rows = onboard.build_checklist(intake)
    a2p = [r for r in rows if r[0] == "2. A2P registration" and "EIN" in r[2]]
    assert a2p, "an A2P item should be blocked when EIN is missing"


def test_blank_string_counts_as_missing():
    intake = _load(FULL)
    intake["ein"] = "   "
    rendered = onboard.render_checklist(intake)
    assert "**BLOCKED**" in rendered
    assert "missing: " in rendered


def test_incomplete_intake_lists_what_to_ask_for():
    rendered = onboard.render_checklist(_load(PARTIAL))
    assert "## Ask the client for" in rendered
    assert "- EIN" in rendered
    assert "- Meta ad account id" in rendered


def test_slugify():
    assert onboard.slugify("Acme Fitness, LLC!") == "acme-fitness-llc"
    assert onboard.slugify("") == "client"


def test_cli_writes_checklist_file():
    with tempfile.TemporaryDirectory() as out:
        code = onboard.main(["--output-dir", out, "checklist", FULL])
        assert code == 0
        assert os.path.exists(os.path.join(out, "acme-fitness-onboarding-checklist.md"))


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS {name}")
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print(f"FAIL {name}: {exc!r}")
    sys.exit(1 if failed else 0)
