import json

import pytest

from shorecast import config


@pytest.mark.skipif(not (config.RESULTS / "validation.json").exists(), reason="needs a validation run")
def test_all_checks_pass():
    v = json.loads((config.RESULTS / "validation.json").read_text())
    failed = [c["id"] for c in v["checks"] if not c["pass"]]
    assert not failed, f"failing checks: {failed}"


@pytest.mark.skipif(not (config.RESULTS / "validation.json").exists(), reason="needs a validation run")
def test_no_unsafe_hour_is_labelled_excellent():
    v = json.loads((config.RESULTS / "validation.json").read_text())
    chk = next(c for c in v["checks"] if c["id"] == "safety_invariant")
    assert chk["value"] == 0
