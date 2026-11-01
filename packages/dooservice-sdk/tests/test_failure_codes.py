"""Every failure a server reports has its sentence in the panel, and reaches it named."""

from __future__ import annotations

import json
from pathlib import Path

from dooservice_git.errors import ProjectKeyMissingError

from dooservice_protocol import FailureCode
import dooservice_sdk
from dooservice_sdk.errors import ConsoleLimitReachedError
from dooservice_sdk.jobs.failures import JobFailures

ERRORS = Path(dooservice_sdk.__file__).parent / "locales" / "en" / "panel" / "errors.json"


def test_every_failure_code_has_a_text() -> None:
    texts = json.loads(ERRORS.read_text(encoding="utf-8"))
    assert sorted(code for code in FailureCode if code not in texts) == []


def test_a_failure_carries_its_code_and_what_its_sentence_needs() -> None:
    failure = JobFailures.of(ConsoleLimitReachedError(3))
    assert (failure.code, failure.params) == (FailureCode.CONSOLE_LIMIT_REACHED, {"limit": 3})
    assert "3 consoles" in failure.detail


def test_a_foreign_error_is_named_and_an_unknown_one_keeps_only_its_detail() -> None:
    assert JobFailures.of(ProjectKeyMissingError("shop", "/keys/shop")).code == FailureCode.PROJECT_KEY_MISSING
    unknown = JobFailures.of(RuntimeError("boom"))
    assert (unknown.code, unknown.detail) == ("", "boom")
