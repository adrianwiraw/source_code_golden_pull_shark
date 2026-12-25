import unittest
from unittest.mock import AsyncMock, patch

from app.engine import Engine


class EngineSafetyTests(unittest.IsolatedAsyncioTestCase):
    async def test_manual_runs_respect_gap_and_hourly_limits(self):
        for reason in ("jeda minimum", "kuota per jam"):
            with self.subTest(reason=reason):
                with (
                    patch("app.engine.settings.dry_run", True),
                    patch.object(Engine, "gate", new=AsyncMock(return_value=reason)),
                    patch("app.engine.store.create", new=AsyncMock()) as create,
                    patch("app.engine.recipes.build") as build,
                ):
                    result = await Engine(object()).run_once()

                self.assertEqual(result, {"ok": True, "skip": reason})
                create.assert_not_awaited()
                build.assert_not_called()

    async def test_configured_dry_run_cannot_be_overridden(self):
        gh = object()
        with (
            patch("app.engine.settings.dry_run", True),
            patch.object(Engine, "gate", new=AsyncMock(return_value=None)),
            patch("app.engine.store.create", new=AsyncMock(return_value=1)),
            patch("app.engine.store.set_status", new=AsyncMock()) as set_status,
            patch(
                "app.engine.recipes.build",
                return_value=("example.md", lambda _: "content", "message", "title", "body"),
            ),
        ):
            result = await Engine(gh).run_once(dry_run=False)

        self.assertTrue(result["dry"])
        set_status.assert_awaited_once_with(1, "dry_run")

    async def test_recovery_does_not_close_or_delete_remote_resources(self):
        gh = AsyncMock()
        with patch(
            "app.engine.store.open_runs",
            new=AsyncMock(
                return_value=[
                    {
                        "id": 1,
                        "pr_number": 12,
                        "branch": "bot/left-open",
                    }
                ]
            ),
        ):
            engine = Engine(gh)
            await engine.recover()

        self.assertTrue(engine.paused)
        gh.close_pr.assert_not_awaited()
        gh.drop_branch.assert_not_awaited()
