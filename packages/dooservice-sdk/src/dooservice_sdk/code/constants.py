"""The rules a pull request's title and description are checked against."""

from __future__ import annotations

TAGS = ("FIX", "IMP", "ADD", "REF", "REM", "MOV", "REV", "PERF", "I18N", "MIG")
TITLE_MAX_LENGTH = 80
MODULE_CHARACTERS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789_, *")
SECTIONS = {
    "en": ("Summary", "Why", "Changes", "How to test", "Deployment", "Risks", "References"),
    "es": ("Resumen", "Motivo", "Cambios", "Cómo probar", "Despliegue", "Riesgos", "Referencias"),
}
OPTIONAL_SECTION = 6
PROBLEMS = {
    "en": {
        "title_shape": "the title must be `[TAG] module: summary`",
        "title_tag": "the title's tag must be one of {tags}",
        "title_modules": "the title's modules are technical names in lowercase, separated by commas",
        "title_summary": "the title needs a summary after `module: `",
        "title_length": "the title is {length} characters; at most {limit}",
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
        "missing": "a la descripción le falta la sección `## {section}`",
        "order": "las secciones van en este orden: {order}",
        "empty": "la sección `## {section}` está vacía",
        "intro": "No publicado: el pull request no sigue las reglas.",
        "template": "Plantilla:",
    },
}

WORDS = {
    "en": {
        "changes": "{count} changes from {environment}",
        "footer": "Published from the {environment} environment.",
        "signature": "🤖 Generated with [Dooservice](https://dooservice.sh)",
        "submodules": "It points at new commits of its submodules, published here:",
        "for": "For {project}.",
    },
    "es": {
        "changes": "{count} cambios desde {environment}",
        "footer": "Publicado desde el entorno {environment}.",
        "signature": "🤖 Generado con [Dooservice](https://dooservice.sh)",
        "submodules": "Apunta a commits nuevos de sus submódulos, publicados aquí:",
        "for": "Para {project}.",
    },
}
