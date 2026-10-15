"""Each address's card: written only when it changes, held by jobs, and forgotten in time."""

from __future__ import annotations

from pathlib import Path
import time

import msgspec
import pytest

from dooservice_sdk.status import JobStatus, StatusBoard, StatusCard, StatusCase
from dooservice_sdk.status.constants import EXPIRED_KEPT_SECONDS


class Written:
    @staticmethod
    def of(board: StatusBoard, address: str) -> StatusCard:
        card = board.read(address)
        assert card is not None
        return card


@pytest.fixture
def board(tmp_path: Path) -> StatusBoard:
    return StatusBoard(tmp_path / "status")


class TestBoard:
    def test_a_card_is_what_the_status_image_reads(self, board: StatusBoard) -> None:
        board.write("erp.acme.pe", StatusCard(StatusCase.UPDATING, "Updating modules", 40))
        written = msgspec.json.decode((board.directory / "erp.acme.pe.json").read_bytes())
        assert written["case"] == "updating"
        assert written["step"] == "Updating modules"
        assert written["progress"] == 40

    def test_the_moment_a_case_began_is_kept(self, board: StatusBoard) -> None:
        board.write("erp.acme.pe", StatusCard(StatusCase.CREATING, "Creating container", 68))
        since = Written.of(board, "erp.acme.pe").since
        board.write("erp.acme.pe", StatusCard(StatusCase.CREATING, "Starting container", 78))
        assert Written.of(board, "erp.acme.pe").since == since

    def test_a_held_address_is_not_written_over(self, board: StatusBoard) -> None:
        board.hold(["erp.acme.pe"], StatusCard(StatusCase.RESTORING))
        board.settle({"erp.acme.pe": StatusCard(StatusCase.NOT_RESPONDING)})
        assert Written.of(board, "erp.acme.pe").case == StatusCase.RESTORING
        board.release(["erp.acme.pe"])
        board.settle({"erp.acme.pe": StatusCard(StatusCase.NOT_RESPONDING)})
        assert Written.of(board, "erp.acme.pe").case == StatusCase.NOT_RESPONDING

    def test_an_address_nobody_has_is_forgotten(self, board: StatusBoard) -> None:
        board.write("old.acme.pe", StatusCard(StatusCase.STOPPED))
        board.settle({})
        assert board.read("old.acme.pe") is None

    def test_an_expired_copy_says_so_for_a_while(self, board: StatusBoard) -> None:
        board.expire(["copy.acme.pe"])
        board.settle({})
        assert Written.of(board, "copy.acme.pe").case == StatusCase.EXPIRED
        stale = StatusCard(StatusCase.EXPIRED, since=time.time() - EXPIRED_KEPT_SECONDS - 1)
        (board.directory / "copy.acme.pe.json").write_bytes(msgspec.json.encode(stale))
        board.settle({})
        assert board.read("copy.acme.pe") is None

    def test_a_card_that_cannot_be_written_is_not_fatal(self, tmp_path: Path) -> None:
        (tmp_path / "status").write_text("a file where the directory should be")
        StatusBoard(tmp_path / "status").write("erp.acme.pe", StatusCard(StatusCase.STOPPED))


class TestJobStatus:
    async def test_a_new_environment_says_how_far_it_is(self, board: StatusBoard) -> None:
        job = JobStatus(board, "env.provision", {"primary_domain": "ERP.acme.pe"})
        await job.begin()
        assert Written.of(board, "erp.acme.pe").case == StatusCase.CREATING
        await job.progress("Installing modules", 62)
        card = Written.of(board, "erp.acme.pe")
        assert (card.step, card.progress) == ("Installing modules", 62)
        job.end()
        assert "erp.acme.pe" not in board.held
        assert board.nudged.is_set()

    async def test_a_job_that_does_not_cut_odoo_writes_nothing(self, board: StatusBoard) -> None:
        job = JobStatus(board, "backup.create", {"primary_domain": "erp.acme.pe"})
        await job.begin()
        await job.progress("Dumping", 50)
        assert board.written() == {}
