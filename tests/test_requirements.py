"""Tests of the test setup itself."""

import re
from importlib.metadata import version
from pathlib import Path


def test_constraints_match_home_assistant() -> None:
    """An upgrade of only one of the two lines must not pass."""
    text = Path(__file__).parent.with_name("requirements_test.txt").read_text()
    (release,) = re.findall(r"home-assistant/core/([^/]+)/", text)
    assert version("homeassistant") == release
