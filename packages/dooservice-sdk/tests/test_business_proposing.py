"""The Cartographer writes forms from the reading only; the core ones add up to the activity;
a form standing on nothing is dropped; an answer that is not the JSON asked for is asked once more."""

from __future__ import annotations

from pathlib import Path

import pytest

from dooservice_protocol import ProposeArgs
from dooservice_sdk.business.errors import AiReplyError
from dooservice_sdk.business.proposing import Proposing

from .business_forms import Samples
from .business_provider import Provider, SealedKeys


def proposal(name: str, share: int, document: str = "sale_order") -> dict:
    form = Samples.form_json()
    form["identity"]["name"] = name
    form["identity"]["code"] = ""
    form["io"] = [{"direction": "in", "document": document, "party": ""}]
    return {"share": share, "form": form}


async def propose(tmp_path: Path, provider: Provider) -> tuple:
    keys = SealedKeys(tmp_path)
    args = ProposeArgs(facts=Samples.reading(), account=keys.account(), language="es")
    return await Proposing(keys.sealing, provider.transport).run(args), provider


async def test_the_core_forms_add_up_to_the_activity_and_get_codes(tmp_path: Path) -> None:
    provider = Provider(
        {
            "forms": [
                proposal("Returns", 4),
                proposal("Wholesale", 38),
                proposal("Counter", 33),
                proposal("Restock", 9),
                proposal("Payroll", 1, "employee"),
            ]
        }
    )

    result, _ = await propose(tmp_path, provider)

    names = [(form.identity.name, form.identity.is_core, form.identity.code) for form in result.forms]
    assert names == [
        ("Wholesale", True, "SAL-01"),
        ("Counter", True, "SAL-02"),
        ("Restock", True, "SAL-03"),
        ("Returns", False, "SAL-04"),
    ]
    assert result.dropped == ["Payroll"], "a form whose documents nobody fills describes Odoo, not the company"
    assert result.shares == {"SAL-01": 38, "SAL-02": 33, "SAL-03": 9, "SAL-04": 4}
    assert result.usage == {"model": "claude-haiku-5-5", "input_tokens": 900, "output_tokens": 300}


async def test_the_model_sees_counts_and_configuration_names_and_no_record(tmp_path: Path) -> None:
    provider = Provider({"forms": []})

    _, provider = await propose(tmp_path, provider)

    shown = provider.shown()
    assert "identity { name, code, area" in shown["system"]
    assert "partner_category «Wholesale» · manual · 188 records point at it" in shown["question"]
    assert "5410 Sales Order" in shown["question"]
    assert "ISO 639-1 code is es" in shown["system"]


async def test_an_answer_that_is_not_the_json_asked_for_is_asked_once_more(tmp_path: Path) -> None:
    provider = Provider("Sure, here are the processes.", {"forms": [proposal("Wholesale", 100)]})

    result, provider = await propose(tmp_path, provider)

    assert [form.identity.name for form in result.forms] == ["Wholesale"]
    assert len(provider.requests) == 2
    assert "could not be read" in provider.shown(1)["question"]
    assert result.usage["input_tokens"] == 1800


async def test_two_bad_answers_are_a_clear_error(tmp_path: Path) -> None:
    provider = Provider("no", "still no", "never")

    with pytest.raises(AiReplyError, match="after 2 attempts"):
        await propose(tmp_path, provider)


async def test_what_the_platform_decides_is_ignored_whatever_the_model_writes_there(tmp_path: Path) -> None:
    written = proposal("Wholesale", 100)
    written["form"]["identity"].update({"version": "1.0", "state": "done", "is_core": "yes", "code": "X"})
    written["form"]["cases"] = [{"name": "A sale", "then": "Paid", "last_run": {"passed": "maybe"}}]
    written["form"]["rules"] = [{"rule": "Never cancel", "since": "always"}]

    result, _ = await propose(tmp_path, Provider({"forms": [written]}))

    form = result.forms[0]
    assert (form.identity.version, form.identity.state, form.identity.code) == (1, "draft", "SAL-01")
    assert (form.cases[0].name, form.cases[0].last_run) == ("A sale", "")
    assert (form.rules[0].rule, form.rules[0].since) == ("Never cancel", "")
