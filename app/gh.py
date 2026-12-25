import asyncio
import base64
import time
from collections import deque

import httpx

from .config import settings


class Bucket:
    """Token bucket geser: maks N request pembuat-konten per 3600 detik."""

    def __init__(self, per_hour: int) -> None:
        self.per_hour = per_hour
        self.stamps: deque[float] = deque()
        self.lock = asyncio.Lock()

    def used(self) -> int:
        cutoff = time.monotonic() - 3600
        while self.stamps and self.stamps[0] < cutoff:
            self.stamps.popleft()
        return len(self.stamps)

    async def take(self) -> None:
        while True:
            async with self.lock:
                if self.used() < self.per_hour:
                    self.stamps.append(time.monotonic())
                    return
                wait = 3600 - (time.monotonic() - self.stamps[0]) + 1
            await asyncio.sleep(min(wait, 120))


class GH:
    def __init__(self) -> None:
        self.repo = f"/repos/{settings.owner}/{settings.repo}"
        self.bucket = Bucket(settings.content_budget_per_hour)
        self.http = httpx.AsyncClient(
            base_url=settings.api_base,
            timeout=30.0,
            headers={
                "Authorization": f"Bearer {settings.gh_token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "shark-bot",
            },
        )

    async def close(self) -> None:
        await self.http.aclose()

    @staticmethod
    def _wait(r: httpx.Response) -> int:
        if "retry-after" in r.headers:
            return min(900, max(1, int(r.headers["retry-after"])))
        if r.headers.get("x-ratelimit-remaining") == "0":
            return min(
                900,
                max(
                    1,
                    int(r.headers.get("x-ratelimit-reset", "0")) - int(time.time()) + 3,
                ),
            )
        return 60

    async def _req(
        self, method: str, path: str, write: bool = False, **kw
    ) -> httpx.Response:
        if write:
            await self.bucket.take()
        for attempt in range(4):
            r = await self.http.request(method, path, **kw)
            throttled = r.status_code in (403, 429) and (
                "retry-after" in r.headers
                or r.headers.get("x-ratelimit-remaining") == "0"
            )
            if throttled and attempt < 3:
                await asyncio.sleep(self._wait(r))
                continue
            return r
        return r

    # ---- baca ----
    async def head_sha(self) -> str:
        r = await self._req("GET", f"{self.repo}/git/ref/heads/{settings.base_branch}")
        r.raise_for_status()
        return r.json()["object"]["sha"]

    async def read_text(self, path: str, ref: str) -> str | None:
        r = await self._req("GET", f"{self.repo}/contents/{path}", params={"ref": ref})
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return base64.b64decode(r.json()["content"]).decode()

    async def pr(self, number: int) -> dict | None:
        r = await self._req("GET", f"{self.repo}/pulls/{number}")
        return r.json() if r.status_code == 200 else None

    async def search_merged(self) -> int:
        r = await self._req(
            "GET",
            "/search/issues",
            params={
                "q": f"repo:{settings.owner}/{settings.repo} is:pr is:merged",
                "per_page": 1,
            },
        )
        return int(r.json().get("total_count", 0)) if r.status_code == 200 else 0

    # ---- tulis ----
    async def branch(self, name: str, sha: str) -> None:
        r = await self._req(
            "POST",
            f"{self.repo}/git/refs",
            write=True,
            json={"ref": f"refs/heads/{name}", "sha": sha},
        )
        r.raise_for_status()

    async def drop_branch(self, name: str) -> None:
        await self._req("DELETE", f"{self.repo}/git/refs/heads/{name}", write=True)

    async def write_text(self, path: str, text: str, message: str, ref: str) -> None:
        sha = None
        g = await self._req("GET", f"{self.repo}/contents/{path}", params={"ref": ref})
        if g.status_code == 200:
            sha = g.json()["sha"]
        body = {
            "message": message,
            "branch": ref,
            "content": base64.b64encode(text.encode()).decode(),
        }
        if sha:
            body["sha"] = sha
        r = await self._req(
            "PUT", f"{self.repo}/contents/{path}", write=True, json=body
        )
        r.raise_for_status()

    async def create_pr(self, head: str, title: str, body: str) -> dict:
        r = await self._req(
            "POST",
            f"{self.repo}/pulls",
            write=True,
            json={
                "title": title,
                "body": body,
                "head": head,
                "base": settings.base_branch,
            },
        )
        r.raise_for_status()
        pr = r.json()
        await self._req(
            "POST",
            f"{self.repo}/issues/{pr['number']}/labels",
            write=True,
            json={"labels": [settings.label]},
        )
        return pr

    async def merge(self, number: int, sha: str) -> bool:
        r = await self._req(
            "PUT",
            f"{self.repo}/pulls/{number}/merge",
            write=True,
            json={"merge_method": settings.merge_method, "sha": sha},
        )
        return r.status_code == 200 and bool(r.json().get("merged"))

    async def close_pr(self, number: int) -> None:
        await self._req(
            "PATCH", f"{self.repo}/pulls/{number}", write=True, json={"state": "closed"}
        )
