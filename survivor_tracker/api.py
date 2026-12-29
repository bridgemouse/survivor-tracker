import re
from pathlib import Path
from typing import Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi import Path as PathParam
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import bios, current, db, faces, game, photos, records, scrape, spoiler, viewers
from .refresh import RefreshJob
from .wiki import WikiClient

Status = Literal["unwatched", "in_progress", "watched"]

# Which person a device is. Picking a name is identification, not security: see viewers.py.
COOKIE = "viewer"
COOKIE_AGE = 365 * 24 * 3600
ID_LIMIT = 10 ** 12  # far past any real row, and well inside what SQLite can hold
VIEWER_STATUS = {"bad_name": 422, "name_taken": 409, "no_such_household": 404, "owner": 409}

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


class SessionBody(BaseModel):
    """Either an existing person, or a new name and the household to join (none: their own)."""
    viewer_id: Optional[int] = Field(None, ge=1, le=ID_LIMIT)
    name: str = ""
    join: Optional[int] = Field(None, ge=1, le=ID_LIMIT)


class Choice(BaseModel):
    """A tribe, one player, or two players (for a step that two players won)."""
    tribe: Optional[str] = None
    person: Optional[str] = None
    people: Optional[list[str]] = Field(None, max_length=2)


class VoteBody(BaseModel):
    episode: int
    step: str
    choice: Choice


class StepsBody(BaseModel):
    """The curveball switches; one left out stays as it is."""
    episode: int
    no_reward: Optional[bool] = None
    nobody_home: Optional[bool] = None
    add: Optional[Literal["immunity", "tribal", "fire", "final"]] = None
    remove_last: Optional[bool] = None
    two_winners: Optional[list[str]] = Field(None, max_length=10)


class EpisodeOnly(BaseModel):
    episode: int


class FinishStepBody(BaseModel):
    """A step finished. The result is read from the data when it has one; otherwise these are what was seen."""
    episode: int
    step: str = Field(max_length=20)
    tribes: list[str] = Field([], max_length=40)
    people: list[str] = Field([], max_length=40)


class ResultBody(BaseModel):
    # Far more than a season has, and small enough that a request cannot pile up rows.
    episode: int
    tribes: list[str] = Field([], max_length=40)
    people: list[str] = Field([], max_length=40)
    exits: list[str] = Field([], max_length=40)
    reward_tribes: list[str] = Field([], max_length=40)
    reward_people: list[str] = Field([], max_length=40)
    winner: Optional[str] = None


def require_json(request: Request):
    # A JSON content type forces a CORS preflight, so other websites cannot make the change.
    if not request.headers.get("content-type", "").startswith("application/json"):
        raise HTTPException(415, "send Content-Type: application/json")


def remember(response, viewer_id):
    # Not marked Secure: the app is also served over plain http.
    response.set_cookie(COOKIE, str(viewer_id), max_age=COOKIE_AGE, path="/", httponly=True, samesite="lax")


def read_viewer(request, conn):
    """The person this device says it is, or None."""
    value = request.cookies.get(COOKIE, "")
    return viewers.get(conn, int(value)) if re.fullmatch("[0-9]{1,12}", value) else None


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

    def household(request: Request, conn=Depends(get_conn)):
        """Whose watched list this request is about. Every route that depends on one asks here."""
        # The Claude tools have no cookie; they speak for the first household, and only for it.
        if request.headers.get("x-household") == str(db.FIRST_HOUSEHOLD):
            return db.FIRST_HOUSEHOLD
        viewer = read_viewer(request, conn)
        if viewer is None:
            raise HTTPException(401, "who_are_you")
        return viewer["household_id"]

    def owner(mine=Depends(household)):
        if mine != db.FIRST_HOUSEHOLD:
            raise HTTPException(403, "owner_only")

    @app.get("/api/session")
    def get_session(request: Request, response: Response, conn=Depends(get_conn)):
        viewer = read_viewer(request, conn)
        if viewer:
            remember(response, viewer["id"])  # each visit starts the year again
            viewer["admin"] = viewer["household_id"] == db.FIRST_HOUSEHOLD
        return {"viewer": viewer, "households": viewers.households(conn)}

    @app.post("/api/session", dependencies=[Depends(require_json)])
    def start_session(body: SessionBody, response: Response, conn=Depends(get_conn)):
        if body.viewer_id is not None:
            viewer = viewers.get(conn, body.viewer_id)
            if viewer is None:
                raise HTTPException(404, "no_such_viewer")
        else:
            try:
                viewer = viewers.add(conn, body.name, body.join)
            except viewers.ViewerError as exc:
                raise HTTPException(VIEWER_STATUS[exc.code], exc.code) from None
            response.status_code = 201
        remember(response, viewer["id"])
        return viewer

    @app.delete("/api/session")
    def end_session(response: Response):
        response.delete_cookie(COOKIE, path="/")
        return {"ok": True}

    @app.delete("/api/viewers/{viewer_id}", dependencies=[Depends(owner)])
    def remove_viewer(request: Request, viewer_id: int = PathParam(ge=1, le=ID_LIMIT), conn=Depends(get_conn)):
        me = read_viewer(request, conn)
        if me and me["id"] == viewer_id:
            raise HTTPException(409, "not_yourself")
        try:
            removed = viewers.remove(conn, viewer_id)
        except viewers.ViewerError as exc:
            raise HTTPException(VIEWER_STATUS[exc.code], exc.code) from None
        if not removed:
            raise HTTPException(404, "no_such_viewer")
        return {"ok": True}

    @app.get("/api/seasons")
    def list_seasons(
        status: Optional[Status] = None,
        theme: Optional[str] = None,
        from_: Optional[int] = Query(None, alias="from"),
        to: Optional[int] = None,
        conn=Depends(get_conn),
        mine=Depends(household),
    ):
        seasons = spoiler.list_seasons(conn, mine, status=status, theme=theme, from_=from_, to=to)
        for s in seasons:
            if scrape.logo_path(images_dir, s["number"]).exists():
                s["logo"] = f"/img/logos/{s['number']}.png"
            if "winner_image" in s:
                crop = faces.face_path(images_dir, s["winner_image"].rsplit("/", 1)[1])
                if crop.exists():
                    s["winner_image"] = f"/img/faces/{crop.name}"
        return seasons

    @app.get("/api/seasons/{number}")
    def get_season(number: int, conn=Depends(get_conn), mine=Depends(household)):
        season = spoiler.get_season(conn, mine, number)
        if season is None:
            raise HTTPException(404, "season not found")
        if scrape.logo_path(images_dir, number).exists():
            season["logo"] = f"/img/logos/{number}.png"
        return season

    @app.put("/api/seasons/{number}/status")
    def put_status(number: int, body: StatusBody, conn=Depends(get_conn), mine=Depends(household)):
        if spoiler.season_summary(conn, mine, number) is None:
            raise HTTPException(404, "season not found")
        db.set_status(conn, number, body.status, household=mine)
        return spoiler.season_summary(conn, mine, number)

    @app.get("/api/seasons/{number}/whos-who")
    def get_whos_who(number: int, episode: Optional[int] = Query(None, ge=1, le=1000), conn=Depends(get_conn),
                     mine=Depends(household)):
        try:
            data = spoiler.whos_who(conn, mine, number, episode)
        except spoiler.EpisodeError as exc:
            raise episode_refusal(exc) from None
        if data is None:
            raise HTTPException(404, "season not found")
        return data

    @app.get("/api/seasons/{number}/story")
    def get_story(number: int, episode: Optional[int] = Query(None, ge=1, le=1000), conn=Depends(get_conn),
                  mine=Depends(household)):
        try:
            data = spoiler.story(conn, mine, number, episode)
        except spoiler.EpisodeError as exc:
            raise episode_refusal(exc) from None
        if data is None:
            raise HTTPException(404, "season not found")
        return data

    @app.get("/api/seasons/{number}/scores")
    def get_scores(number: int, episode: Optional[int] = Query(None, ge=1, le=1000), conn=Depends(get_conn),
                   mine=Depends(household)):
        try:
            data = spoiler.scores(conn, mine, number, episode)
        except spoiler.EpisodeError as exc:
            raise episode_refusal(exc) from None
        if data is None:
            raise HTTPException(404, "season not found")
        return data

    @app.put("/api/seasons/{number}/episode")
    def put_episode(number: int, body: EpisodeBody, conn=Depends(get_conn), mine=Depends(household)):
        try:
            result = spoiler.set_episode(conn, mine, number, body.episode, body.confirm)
        except spoiler.EpisodeError as exc:
            raise episode_refusal(exc) from None
        if result is None:
            raise HTTPException(404, "season not found")
        return result

    def game_board(conn, request, mine, number):
        viewer = read_viewer(request, conn)
        try:
            data = game.board(conn, mine, viewer["id"] if viewer else None, number)
        except spoiler.EpisodeError as exc:
            raise episode_refusal(exc) from None
        if data is None:
            raise HTTPException(404, "season not found")
        return data

    def play(move):
        try:
            move()
        except spoiler.EpisodeError as exc:
            raise episode_refusal(exc) from None
        except game.GameError as exc:
            raise HTTPException(422 if exc.code in ("not_offered", "no_such_step", "outcome_needed", "two_needed") else 409, exc.code) from None

    @app.get("/api/seasons/{number}/game")
    def get_game(request: Request, number: int, conn=Depends(get_conn), mine=Depends(household)):
        return game_board(conn, request, mine, number)

    def person_of(request, conn, mine):
        """The signed-in person. The Claude tools have no cookie, so they cannot play."""
        viewer = read_viewer(request, conn)
        if viewer is None or viewer["household_id"] != mine:
            raise HTTPException(403, "no_viewer")
        return viewer

    @app.get("/api/score")
    def get_overall_score(conn=Depends(get_conn), mine=Depends(household)):
        return game.overall(conn, mine)

    @app.get("/api/records")
    def get_records(request: Request, spoilers: Literal["on", "off"] = "on", conn=Depends(get_conn),
                    mine=Depends(household)):
        """The record book. With spoilers on, only seasons the household has watched count. Asking for them off needs
        a signed-in person, so the Claude tools and the CLI cannot spoil anyone."""
        reveal = spoilers == "off"
        if reveal:
            person_of(request, conn, mine)
        data = spoiler.record_data(conn, mine, reveal)
        return {"revealed": reveal, "seasons": len(data["seasons"]), "total_seasons": data["total_seasons"],
                **records.build(data)}

    @app.put("/api/seasons/{number}/vote")
    def put_vote(request: Request, number: int, body: VoteBody, conn=Depends(get_conn), mine=Depends(household)):
        viewer = person_of(request, conn, mine)
        game_board(conn, request, mine, number)
        play(lambda: game.vote(conn, mine, viewer["id"], number, body.episode, body.step, body.choice.model_dump()))
        return game_board(conn, request, mine, number)

    @app.put("/api/seasons/{number}/steps")
    def put_steps(request: Request, number: int, body: StepsBody, conn=Depends(get_conn), mine=Depends(household)):
        person_of(request, conn, mine)
        game_board(conn, request, mine, number)
        play(lambda: game.set_curveballs(conn, mine, number, body.episode, body.no_reward, body.nobody_home,
                                         body.add, body.remove_last, body.two_winners))
        return game_board(conn, request, mine, number)

    @app.put("/api/seasons/{number}/undo")
    def put_undo(request: Request, number: int, conn=Depends(get_conn), mine=Depends(household)):
        person_of(request, conn, mine)
        game_board(conn, request, mine, number)
        play(lambda: game.undo(conn, mine, number))
        return game_board(conn, request, mine, number)

    @app.put("/api/seasons/{number}/finish-step")
    def put_finish_step(request: Request, number: int, body: FinishStepBody, conn=Depends(get_conn),
                        mine=Depends(household)):
        person_of(request, conn, mine)
        game_board(conn, request, mine, number)
        play(lambda: game.finish_step(conn, mine, number, body.episode, body.step,
                                      {"tribes": body.tribes, "people": body.people}))
        return game_board(conn, request, mine, number)

    @app.put("/api/seasons/{number}/result")
    def put_result(request: Request, number: int, body: ResultBody, conn=Depends(get_conn),
                   mine=Depends(household)):
        person_of(request, conn, mine)
        game_board(conn, request, mine, number)
        play(lambda: game.result(conn, mine, number, body.episode, body.tribes, body.people, body.exits,
                                 body.reward_tribes, body.reward_people, body.winner))
        return game_board(conn, request, mine, number)

    @app.get("/api/roads")
    def roads(conn=Depends(get_conn), mine=Depends(household)):
        return spoiler.roads(conn, mine)

    @app.get("/api/search")
    def search(q: str = "", conn=Depends(get_conn), mine=Depends(household)):
        return spoiler.search_people(conn, mine, q)

    @app.get("/api/people/{person_key}/bio")
    def person_bio(person_key: str, season: int, reveal: bool = False, conn=Depends(get_conn),
                   mine=Depends(household)):
        def load(person_id, wiki_title):
            return bios.load_wikitext(conn, wiki, person_id, wiki_title)

        result = spoiler.get_bio(conn, mine, person_key, season, load, reveal=reveal)
        if result is None:
            raise HTTPException(404, "bio not found")
        return result

    @app.get("/api/people/{person_key}/photo")
    def person_photo(person_key: str, season: int, conn=Depends(get_conn), mine=Depends(household)):
        row = spoiler.viewable_appearance(conn, mine, person_key, season)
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

    @app.post("/api/refresh/current", dependencies=[Depends(owner)])
    def start_current_refresh(request: Request):
        if not request.headers.get("content-type", "").startswith("application/json"):
            return JSONResponse({"detail": "send Content-Type: application/json"}, status_code=415)
        if not job.start(lambda: run_current(True)):
            return JSONResponse({"detail": "refresh already running"}, status_code=409)
        return JSONResponse({"started": True}, status_code=202)

    @app.post("/api/refresh", dependencies=[Depends(owner)])
    def start_refresh(request: Request):
        # A JSON content type forces a CORS preflight, so other websites cannot trigger a refresh.
        if not request.headers.get("content-type", "").startswith("application/json"):
            return JSONResponse({"detail": "send Content-Type: application/json"}, status_code=415)
        if not job.start():
            return JSONResponse({"detail": "refresh already running"}, status_code=409)
        return JSONResponse({"started": True}, status_code=202)

    @app.get("/api/refresh/status", dependencies=[Depends(owner)])
    def refresh_status(conn=Depends(get_conn)):
        return {**job.status(), "last_refresh_at": db.get_meta(conn, "last_refresh_at"),
                "current": current.status(conn)}

    app.mount("/img", StaticFiles(directory=str(images_dir)), name="img")
    if frontend_dir and Path(frontend_dir).is_dir():
        app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")
    return app
