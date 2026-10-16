"""The interview asks one question for one field; a template lists what it replaced; a comparison sorts
what fits, what to configure and what needs code."""

from __future__ import annotations

from pathlib import Path

from dooservice_protocol import CompareArgs, InterviewAnswer, InterviewArgs, TemplateArgs
from dooservice_sdk.business.comparing import Comparing
from dooservice_sdk.business.interviewing import Interviewing
from dooservice_sdk.business.templating import Templating

from .business_forms import Samples
from .business_provider import Provider, SealedKeys


async def test_the_interview_asks_one_question_for_one_field(tmp_path: Path) -> None:
    keys = SealedKeys(tmp_path)
    provider = Provider(
        {
            "question": "From what amount is a down payment asked?",
            "section": "steps",
            "field_path": "steps[1].control",
            "done": False,
        }
    )
    answers = [InterviewAnswer("scope.trigger", "A wholesale customer orders")]

    result = await Interviewing(keys.sealing, provider.transport).run(
        InterviewArgs(Samples.form(), keys.account(), answers, "es")
    )

    assert (result.field_path, result.done) == ("steps[1].control", False)
    assert "scope.trigger: A wholesale customer orders" in provider.shown()["question"]
    assert "Never fill a field yourself" in provider.shown()["system"]


async def test_a_template_lists_what_it_replaced_and_keeps_no_code(tmp_path: Path) -> None:
    keys = SealedKeys(tmp_path)
    form = Samples.form_json()
    form["roles"][0]["assignee"] = "<the wholesale team>"
    form["identity"]["is_core"] = True
    provider = Provider({"form": form, "replaced": ["team Wholesale", "Wholesale"]})

    result = await Templating(keys.sealing, provider.transport).run(TemplateArgs(Samples.form(), keys.account(), "es"))

    assert result.form.identity.code == ""
    assert result.form.identity.is_core is False
    assert result.replaced == ["team Wholesale"], "a name that still appears in the template was not replaced"


async def test_a_comparison_sorts_into_fits_configure_and_development(tmp_path: Path) -> None:
    keys = SealedKeys(tmp_path)
    provider = Provider(
        {
            "fits": ["order, delivery and invoice"],
            "configure": ["a wholesale category"],
            "development": ["tiered discounts"],
        }
    )

    result = await Comparing(keys.sealing, provider.transport).run(
        CompareArgs(Samples.form(), Samples.reading(), keys.account(), "es")
    )

    assert (result.fits, result.configure, result.development) == (
        ["order, delivery and invoice"],
        ["a wholesale category"],
        ["tiered discounts"],
    )
    assert "5410 Sales Order" in provider.shown()["question"]
