import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# Never let the test run send telemetry or call the real Gemini API
os.environ.setdefault("GEMINI_API_KEY", "test-key-not-used")


@pytest.fixture
def in_tmp_dir(tmp_path, monkeypatch):
    """Run a test inside an empty temp dir so runtime files (.teleshell_*) never touch the repo."""
    monkeypatch.chdir(tmp_path)
    return tmp_path
