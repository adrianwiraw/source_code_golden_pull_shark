import asyncio
import hmac
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException

from . import store
from .config import settings
from .engine import Engine, log
from .gh import GH

gh: GH
eng: Engine


@asynccontextmanager
async def lifespan(_: FastAPI):
    global gh, eng
    await store.init()
    gh = GH()
    eng = Engine(gh)
    await eng.recover()
    found = await gh.search_merged()
    if found > int(await store.kv_get("total", "0")):
        await store.kv_set("total", str(found))
    task = asyncio.create_task(eng.loop())
    yield
    task.cancel()
    await gh.close()


app = FastAPI(title="shark-bot", lifespan=lifespan)


@app.get("/health")
async def health():
    return {"ok": True}


def require_api_token(authorization: str | None = Header(default=None)) -> None:
    if not settings.api_token:
        raise HTTPException(status_code=503, detail="API token belum dikonfigurasi")
    scheme, separator, token = (authorization or "").partition(" ")
    if (
        not separator
        or scheme.lower() != "bearer"
        or not hmac.compare_digest(token, settings.api_token)
    ):
        raise HTTPException(
            status_code=401,
            detail="Bearer token tidak valid atau tidak ada",
            headers={"WWW-Authenticate": "Bearer"},
        )


@app.get("/status", dependencies=[Depends(require_api_token)])
async def status():
    total = await eng.total()
    return {
        "total": total,
        "target": settings.target_prs,
        "sisa": max(0, settings.target_prs - total),
        "hari_ini": f"{await store.count_today()}/{min(await eng.need_today(), eng.cap())}",
        "jam_terakhir": await store.count_since(
            __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
        ),
        "bucket": f"{gh.bucket.used()}/{settings.content_budget_per_hour}",
        "paused": eng.paused,
        "streak": eng.streak,
        "gate": await eng.gate(),
        "dry_run": settings.dry_run,
        "estimasi_hari": round(max(0, settings.target_prs - total) / eng.cap(), 1),
    }


@app.post("/run", dependencies=[Depends(require_api_token)])
async def run(dry_run: bool = False):
    return await eng.run_once(dry_run=dry_run)


@app.post("/pause", dependencies=[Depends(require_api_token)])
async def pause():
    eng.paused = True
    log("manual_pause")
    return {"paused": True}


@app.post("/resume", dependencies=[Depends(require_api_token)])
async def resume():
    eng.paused = False
    eng.streak = 0
    log("manual_resume")
    return {"paused": False}


@app.get("/runs", dependencies=[Depends(require_api_token)])
async def runs(limit: int = 60):
    return await store.recent(limit)
