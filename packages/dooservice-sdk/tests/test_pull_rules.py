"""Pull requests written in a console follow one shape, in English."""

from __future__ import annotations

import pytest

from dooservice_sdk.code.pull_rules import PullRules
from dooservice_sdk.code.texts import PullTexts
from dooservice_sdk.errors import PullRulesError

BODY = """## Summary
Keep the delivery date when a sale order is duplicated.

## Why
Duplicating a confirmed order lost the promised date.

## Changes
- acme_sale: `copy=True` on `commitment_date`.

## How to test
1. Duplicate a confirmed order.
2. The copy keeps the date.

## Deployment
`dooservice update acme_sale`. No migrations.

## Risks
None.

## References
"""


TITLE = "[FIX] acme_sale: keep the delivery date"


class TestTitle:
    @pytest.mark.parametrize(
        "title",
        ["[FIX] acme_sale, acme_stock: keep the delivery date", "[CLN] acme_sale: drop dead code"],
    )
    def test_odoo_header_passes(self, title: str) -> None:
        PullRules().check(title, BODY)

    @pytest.mark.parametrize(
        "title",
        [
            "Keep the delivery date",
            "[fix] acme_sale: keep the delivery date",
            "[FIX] Acme Sale: keep the delivery date",
            "[FIX] acme_sale: ",
            "[FIX] acme_sale keep the delivery date",
            "[FIX] acme_sale: " + "x" * 80,
            "[FIX] acme_sale: keep the delivery date.",
            "",
        ],
    )
    def test_anything_else_is_refused(self, title: str) -> None:
        with pytest.raises(PullRulesError):
            PullRules().check(title, BODY)


class TestDescription:
    def test_every_section_in_order_passes(self) -> None:
        PullRules().check(TITLE, BODY)

    def test_headings_in_another_language_are_refused(self) -> None:
        with pytest.raises(PullRulesError, match="## Summary"):
            PullRules().check(TITLE, BODY.replace("## Summary", "## Resumen"))

    def test_a_missing_section_is_named(self) -> None:
        with pytest.raises(PullRulesError, match="## Risks"):
            PullRules().check(TITLE, BODY.replace("## Risks\nNone.\n", ""))

    def test_only_references_may_be_empty(self) -> None:
        steps = "1. Duplicate a confirmed order.\n2. The copy keeps the date."
        with pytest.raises(PullRulesError, match="How to test"):
            PullRules().check(TITLE, BODY.replace(steps, ""))

    def test_sections_out_of_order_are_refused(self) -> None:
        swapped = BODY.replace("## Summary", "## TEMP").replace("## Why", "## Summary")
        swapped = swapped.replace("## TEMP", "## Why")
        with pytest.raises(PullRulesError, match="order"):
            PullRules().check(TITLE, swapped)

    def test_the_refusal_carries_the_template(self) -> None:
        with pytest.raises(PullRulesError) as refused:
            PullRules().check("Fix", "")
        assert "## Deployment" in str(refused.value)
        assert str(refused.value).startswith("Not published")

    def test_an_empty_description_is_refused(self) -> None:
        with pytest.raises(PullRulesError, match="--body"):
            PullRules().check(TITLE, " ")

    def test_a_hand_made_signature_is_refused(self) -> None:
        with pytest.raises(PullRulesError, match="sign"):
            PullRules().check(TITLE, BODY + "\n🤖 Generated with Claude Code\n")


class TestSignature:
    def test_every_description_ends_signed(self) -> None:
        signed = PullTexts("dev").signed(BODY)
        assert signed.endswith("\n\n---\n🤖 Generated with [Dooservice](https://dooservice.sh)")
