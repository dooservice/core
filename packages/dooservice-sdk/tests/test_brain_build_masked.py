"""Hand-written code reaches the module exactly as it was, without the AI ever reading it.

The AI leaves a marker where each piece goes; the platform puts the original back,
escaped for XML. A marker lost, left outside XML or never given out fails the build.
What may hold a secret is pointed at by line, never by value.
"""

from __future__ import annotations

from pathlib import Path

from defusedxml.ElementTree import parse
import msgspec

from dooservice_sdk.brain.building.details import AdoptedCode
from dooservice_sdk.brain.building.restore import AdoptedCodeRestore
from dooservice_sdk.brain.building.secret_hints import SecretHints

MARKER = "DOOSERVICE_ADOPTED_CODE_IR_ACT_SERVER_12_CODE"
CODE = 'if record.amount_total > 1000 and record.state != "done":\n    record.message_post(body="<b>Check</b>")'


def written(tmp_path: Path, body: str, name: str = "data.xml") -> Path:
    (tmp_path / name).write_text(body)
    return tmp_path / name


def test_the_original_code_goes_back_exactly_and_escaped(tmp_path: Path) -> None:
    data = written(
        tmp_path, f'<odoo><record id="a" model="ir.actions.server"><field name="code">{MARKER}</field></record></odoo>'
    )

    restored = AdoptedCodeRestore(tmp_path, {MARKER: AdoptedCode("automation:7", CODE)}).run()

    assert restored.passed, restored.output
    root = parse(data).getroot()
    assert root is not None
    field = root.find("record/field")
    assert field is not None
    assert field.text == CODE


def test_a_marker_the_ai_lost_fails_the_build(tmp_path: Path) -> None:
    written(tmp_path, '<odoo><record id="a" model="ir.actions.server"><field name="code">pass</field></record></odoo>')

    restored = AdoptedCodeRestore(tmp_path, {MARKER: AdoptedCode("automation:7", CODE)}).run()

    assert not restored.passed
    assert MARKER in restored.output


def test_a_marker_outside_xml_or_never_given_out_fails_the_build(tmp_path: Path) -> None:
    written(tmp_path, f"code = '{MARKER}'\n", "models.py")
    written(
        tmp_path, f"<odoo><field name='x'>{MARKER}</field><field name='y'>DOOSERVICE_ADOPTED_CODE_OTHER</field></odoo>"
    )

    restored = AdoptedCodeRestore(tmp_path, {MARKER: AdoptedCode("automation:7", CODE)}).run()

    assert not restored.passed
    assert "models.py" in restored.output
    assert "never given out" in restored.output


def test_each_sign_of_a_secret_is_found_by_line_and_never_shown() -> None:
    key = "sk_live_9fJ2kQ7xLm4Pz8Rt1Vb6Nc3Yw"
    code = "\n".join(
        [
            "headers = {}",
            "headers['Authorization'] = 'Bearer ' + env['ir.config_parameter'].get_param('x')",
            "requests.get('https://bot:hunter2@api.example.com/hook')",
            f"client = Client('{key}')",
            "record.write({'name': 'sale_order_line_description'})",
        ]
    )

    hints = SecretHints().find({MARKER: AdoptedCode("automation:7", code)})

    assert [(hint.record, hint.line, hint.sign) for hint in hints] == [
        ("automation:7", 2, "keyword"),
        ("automation:7", 3, "url_credentials"),
        ("automation:7", 4, "random_string"),
    ]
    shown = msgspec.json.encode(hints).decode()
    assert key not in shown
    assert "hunter2" not in shown
