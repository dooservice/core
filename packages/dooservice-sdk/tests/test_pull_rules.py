"""Pull requests written in a console follow one shape, in the publisher's language."""

from __future__ import annotations

import pytest

from dooservice_sdk.code.pull_rules import PullRules
from dooservice_sdk.code.texts import PullTexts
from dooservice_sdk.errors import PullRulesError

SPANISH = """## Resumen
Conserva la fecha de entrega al duplicar un pedido.

## Motivo
Al duplicar un pedido confirmado se perdía la fecha prometida.

## Cambios
- acme_sale: `copy=True` en `commitment_date`.

## Cómo probar
1. Duplicar un pedido confirmado.
2. La copia conserva la fecha.

## Despliegue
`dooservice update acme_sale`. Sin migraciones.

## Riesgos
Ninguno.

## Referencias
"""


TITLE = "[FIX] acme_sale: keep the delivery date"


class TestTitle:
    @pytest.mark.parametrize(
        "title",
        ["[FIX] acme_sale, acme_stock: keep the delivery date", "[CLN] acme_sale: drop dead code"],
    )
    def test_odoo_header_passes(self, title: str) -> None:
        PullRules("es").check(title, SPANISH)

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
            PullRules("es").check(title, SPANISH)


class TestDescription:
    def test_every_section_in_order_passes(self) -> None:
        PullRules("es").check(TITLE, SPANISH)

    def test_headings_are_the_publishers_language(self) -> None:
        with pytest.raises(PullRulesError, match="Summary"):
            PullRules("en").check(TITLE, SPANISH)

    def test_a_missing_section_is_named(self) -> None:
        with pytest.raises(PullRulesError, match="## Riesgos"):
            PullRules("es").check(TITLE, SPANISH.replace("## Riesgos\nNinguno.\n", ""))

    def test_only_references_may_be_empty(self) -> None:
        steps = "1. Duplicar un pedido confirmado.\n2. La copia conserva la fecha."
        with pytest.raises(PullRulesError, match="Cómo probar"):
            PullRules("es").check(TITLE, SPANISH.replace(steps, ""))

    def test_sections_out_of_order_are_refused(self) -> None:
        swapped = SPANISH.replace("## Resumen", "## TEMP").replace("## Motivo", "## Resumen")
        swapped = swapped.replace("## TEMP", "## Motivo")
        with pytest.raises(PullRulesError, match="orden"):
            PullRules("es").check(TITLE, swapped)

    def test_the_refusal_carries_the_template(self) -> None:
        with pytest.raises(PullRulesError) as refused:
            PullRules("es").check("Arreglo", "")
        assert "## Despliegue" in str(refused.value)
        assert str(refused.value).startswith("No publicado")

    def test_an_empty_description_is_refused(self) -> None:
        with pytest.raises(PullRulesError, match="--body"):
            PullRules("en").check(TITLE, " ")

    def test_a_hand_made_signature_is_refused(self) -> None:
        with pytest.raises(PullRulesError, match="firmes"):
            PullRules("es").check(TITLE, SPANISH + "\n🤖 Generated with Claude Code\n")

    def test_an_unknown_language_reads_english(self) -> None:
        with pytest.raises(PullRulesError, match="Not published"):
            PullRules("pt").check("bad", "")


class TestSignature:
    @pytest.mark.parametrize(
        ("language", "line"),
        [
            ("es", "🤖 Generado con [Dooservice](https://dooservice.sh)"),
            ("en", "🤖 Generated with [Dooservice](https://dooservice.sh)"),
        ],
    )
    def test_every_description_ends_signed_in_its_language(self, language: str, line: str) -> None:
        signed = PullTexts(language, "dev").signed(SPANISH)
        assert signed.endswith(f"\n\n---\n{line}")
