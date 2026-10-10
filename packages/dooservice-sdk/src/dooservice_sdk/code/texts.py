"""The title and description of a pull request nobody wrote, made from its commits, and the
line that closes every pull request.

An AI agent in the console writes its own, from what it did and why. The panel's button
publishes without asking anybody to write anything, so it says what the commits say, in
the language of whoever published. Every description ends saying it came from Dooservice,
in that same language.
"""

from __future__ import annotations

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


class PullTexts:
    def __init__(self, language: str, environment: str) -> None:
        self.words = WORDS.get(language[:2].lower(), WORDS["en"])
        self.environment = environment

    def title(self, subjects: list[str]) -> str:
        if len(subjects) == 1:
            return subjects[0]
        return self.words["changes"].format(count=len(subjects), environment=self.environment)

    def body(self, subjects: list[str]) -> str:
        listed = "\n".join(f"- {subject}" for subject in subjects)
        return f"{listed}\n\n{self.words['footer'].format(environment=self.environment)}"

    def for_project(self, body: str, project: str) -> str:
        return f"{body}\n\n{self.words['for'].format(project=project)}"

    def signed(self, body: str) -> str:
        return f"{body.rstrip()}\n\n---\n{self.words['signature']}"

    def with_submodules(self, body: str, opened: list[dict]) -> str:
        """The project's description, naming the pull requests its submodules need merged."""
        if not opened:
            return body
        listed = "\n".join(f"- {one['repository']}: {one['url']}" for one in opened)
        return f"{body}\n\n{self.words['submodules']}\n{listed}"
