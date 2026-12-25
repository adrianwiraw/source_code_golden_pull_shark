import asyncio
import json
import math
import secrets
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from . import recipes, store
from .config import settings
from .gh import GH


def now() -> datetime:
    return datetime.now(ZoneInfo(settings.tz))


def log(ev: str, **kw) -> None:
    print(
        json.dumps({"ts": now().isoformat(), "event": ev, **kw}, ensure_ascii=False),
        flush=True,
    )


class Engine:
    def __init__(self, gh: GH) -> None:
        self.gh = gh
        self.lock = asyncio.Lock()
        self.paused = False
        self.streak = 0
        self.last_sync = 0.0

    # ---------- kebijakan ----------
    def cap(self) -> int:
        return min(settings.daily_cap, settings.hard_max)

    def in_window(self, t: datetime) -> bool:
        return (
            time(settings.window_start_hour)
            <= t.time()
            < time(settings.window_end_hour)
        )

    async def total(self) -> int:
        return max(await store.merged_count(), int(await store.kv_get("total", "0")))

    async def need_today(self) -> int:
        if not settings.target_date:
            return self.cap()
        target = datetime.strptime(settings.target_date, "%Y-%m-%d").date()
        days = max(1, (target - now().date()).days + 1)
        return max(
            1, math.ceil(max(0, settings.target_prs - await self.total()) / days)
        )

    async def gate(self) -> str | None:
        """Alasan untuk tidak jalan sekarang, atau None kalau boleh."""
        if self.paused:
            return "paused"
        if self.streak >= settings.max_fail_streak:
            self.paused = True
            log("auto_pause", streak=self.streak)
            return "auto-pause"
        t = now()
        if not self.in_window(t):
            return "luar jendela"
        if await self.total() >= settings.target_prs:
            return "target tercapai"
        if await store.count_today() >= self.cap():
            return "kuota harian"
        if await store.count_since(t - timedelta(hours=1)) >= settings.max_pr_per_hour:
            return "kuota per jam"
        last = await store.last_start()
        if last and (t - last).total_seconds() < settings.min_gap_s:
            return "jeda minimum"
        return None

    async def sleep_for(self) -> int:
        reason = await self.gate()
        t = now()
        if reason in ("paused", "auto-pause"):
            return 120
        if reason == "target tercapai":
            return 3600
        if reason == "kuota harian":
            nxt = (t + timedelta(days=1)).replace(
                hour=settings.window_start_hour, minute=0, second=0, microsecond=0
            )
            return max(600, int((nxt - t).total_seconds()))
        if reason == "luar jendela":
            nxt = t.replace(
                hour=settings.window_start_hour, minute=0, second=0, microsecond=0
            )
            if nxt <= t:
                nxt += timedelta(days=1)
            return max(300, int((nxt - t).total_seconds()) + 30)
        if reason in ("kuota per jam", "jeda minimum"):
            return 240
        done = await store.count_today()
        left = max(1, min(await self.need_today(), self.cap()) - done)
        end = t.replace(
            hour=settings.window_end_hour, minute=0, second=0, microsecond=0
        )
        base = (end - t).total_seconds() / left
        return int(
            max(
                settings.min_gap_s,
                min(1800, base * __import__("random").uniform(0.75, 1.25)),
            )
        )

    # ---------- satu PR ----------
    async def run_once(self, dry_run: bool = False) -> dict:
        dry_run = settings.dry_run or dry_run
        async with self.lock:
            reason = await self.gate()
            if reason:
                return {"ok": True, "skip": reason}

            path, transform, commit, title, body = recipes.build()
            branch = f"bot/{now().strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(2)}"
            run_id = await store.create(branch, path)

            if dry_run:
                await store.set_status(run_id, "dry_run")
                log("dry_run", run=run_id, branch=branch, path=path, title=title)
                return {"ok": True, "dry": True, "path": path, "title": title}

            pr_no = None
            try:
                sha = await self.gh.head_sha()  # selalu dari main terbaru
                await self.gh.branch(branch, sha)
                old = await self.gh.read_text(path, branch)
                await self.gh.write_text(path, transform(old), commit, branch)
                pr = await self.gh.create_pr(branch, title, body)
                pr_no = pr["number"]
                await store.set_status(run_id, "opened", pr_number=pr_no)
                log("opened", run=run_id, pr=pr_no, path=path)

                if await self._merge(pr_no, pr["head"]["sha"]):
                    await store.set_status(
                        run_id, "merged", merged_at=now().isoformat()
                    )
                    await store.kv_set("total", str(await self.total()))
                    self.streak = 0
                    log("merged", run=run_id, pr=pr_no, total=await self.total())
                    await self.gh.drop_branch(branch)
                    return {"ok": True, "pr": pr_no, "path": path}

                await store.set_status(run_id, "failed", error="merge ditolak")
                self.streak += 1
                return {"ok": False, "pr": pr_no, "error": "merge ditolak"}
            except Exception as exc:
                msg = str(exc)[:400]
                await store.set_status(run_id, "failed", error=msg)
                self.streak += 1
                log("error", run=run_id, error=msg)
                if pr_no:
                    await self.gh.close_pr(pr_no)
                await self.gh.drop_branch(branch)
                return {"ok": False, "error": msg}

    async def _merge(self, number: int, sha: str) -> bool:
        for attempt in range(5):
            if await self.gh.merge(number, sha):
                return True
            await asyncio.sleep(3 + attempt * 2)
            fresh = await self.gh.pr(number)
            if fresh and fresh.get("merged"):
                return True
            if fresh and fresh.get("state") == "closed":
                return False
        return False

    # ---------- daur hidup ----------
    async def recover(self) -> None:
        open_runs = await store.open_runs()
        if open_runs:
            self.paused = True
        for r in open_runs:
            log(
                "recovery_required",
                run=r["id"],
                pr=r["pr_number"],
                branch=r["branch"],
                action="manual_review",
            )

    async def loop(self) -> None:
        log(
            "boot",
            total=await self.total(),
            target=settings.target_prs,
            cap=self.cap(),
            dry=settings.dry_run,
        )
        while True:
            try:
                await asyncio.sleep(await self.sleep_for())
                if now().timestamp() - self.last_sync > 21600:
                    self.last_sync = now().timestamp()
                    found = await self.gh.search_merged()
                    if found > int(await store.kv_get("total", "0")):
                        await store.kv_set("total", str(found))
                        log("reconcile", total=found)
                await self.run_once(dry_run=settings.dry_run)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log("loop_error", error=str(exc)[:400])
                await asyncio.sleep(90)
