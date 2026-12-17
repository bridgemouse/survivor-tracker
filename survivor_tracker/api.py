from pathlib import Path
from typing import Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import bios, current, db, faces, photos, scrape, spoiler
from .refresh import RefreshJob
from .wiki import WikiClient

Status = Literal["unwatched", "in_progress", "watched"]

# Scripts, styles, images and fonts all come from this server. Inline styles carry tribe colours.
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                               "font-src 'self' data:; frame-ancestors 'none'; base-uri 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


class StatusBody(BaseModel):
    status: Status


class EpisodeBody(BaseModel):
    episode: int
    confirm: bool = False


def episode_refusal(exc):
    return HTTPException(422 if exc.code == "no_such_episode" else 409, exc.code)


def create_app(db_path, images_dir, frontend_dir=None, runner=None, meta_path="seasons_meta.yaml", wiki=None,
               current_runner=None):
    images_dir = Path(images_dir)
    images_dir.mkdir(parents=True, exist_ok=True)
    boot = db.connect(db_path)
    db.init(boot)
    boot.close()

    if runner is None:
        def runner():
            # `job` is bound below; the closure only runs after create_app has finished
            return scrape.run_default(db_path, images_dir, meta_path,
                                      progress=lambda m: job.set_progress(m))
    job = RefreshJob(runner)
    wiki = wiki or WikiClient()

    app = FastAPI(title="Survivor Tracker", docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def no_store_for_api(request: Request, call_next):
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/healthz")
    def healthz():
        return {"ok": True}

    def get_conn():
        conn = db.connect(db_path)
        try:
            yield conn
        finally:
            conn.close()

    @app.get("/api/seasons")
    def list_seasons(
        status: Optional[Status] = None,
        theme: Optional[str] = None,
        from_: Optional[int] = Query(None, alias="from"),
        to: Optional[int] = None,
        conn=Depends(get_conn),
    ):
        seasons = spoiler.list_seasons(conn, status=status, theme=theme, from_=from_, to=to)
        for s in seasons:
            if scrape.logo_path(images_dir, s["number"]).exists():
                s["logo"] = f"/img/logos/{s['number']}.png"
            if "winner_image" in s:
                crop = faces.face_path(images_dir, s["winner_image"].rsplit("/", 1)[1])
                if crop.exists():
                    s["winner_image"] = f"/img/faces/{crop.name}"
        return seasons

    @app.get("/api/seasons/{number}")
    def get_season(number: int, conn=Depends(get_conn)):
        season = spoiler.get_season(conn, number)
        if season is None:
            raise HTTPException(404, "season not found")
        if scrape.logo_path(images_dir, number).exists():
            season["logo"] = f"/img/logos/{number}.png"
        return season

    @app.put("/api/seasons/{number}/status")
    def put_status(number: int, body: StatusBody, conn=Depends(get_conn)):
        if spoiler.season_summary(conn, number) is None:
            raise HTTPException(404, "season not found")
        db.set_status(conn, number, body.status)
        return spoiler.season_summary(conn, number)

    @app.get("/api/seasons/{number}/whos-who")
    def get_whos_who(number: int, conn=Depends(get_conn)):
        try:
            data = spoiler.whos_who(conn, number)
        except spoiler.EpisodeError as exc:
            raise episode_refusal(exc) from None
        if data is None:
            raise HTTPException(404, "season not found")
        return data

    @app.get("/api/seasons/{number}/story")
    def get_story(number: int, conn=Depends(get_conn)):
        try:
            data = spoiler.story(conn, number)
        except spoiler.EpisodeError as exc:
            raise episode_refusal(exc) from None
        if data is None:
            raise HTTPException(404, "season not found")
        return data

    @app.get("/api/seasons/{number}/scores")
    def get_scores(number: int, conn=Depends(get_conn)):
        try:
            data = spoiler.scores(conn, number)
        except spoiler.EpisodeError as exc:
            raise episode_refusal(exc) from None
        if data is None:
            raise HTTPException(404, "season not found")
        return data

    @app.put("/api/seasons/{number}/episode")
    def put_episode(number: int, body: EpisodeBody, conn=Depends(get_conn)):
        try:
            result = spoiler.set_episode(conn, number, body.episode, body.confirm)
        except spoiler.EpisodeError as exc:
            raise episode_refusal(exc) from None
        if result is None:
            raise HTTPException(404, "season not found")
        return result

    @app.get("/api/roads")
    def roads(conn=Depends(get_conn)):
        return spoiler.roads(conn)

    @app.get("/api/search")
    def search(q: str = "", conn=Depends(get_conn)):
        return spoiler.search_people(conn, q)

    @app.get("/api/people/{person_key}/bio")
    def person_bio(person_key: str, season: int, reveal: bool = False, conn=Depends(get_conn)):
        def load(person_id, wiki_title):
            return bios.load_wikitext(conn, wiki, person_id, wiki_title)

        result = spoiler.get_bio(conn, person_key, season, load, reveal=reveal)
        if result is None:
            raise HTTPException(404, "bio not found")
        return result

    @app.get("/api/people/{person_key}/photo")
    def person_photo(person_key: str, season: int, conn=Depends(get_conn)):
        row = spoiler.viewable_appearance(conn, person_key, season)
        if row is None:
            raise HTTPException(404, "photo not found")
        path = photos.full_photo(
            images_dir, wiki, row["appearance_key"], season,
            lambda: bios.load_wikitext(conn, wiki, row["person_id"], row["wiki_title"]),
        )
        if path is None:
            raise HTTPException(404, "photo not found")
        return FileResponse(path)

    def run_current(force):
        if current_runner is not None:
            return current_runner(force)
        return current.update_current_default(db_path, images_dir, meta_path, force=force, progress=job.set_progress)

    # The server's daily check; it shares the one refresh slot with the buttons.
    def check_current():
        conn = db.connect(db_path)
        try:
            if not conn.execute("SELECT 1 FROM seasons LIMIT 1").fetchone():
                return None  # nothing to update until the first Refresh data
        finally:
            conn.close()
        return job.start(lambda: run_current(False))

    app.state.check_current = check_current

    @app.post("/api/refresh/current")
    def start_current_refresh(request: Request):
        if not request.headers.get("content-type", "").startswith("application/json"):
            return JSONResponse({"detail": "send Content-Type: application/json"}, status_code=415)
        if not job.start(lambda: run_current(True)):
            return JSONResponse({"detail": "refresh already running"}, status_code=409)
        return JSONResponse({"started": True}, status_code=202)

    @app.post("/api/refresh")
    def start_refresh(request: Request):
        # A JSON content type forces a CORS preflight, so other websites cannot trigger a refresh.
        if not request.headers.get("content-type", "").startswith("application/json"):
            return JSONResponse({"detail": "send Content-Type: application/json"}, status_code=415)
        if not job.start():
            return JSONResponse({"detail": "refresh already running"}, status_code=409)
        return JSONResponse({"started": True}, status_code=202)

    @app.get("/api/refresh/status")
    def refresh_status(conn=Depends(get_conn)):
        return {**job.status(), "last_refresh_at": db.get_meta(conn, "last_refresh_at"),
                "current": current.status(conn)}

    app.mount("/img", StaticFiles(directory=str(images_dir)), name="img")
    if frontend_dir and Path(frontend_dir).is_dir():
        app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")
    return app
