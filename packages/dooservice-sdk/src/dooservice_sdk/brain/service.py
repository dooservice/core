"""A project's brain as the jobs see it: refresh it, read a part of it, review, take notes."""

from __future__ import annotations

from pathlib import Path

from dooservice_db_agent import EnvironmentRepository, ProjectRepository
from dooservice_docker import DockerClient
from dooservice_models import Environment, EnvironmentMode
from dooservice_protocol import BrainNoteArgs, BrainPart, BrainProposalArgs, BrainReviewArgs, MemoryKind

from .constants import NOTE_KINDS
from .errors import NoProductionError
from .index import BrainIndex
from .memory import BrainMemory
from .processes import BrainProcesses
from .proposals import BrainProposals
from .refresh import BrainRefresh
from .store import BrainStore
from .summary import BrainSummary


class BrainService:
    def __init__(self, docker: DockerClient, projects_dir: Path) -> None:
        self.docker = docker
        self.projects_dir = projects_dir

    @staticmethod
    async def production(project_name: str) -> Environment:
        project = await ProjectRepository.get_by_name(project_name)
        for environment in await EnvironmentRepository.list_for_project(project.id):
            if environment.mode == EnvironmentMode.PRODUCTION:
                return environment
        raise NoProductionError(project_name)

    async def refresh(self, project_name: str, reason: str) -> dict:
        environment = await self.production(project_name)
        return await BrainRefresh(self.docker, self.projects_dir).run(project_name, environment, reason)

    def read(self, project_name: str, part: str) -> dict:
        store = BrainStore(self.projects_dir, project_name)
        match BrainPart(part):
            case BrainPart.FACTS:
                return store.read(store.facts)
            case BrainPart.CHANGES:
                return store.read(store.changes)
            case BrainPart.PROCESSES:
                return {"processes": BrainProcesses(store).all}
            case BrainPart.MEMORY:
                return {"entries": BrainMemory(store).entries()}
            case BrainPart.SUMMARY:
                return BrainSummary(store).build()
            case BrainPart.PROPOSALS:
                return {"proposals": BrainProposals(store).all}

    def review(self, args: BrainReviewArgs) -> dict:
        store = BrainStore(self.projects_dir, args.project_name)
        processes = BrainProcesses(store)
        steps = (
            None
            if args.steps is None
            else [{"title": step.title, "text": step.text, "facts": list(step.facts)} for step in args.steps]
        )
        process = processes.review(args.process_key, args.reviewer, args.name, steps)
        processes.save()
        BrainIndex(store).write()
        return process

    def proposal(self, args: BrainProposalArgs) -> dict:
        proposals = BrainProposals(BrainStore(self.projects_dir, args.project_name))
        decided = proposals.decide(args.proposal_id, args.state, args.author)
        proposals.save()
        return decided

    def note(self, args: BrainNoteArgs) -> dict:
        kind = args.kind if args.kind in NOTE_KINDS else MemoryKind.NOTE
        store = BrainStore(self.projects_dir, args.project_name)
        entry = BrainMemory(store).note(kind, args.text, args.author)
        BrainIndex(store).write()
        return entry
