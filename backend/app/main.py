import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.auth import seed_initial_data
from app.db import async_session_factory, init_db
from app.engines.simulator import (
    drain_background_tasks,
    run_demo_simulator,
    warm_ring_buffer,
)
from app.routers import ask, auth, chat, matches, predictions, ws

FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await init_db()
    async with async_session_factory() as db:
        await seed_initial_data(db)
    await warm_ring_buffer("demo")

    stop_event = asyncio.Event()
    sim_task = asyncio.create_task(run_demo_simulator(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        sim_task.cancel()
        try:
            await sim_task
        except asyncio.CancelledError:
            pass
        await drain_background_tasks()


app = FastAPI(title="Krikbuzz Live", lifespan=lifespan)

app.include_router(auth.router)
app.include_router(matches.router)
app.include_router(predictions.router)
app.include_router(chat.router)
app.include_router(ask.router)
app.include_router(ws.router)


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    async def spa_fallback(full_path: str):
        if full_path.startswith("api/") or full_path == "api" or full_path == "ws":
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (FRONTEND_DIST / full_path).resolve()
        if (
            full_path
            and candidate.is_file()
            and str(candidate).startswith(str(FRONTEND_DIST.resolve()))
        ):
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
