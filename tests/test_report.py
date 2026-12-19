"""The report must be generated, not hand-written: check it renders and carries the key sections."""
import json
import sqlite3
from pathlib import Path

import pytest

from shorecast import config
from shorecast.report import render


@pytest.mark.skipif(not config.DB_PATH.exists(), reason="needs a built database")
def test_report_renders_all_sections():
    text = render()
    for section in ["## What this is", "## The spot", "## Data sources", "## The model",
                    "## Validation", "## Species", "## What is missing", "## Reproduce it"]:
        assert section in text
    assert "There is no catch record" in text
    # no unfilled template markers
    assert "{best[" not in text and "None%" not in text


@pytest.mark.skipif(not config.DB_PATH.exists(), reason="needs a built database")
def test_report_numbers_match_the_database():
    con = sqlite3.connect(config.DB_PATH)
    n = con.execute("SELECT COUNT(*) FROM hourly WHERE series='history'").fetchone()[0]
    con.close()
    text = (config.ROOT / "REPORT.md").read_text()
    assert f"{n:,}" in text
