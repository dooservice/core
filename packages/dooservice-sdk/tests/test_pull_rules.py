"""Pull requests written in a console follow one shape; their description is in the publisher's language."""

from __future__ import annotations

import tomllib

import pytest

from dooservice_sdk.code.catalog import LOCALES, PullCatalog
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
        PullRules("en").check(title, BODY)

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
            PullRules("en").check(title, BODY)


class TestDescription:
    def test_every_section_in_order_passes(self) -> None:
        PullRules("en").check(TITLE, BODY)

    def test_headings_are_the_publishers_language(self) -> None:
        with pytest.raises(PullRulesError, match="## Resumen"):
            PullRules("es").check(TITLE, BODY)

    def test_a_regional_code_reads_its_language(self) -> None:
        spanish = BODY
        for english, own in zip(PullCatalog("en").sections, PullCatalog("es").sections, strict=True):
            spanish = spanish.replace(f"## {english}", f"## {own}")
        PullRules("es_PE").check(TITLE, spanish)

    def test_an_unknown_language_reads_english(self) -> None:
        PullRules("ja").check(TITLE, BODY)

    def test_a_signature_in_any_language_is_refused(self) -> None:
        with pytest.raises(PullRulesError, match="sign"):
            PullRules("en").check(TITLE, BODY + "\n🤖 Généré avec Claude\n")

    def test_a_missing_section_is_named(self) -> None:
        with pytest.raises(PullRulesError, match="## Risks"):
            PullRules("en").check(TITLE, BODY.replace("## Risks\nNone.\n", ""))

    def test_only_references_may_be_empty(self) -> None:
        steps = "1. Duplicate a confirmed order.\n2. The copy keeps the date."
        with pytest.raises(PullRulesError, match="How to test"):
            PullRules("en").check(TITLE, BODY.replace(steps, ""))

    def test_sections_out_of_order_are_refused(self) -> None:
        swapped = BODY.replace("## Summary", "## TEMP").replace("## Why", "## Summary")
        swapped = swapped.replace("## TEMP", "## Why")
        with pytest.raises(PullRulesError, match="order"):
            PullRules("en").check(TITLE, swapped)

    def test_the_refusal_carries_the_template(self) -> None:
        with pytest.raises(PullRulesError) as refused:
            PullRules("en").check("Fix", "")
        assert "## Deployment" in str(refused.value)
        assert str(refused.value).startswith("Not published")

    def test_an_empty_description_is_refused(self) -> None:
        with pytest.raises(PullRulesError, match="--body"):
            PullRules("en").check(TITLE, " ")

    def test_a_hand_made_signature_is_refused(self) -> None:
        with pytest.raises(PullRulesError, match="sign"):
            PullRules("en").check(TITLE, BODY + "\n🤖 Generated with Claude Code\n")


class TestSignature:
    @pytest.mark.parametrize(
        ("language", "line"),
        [
            ("es", "🤖 Generado con [Dooservice](https://dooservice.sh)"),
            ("en", "🤖 Generated with [Dooservice](https://dooservice.sh)"),
        ],
    )
    def test_every_description_ends_signed_in_its_language(self, language: str, line: str) -> None:
        signed = PullTexts(language, "dev").signed(BODY)
        assert signed.endswith(f"\n\n---\n{line}")


class TestLocales:
    @pytest.mark.parametrize("code", PullCatalog.languages())
    def test_every_locale_has_the_english_keys(self, code: str) -> None:
        reference = tomllib.loads((LOCALES / "en.toml").read_text(encoding="utf-8"))
        own = tomllib.loads((LOCALES / f"{code}.toml").read_text(encoding="utf-8"))
        for table, keys in reference.items():
            assert set(own[table]) == set(keys)
