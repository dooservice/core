"""The rules a pull request's title and description are checked against."""

from __future__ import annotations

TAGS = ("FIX", "IMP", "ADD", "REF", "REM", "MOV", "REV", "PERF", "I18N", "MIG", "CLN", "LINT", "REL", "MERGE")
TITLE_MAX_LENGTH = 80
MODULE_CHARACTERS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789_, *")
#: The sections of a pull request's description, in order; each locale names them.
SECTION_KEYS = ("summary", "why", "changes", "how_to_test", "deployment", "risks", "references")
#: The one section that may be left empty.
OPTIONAL_SECTION = "references"
#: Hand-made signatures, besides each locale's own `signature_mark`.
SIGNATURE_MARKS = ("co-authored-by",)
#: The language a description falls back to, and the one every locale is checked against.
DEFAULT_LANGUAGE = "en"
#: A pull request's words inside each language's folder of dooservice/locales.
PULL_REQUEST_LOCALE = "pull-request.json"
#: What a refused pull request is told. The AI that published reads it, so it stays in English.
PROBLEMS = {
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
}
#: The branch of one console session: every publish of the session moves it forward.
SESSION_BRANCH = "dooservice/{environment}-{session}"
#: How much of the session's id names its branch.
SESSION_ID_LENGTH = 8
