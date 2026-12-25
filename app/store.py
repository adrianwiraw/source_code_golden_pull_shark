import aiosqlite
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .config import settings

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS runs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  day TEXT NOT NULL,
  branch TEXT NOT NULL UNIQUE,
  pr_number INTEGER,
  path TEXT,
  status TEXT NOT NULL,
  error TEXT,
  created_at TEXT NOT NULL,
  merged_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_day ON runs(day);
CREATE INDEX IF NOT EXISTS idx_created ON runs(created_at);
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


def now() -> datetime:
    return datetime.now(ZoneInfo(settings.tz))


def today() -> str:
    return now().strftime("%Y-%m-%d")


@asynccontextmanager
async def _db() -> AsyncIterator[aiosqlite.Connection]:
    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        yield db


async def init() -> None:
    async with _db() as db:
        await db.executescript(SCHEMA)
        await db.commit()


async def kv_get(key: str, default: str = "") -> str:
    async with _db() as db:
        async with db.execute("SELECT value FROM kv WHERE key=?", (key,)) as cur:
            row = await cur.fetchone()
    return row["value"] if row else default


async def kv_set(key: str, value: str) -> None:
    async with _db() as db:
        await db.execute(
            "INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        await db.commit()


async def merged_count() -> int:
    async with _db() as db:
        async with db.execute(
            "SELECT COUNT(*) c FROM runs WHERE status='merged'"
        ) as cur:
            row = await cur.fetchone()
    return int(row["c"])


async def count_since(ts: datetime) -> int:
    async with _db() as db:
        async with db.execute(
            "SELECT COUNT(*) c FROM runs WHERE created_at>=?", (ts.isoformat(),)
        ) as cur:
            row = await cur.fetchone()
    return int(row["c"])


async def count_today() -> int:
    async with _db() as db:
        async with db.execute(
            "SELECT COUNT(*) c FROM runs WHERE day=?", (today(),)
        ) as cur:
            row = await cur.fetchone()
    return int(row["c"])


async def last_start() -> datetime | None:
    async with _db() as db:
        async with db.execute(
            "SELECT created_at FROM runs ORDER BY id DESC LIMIT 1"
        ) as cur:
            row = await cur.fetchone()
    return datetime.fromisoformat(row["created_at"]) if row else None


async def create(branch: str, path: str) -> int:
    async with _db() as db:
        cur = await db.execute(
            "INSERT INTO runs(day,branch,path,status,created_at) VALUES(?,?,?,'started',?)",
            (today(), branch, path, now().isoformat()),
        )
        await db.commit()
        return int(cur.lastrowid)


async def set_status(run_id: int, status: str, **f) -> None:
    cols = ["status=?"]
    vals: list = [status]
    for k, v in f.items():
        cols.append(f"{k}=?")
        vals.append(v)
    vals.append(run_id)
    async with _db() as db:
        await db.execute(f"UPDATE runs SET {','.join(cols)} WHERE id=?", vals)
        await db.commit()


async def open_runs() -> list[dict]:
    async with _db() as db:
        async with db.execute(
            "SELECT * FROM runs WHERE status IN ('started','opened') AND created_at>?",
            ((now() - timedelta(days=2)).isoformat(),),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def recent(limit: int = 60) -> list[dict]:
    async with _db() as db:
        async with db.execute(
            "SELECT * FROM runs ORDER BY id DESC LIMIT ?", (limit,)
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]
