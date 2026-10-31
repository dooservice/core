"""The rules a pull request's title and description are checked against."""

from __future__ import annotations

TAGS = ("FIX", "IMP", "ADD", "REF", "REM", "MOV", "REV", "PERF", "I18N", "MIG", "CLN", "LINT", "REL", "MERGE")
TITLE_MAX_LENGTH = 80
MODULE_CHARACTERS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789_, *")
SECTIONS = {
    "en": ("Summary", "Why", "Changes", "How to test", "Deployment", "Risks", "References"),
    "es": ("Resumen", "Motivo", "Cambios", "Cómo probar", "Despliegue", "Riesgos", "Referencias"),
}
OPTIONAL_SECTION = 6
SIGNATURE_MARKS = ("generated with", "generado con", "co-authored-by")
PROBLEMS = {
    "en": {
        "title_shape": "the title must be `[TAG] module: summary`",
        "title_tag": "the title's tag must be one of {tags}",
        "title_modules": "the title's modules are technical names in lowercase, separated by commas",
        "title_summary": "the title needs a summary after `module: `",
        "title_length": "the title is {length} characters; at most {limit}",
        "title_missing": "the pull request needs a title: `--title '[TAG] module: summary'`",
        "title_period": "the title does not end with a period",
        "body_missing": "the pull request needs a description: `--body` or `--body-file`",
        "signed": "do not sign the description: the platform adds its own line",
        "missing": "the description lacks the section `## {section}`",
        "order": "the sections must be in this order: {order}",
        "empty": "the section `## {section}` is empty",
        "intro": "Not published: the pull request does not follow the rules.",
        "template": "Template:",
    },
    "es": {
        "title_shape": "el título debe ser `[TAG] modulo: resumen`",
        "title_tag": "la etiqueta del título debe ser una de {tags}",
        "title_modules": "los módulos del título son nombres técnicos en minúscula, separados por comas",
        "title_summary": "falta el resumen tras `modulo: ` en el título",
        "title_length": "el título tiene {length} caracteres; como máximo {limit}",
        "title_missing": "el pull request necesita un título: `--title '[TAG] modulo: resumen'`",
        "title_period": "el título no termina en punto",
        "body_missing": "el pull request necesita una descripción: `--body` o `--body-file`",
        "signed": "no firmes la descripción: la plataforma añade su propia línea",
        "missing": "a la descripción le falta la sección `## {section}`",
        "order": "las secciones van en este orden: {order}",
        "empty": "la sección `## {section}` está vacía",
        "intro": "No publicado: el pull request no sigue las reglas.",
        "template": "Plantilla:",
    },
}

WORDS = {
    "en": {
        "signature": "🤖 Generated with [Dooservice](https://dooservice.sh)",
        "requested_by": "Requested by {name}.",
        "tests": "Tests run in the console:",
        "passed": "passed",
        "failed": "failed",
        "branch": "Published from the {environment} environment.",
    },
    "es": {
        "signature": "🤖 Generado con [Dooservice](https://dooservice.sh)",
        "requested_by": "Pedido por {name}.",
        "tests": "Pruebas ejecutadas en la consola:",
        "passed": "pasaron",
        "failed": "fallaron",
        "branch": "Publicado desde el entorno {environment}.",
    },
}
#: The branch of one console session: every publish of the session moves it forward.
SESSION_BRANCH = "dooservice/{environment}-{session}"
#: How much of the session's id names its branch.
SESSION_ID_LENGTH = 8
