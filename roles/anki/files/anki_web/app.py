"""Browser UI for IIAB's Anki sync server.

The sync server owns the authoritative collections and holds an exclusive
SQLite lock on them, so this app keeps a small local "shadow" collection per
user and talks to the sync server over the normal Anki sync protocol on the
loopback interface. That keeps the web UI and desktop/mobile clients in sync
without ever opening the server's database files directly.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html as html_lib
import logging
import math
import os
import re
import secrets
import tempfile
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from functools import wraps
from pathlib import Path
from typing import Any, Iterator

from flask import (
    Flask,
    abort,
    current_app,
    flash,
    make_response,
    redirect,
    render_template,
    request,
    send_file,
    send_from_directory,
    session,
    url_for,
)
from werkzeug.exceptions import NotFound

from anki import import_export_pb2
from anki.collection import Collection
from anki.sync import SyncAuth

logger = logging.getLogger(__name__)

# SyncCollectionResponse.ChangesRequired values (stable wire enum).
SYNC_NO_CHANGES = 0
SYNC_NORMAL_SYNC = 1
SYNC_FULL_SYNC = 2
SYNC_FULL_DOWNLOAD = 3
SYNC_FULL_UPLOAD = 4

PHC_PATTERN = re.compile(r"^\$(pbkdf2-sha(?:256|512))\$([^$]+)\$([^$]+)\$([^$]+)$")
HTML_TAG_PATTERN = re.compile(r"<[^>]*>")
SOUND_TAG_PATTERN = re.compile(r"\[sound:[^\]]+\]")
WHITESPACE_PATTERN = re.compile(r"\s+")
FORMAT_CHAR_PATTERN = re.compile("[\u2066-\u2069\u200b-\u200d\ufeff]")


class AnkiWebError(Exception):
    """Base error shown to the user."""


class SyncServiceError(AnkiWebError):
    """The local Anki sync server could not be reached or rejected a sync."""


@dataclass(frozen=True)
class SyncUser:
    name: str
    env_value: str
    secret: str
    hashed: bool
    hkey: str


def load_users(environ: dict[str, str]) -> dict[str, SyncUser]:
    users: dict[str, SyncUser] = {}
    hashed = "PASSWORDS_HASHED" in environ
    index = 1
    while True:
        key = f"SYNC_USER{index}"
        value = environ.get(key)
        if value is None:
            break
        if ":" not in value:
            raise ValueError(f"{key} must be in 'username:password' format")
        name, secret = value.split(":", 1)
        if (
            not name
            or "/" in name
            or "\\" in name
            or "\x00" in name
            or name in {".", ".."}
        ):
            raise ValueError(f"{key} has an invalid username: {name!r}")
        users[name] = SyncUser(
            name=name,
            env_value=value,
            secret=secret,
            hashed=hashed,
            hkey=hashlib.sha1(value.encode("utf-8")).hexdigest(),
        )
        index += 1
    if not users:
        raise ValueError("No SYNC_USER1 env var is set")
    return users


def _b64decode_phc(value: str) -> bytes:
    padded = value + "=" * (-len(value) % 4)
    try:
        return base64.b64decode(padded, validate=True)
    except Exception:
        return base64.urlsafe_b64decode(padded)


def verify_password(user: SyncUser, password: str) -> bool:
    if not user.hashed:
        return hmac.compare_digest(user.secret, password)
    match = PHC_PATTERN.match(user.secret)
    if not match:
        return False
    algorithm, params_text, salt_text, hash_text = match.groups()
    params = dict(
        part.split("=", 1) for part in params_text.split(",") if "=" in part
    )
    try:
        rounds = int(params.get("i", "10000"))
        salt = _b64decode_phc(salt_text)
        expected = _b64decode_phc(hash_text)
    except Exception:
        return False
    if rounds <= 0 or not expected:
        return False
    digest = "sha512" if algorithm == "pbkdf2-sha512" else "sha256"
    actual = hashlib.pbkdf2_hmac(
        digest, password.encode("utf-8"), salt, rounds, dklen=len(expected)
    )
    return hmac.compare_digest(actual, expected)


def load_or_create_secret(path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        pass
    secret = secrets.token_urlsafe(48)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return path.read_text(encoding="utf-8").strip()
    with os.fdopen(fd, "w", encoding="utf-8") as secret_file:
        secret_file.write(secret)
    return secret


class PrefixMiddleware:
    """Teach Flask the URL prefix that nginx strips before proxying."""

    def __init__(self, wsgi_app: Any, prefix: str) -> None:
        self.wsgi_app = wsgi_app
        self.prefix = prefix.rstrip("/")

    def __call__(self, environ: dict[str, Any], start_response: Any) -> Any:
        if self.prefix:
            path = environ.get("PATH_INFO", "")
            if path == self.prefix or path.startswith(self.prefix + "/"):
                environ["PATH_INFO"] = path[len(self.prefix) :] or "/"
            environ["SCRIPT_NAME"] = self.prefix
        return self.wsgi_app(environ, start_response)


class AppState:
    def __init__(
        self,
        users: dict[str, SyncUser],
        *,
        data_dir: Path,
        sync_endpoint: str,
        media_sync_interval: float,
        secret_key: str,
    ) -> None:
        self.users = users
        self.data_dir = data_dir
        self.sync_endpoint = sync_endpoint
        self.media_sync_interval = media_sync_interval
        self.secret_key = secret_key
        self._locks_guard = threading.Lock()
        self._user_locks: dict[str, threading.RLock] = {}
        self._media_sync_at: dict[str, float] = {}

    def media_token(self, username: str) -> str:
        return hmac.new(
            self.secret_key.encode("utf-8"),
            f"anki-web-media:{username}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def user_lock(self, username: str) -> threading.RLock:
        with self._locks_guard:
            return self._user_locks.setdefault(username, threading.RLock())

    def shadow_dir(self, username: str) -> Path:
        return self.data_dir / username

    def media_dir(self, username: str) -> Path:
        return self.shadow_dir(username) / "collection.media"

    def auth_for(self, user: SyncUser) -> SyncAuth:
        return SyncAuth(hkey=user.hkey, endpoint=self.sync_endpoint)


def full_sync(col: Collection, auth: SyncAuth, *, upload: bool) -> None:
    try:
        col.close_for_full_sync()
        col.full_upload_or_download(auth=auth, server_usn=None, upload=upload)
    except Exception as exc:
        logger.exception("full Anki sync failed (upload=%s)", upload)
        raise SyncServiceError(
            "The Anki sync server could not complete a full "
            f"{'upload' if upload else 'download'}."
        ) from exc
    finally:
        if col.db is None:
            try:
                col.reopen(after_full_sync=True)
            except Exception:
                logger.exception("could not reopen shadow collection after full sync")


def sync_collection(
    col: Collection,
    state: AppState,
    user: SyncUser,
    *,
    write: bool,
    dirty_marker: Path,
) -> None:
    auth = state.auth_for(user)
    try:
        output = col.sync_collection(auth, sync_media=False)
        required = int(output.required)
        if required == SYNC_FULL_UPLOAD:
            full_sync(col, auth, upload=True)
        elif required == SYNC_FULL_DOWNLOAD:
            full_sync(col, auth, upload=write or dirty_marker.exists())
        elif required == SYNC_FULL_SYNC:
            full_sync(col, auth, upload=write or dirty_marker.exists())
        elif required not in (SYNC_NO_CHANGES, SYNC_NORMAL_SYNC):
            logger.warning("unexpected Anki sync requirement: %s", required)
    except SyncServiceError:
        raise
    except Exception as exc:
        logger.exception("collection sync failed for %s", user.name)
        raise SyncServiceError(
            "Could not sync with the local Anki sync server. "
            "Check that the anki service is running."
        ) from exc


def sync_media(
    col: Collection,
    state: AppState,
    user: SyncUser,
    *,
    force: bool = False,
) -> None:
    now = time.monotonic()
    last = state._media_sync_at.get(user.name)
    if not force and last is not None and now - last < state.media_sync_interval:
        return
    try:
        # Backend.sync_media() runs in a background thread; wait for it so the
        # collection is not closed before files finish uploading/downloading.
        col.sync_media(state.auth_for(user))
        deadline = time.monotonic() + 120
        while col.media_sync_status().active:
            if time.monotonic() > deadline:
                raise TimeoutError("media sync timed out")
            time.sleep(0.05)
    except Exception:
        logger.exception("media sync failed for %s", user.name)
        return
    state._media_sync_at[user.name] = now


@contextmanager
def user_collection(
    state: AppState,
    user: SyncUser,
    *,
    write: bool = False,
    sync_media_now: bool = False,
    force_media: bool = False,
) -> Iterator[Collection]:
    with state.user_lock(user.name):
        shadow_dir = state.shadow_dir(user.name)
        os.makedirs(shadow_dir, mode=0o700, exist_ok=True)
        media_dir = state.media_dir(user.name)
        os.makedirs(media_dir, mode=0o700, exist_ok=True)
        dirty_marker = shadow_dir / ".dirty"
        col = Collection(str(shadow_dir / "collection.anki2"))
        error: BaseException | None = None
        try:
            sync_collection(
                col, state, user, write=False, dirty_marker=dirty_marker
            )
            if dirty_marker.exists():
                dirty_marker.unlink(missing_ok=True)
            if sync_media_now or force_media:
                sync_media(col, state, user, force=force_media)
            if write:
                dirty_marker.touch()
            yield col
        except BaseException as exc:
            error = exc
            raise
        finally:
            try:
                if write and error is None:
                    sync_collection(
                        col, state, user, write=True, dirty_marker=dirty_marker
                    )
                    dirty_marker.unlink(missing_ok=True)
                    sync_media(col, state, user, force=True)
            finally:
                try:
                    col.close()
                except Exception:
                    logger.exception("could not close shadow collection")


def login_required(view: Any) -> Any:
    @wraps(view)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        state = current_app.extensions["anki_web"]
        if current_user(state) is None:
            if request.method == "GET":
                return redirect(url_for("login"))
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def current_user(state: AppState) -> SyncUser | None:
    username = session.get("username")
    if not username:
        return None
    return state.users.get(username)


def csrf_token() -> str:
    token = session.get("_csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf"] = token
    return token


def plain_text(value: str) -> str:
    text = SOUND_TAG_PATTERN.sub(" ", value)
    text = HTML_TAG_PATTERN.sub(" ", text)
    text = html_lib.unescape(text)
    return WHITESPACE_PATTERN.sub(" ", text).strip()


def clean_interval_label(label: str) -> str:
    return FORMAT_CHAR_PATTERN.sub("", label).strip()


def list_decks(col: Collection) -> list[dict[str, Any]]:
    return [{"id": deck.id, "name": deck.name} for deck in col.decks.all_names_and_ids()]


def list_notetypes(col: Collection) -> list[dict[str, Any]]:
    return [
        {"id": model["id"], "name": model["name"]} for model in col.models.all()
    ]


def deck_rows(col: Collection) -> list[dict[str, Any]]:
    tree = col.sched.deck_due_tree()
    rows: list[dict[str, Any]] = []

    def walk(node: Any) -> None:
        for child in node.children:
            try:
                full_name = col.decks.name(child.deck_id)
            except Exception:
                full_name = child.name
            rows.append(
                {
                    "id": child.deck_id,
                    "name": full_name,
                    "level": child.level,
                    "new": child.new_count,
                    "learning": child.learn_count,
                    "review": child.review_count,
                    "total": child.total_including_children,
                    "direct_total": child.total_in_deck,
                }
            )
            walk(child)

    walk(tree)
    return rows


def card_document(card_html: str, media_base: str) -> str:
    escaped_base = html_lib.escape(media_base, quote=True)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<base href="{escaped_base}">
<style>
html, body {{ margin: 0; padding: 0; background: transparent; }}
body {{ min-height: 1px; overflow-wrap: anywhere; }}
img, video {{ max-width: 100%; height: auto; }}
</style>
</head>
<body>
{card_html}
<script>
(function () {{
  function sendHeight() {{
    var height = Math.ceil(document.documentElement.getBoundingClientRect().height);
    if (height > 0) {{
      window.parent.postMessage({{ type: "anki-web-height", height: height }}, "*");
    }}
  }}
  window.addEventListener("load", sendHeight);
  window.addEventListener("resize", sendHeight);
  if (window.ResizeObserver) {{
    new ResizeObserver(sendHeight).observe(document.documentElement);
  }}
  setTimeout(sendHeight, 150);
  setTimeout(sendHeight, 600);
}})();
</script>
</body>
</html>"""


def media_base_url(state: AppState, user: SyncUser) -> str:
    return (
        request.script_root.rstrip("/")
        + "/media-token/"
        + state.media_token(user.name)
        + "/"
    )


def get_card_or_404(col: Collection, card_id: int) -> Any:
    try:
        card = col.get_card(card_id)
    except Exception:
        abort(404)
    if not card.id:
        abort(404)
    return card


def get_note_or_404(col: Collection, note_id: int) -> Any:
    try:
        note = col.get_note(note_id)
    except Exception:
        abort(404)
    if not note.id:
        abort(404)
    return note


def create_app(environ: dict[str, str] | None = None) -> Flask:
    env = dict(os.environ if environ is None else environ)
    users = load_users(env)
    data_dir = Path(env.get("ANKI_WEB_DATA") or env.get("SYNC_BASE") or ".").resolve()
    sync_base = Path(env.get("SYNC_BASE", data_dir)).resolve()
    if "ANKI_WEB_DATA" not in env:
        data_dir = sync_base / ".web"
    sync_endpoint = env.get("ANKI_SYNC_ENDPOINT", "http://127.0.0.1:27701/")
    if not sync_endpoint.endswith("/"):
        sync_endpoint += "/"
    url_prefix = env.get("ANKI_URL_PREFIX", "").rstrip("/")
    max_megs = int(env.get("ANKI_WEB_MAX_UPLOAD_MEGS", "100"))
    media_interval = float(env.get("ANKI_WEB_MEDIA_SYNC_INTERVAL", "30"))

    data_dir.mkdir(parents=True, exist_ok=True)
    secret_key = load_or_create_secret(data_dir / ".session-secret")
    state = AppState(
        users,
        data_dir=data_dir,
        sync_endpoint=sync_endpoint,
        media_sync_interval=media_interval,
        secret_key=secret_key,
    )

    app = Flask(__name__)
    app.secret_key = secret_key
    app.config.update(
        MAX_CONTENT_LENGTH=max(1, max_megs) * 1024 * 1024,
        SESSION_COOKIE_NAME="anki_web_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_PATH=url_prefix if url_prefix else "/",
    )
    app.extensions["anki_web"] = state
    app.wsgi_app = PrefixMiddleware(app.wsgi_app, url_prefix)

    @app.before_request
    def check_csrf() -> None:
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            token = request.form.get("csrf_token") or request.headers.get(
                "X-CSRF-Token", ""
            )
            expected = session.get("_csrf", "")
            if not token or not expected or not hmac.compare_digest(token, expected):
                abort(400, description="Invalid or missing CSRF token.")

    @app.context_processor
    def inject_template_globals() -> dict[str, Any]:
        user = current_user(state)
        return {
            "csrf_token": csrf_token,
            "current_username": user.name if user else None,
            "sync_url": request.host_url.rstrip("/")
            + request.script_root.rstrip("/")
            + "/",
        }

    @app.errorhandler(SyncServiceError)
    def handle_sync_error(error: SyncServiceError) -> Any:
        return (
            render_template("error.html", error=str(error)),
            503,
        )

    @app.errorhandler(413)
    def handle_too_large(_error: Any) -> Any:
        return (
            render_template(
                "error.html",
                error=f"Upload is too large. The maximum size is {max_megs} MB.",
            ),
            413,
        )

    @app.errorhandler(403)
    @app.errorhandler(400)
    @app.errorhandler(404)
    def handle_http_error(error: Any) -> Any:
        return (
            render_template(
                "error.html",
                error=getattr(error, "description", str(error)),
            ),
            error.code,
        )

    @app.route("/login", methods=["GET", "POST"])
    def login() -> Any:
        if current_user(state) is not None:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            user = state.users.get(username)
            if user is not None and verify_password(user, password):
                session.clear()
                session["username"] = username
                flash("Signed in.", "success")
                return redirect(url_for("dashboard"))
            flash("Invalid username or password.", "error")
        return render_template("login.html")

    @app.post("/logout")
    @login_required
    def logout() -> Any:
        session.clear()
        flash("Signed out.", "success")
        return redirect(url_for("login"))

    @app.get("/")
    @login_required
    def dashboard() -> Any:
        user = current_user(state)
        assert user is not None
        with user_collection(state, user, sync_media_now=True) as col:
            rows = deck_rows(col)
            total_counts = col.sched.counts()
        return render_template(
            "dashboard.html",
            decks=rows,
            counts={
                "new": total_counts[0],
                "learning": total_counts[1],
                "review": total_counts[2],
            },
        )

    @app.post("/sync-now")
    @login_required
    def sync_now() -> Any:
        user = current_user(state)
        assert user is not None
        with user_collection(state, user, force_media=True):
            pass
        flash("Synced with the Anki sync server.", "success")
        return redirect(url_for("dashboard"))

    @app.get("/study")
    @login_required
    def study() -> Any:
        user = current_user(state)
        assert user is not None
        requested_deck = request.args.get("deck", type=int)
        with user_collection(state, user, sync_media_now=True) as col:
            deck_ids = {deck["id"] for deck in list_decks(col)}
            deck_id = requested_deck or session.get("deck_id")
            if deck_id not in deck_ids:
                deck_id = col.decks.get_current_id()
            if deck_id not in deck_ids:
                deck_id = col.decks.id("Default")
            session["deck_id"] = deck_id
            col.decks.select(deck_id)
            deck_name = col.decks.name(deck_id)
            counts = col.sched.counts()
            card = col.sched.getCard()
            if card is None:
                return render_template(
                    "study_done.html",
                    deck_id=deck_id,
                    deck_name=deck_name,
                    counts=counts,
                )
            return render_template(
                "study_question.html",
                card_id=card.id,
                deck_id=deck_id,
                deck_name=deck_name,
                counts=counts,
                card_doc=card_document(
                    card.question(), media_base_url(state, user)
                ),
            )

    @app.get("/study/card/<int:card_id>")
    @login_required
    def study_card(card_id: int) -> Any:
        user = current_user(state)
        assert user is not None
        deck_id = request.args.get("deck", type=int) or session.get("deck_id")
        with user_collection(state, user, sync_media_now=True) as col:
            card = get_card_or_404(col, card_id)
            if deck_id is None:
                deck_id = card.did
            deck_name = col.decks.name(deck_id) if deck_id else ""
            labels: list[str] = []
            for ease in (1, 2, 3, 4):
                try:
                    label = clean_interval_label(col.sched.nextIvlStr(card, ease))
                except Exception:
                    label = ""
                labels.append(label)
            return render_template(
                "study_answer.html",
                card_id=card.id,
                deck_id=deck_id,
                deck_name=deck_name,
                counts=col.sched.counts(),
                card_doc=card_document(
                    card.answer(), media_base_url(state, user)
                ),
                interval_labels=labels,
            )

    @app.post("/study/answer")
    @login_required
    def study_answer() -> Any:
        user = current_user(state)
        assert user is not None
        card_id = request.form.get("card_id", type=int)
        deck_id = request.form.get("deck_id", type=int)
        rating = request.form.get("rating", type=int)
        if not card_id or rating not in (1, 2, 3, 4):
            abort(400)
        with user_collection(state, user, write=True) as col:
            card = get_card_or_404(col, card_id)
            card.start_timer()
            try:
                col.sched.answerCard(card, rating)
            except Exception:
                logger.exception("could not answer card %s", card_id)
                flash("Could not save that answer. Please try again.", "error")
        return redirect(url_for("study", deck=deck_id) if deck_id else url_for("study"))

    def serve_user_media(user: SyncUser, filename: str) -> Any:
        directory = state.media_dir(user.name)
        try:
            return send_from_directory(directory, filename, max_age=60 * 60 * 24 * 30)
        except NotFound:
            with user_collection(state, user, force_media=True):
                pass
            try:
                return send_from_directory(
                    directory, filename, max_age=60 * 60 * 24 * 30
                )
            except NotFound:
                abort(404)

    @app.get("/media/<path:filename>")
    @login_required
    def media(filename: str) -> Any:
        user = current_user(state)
        assert user is not None
        return serve_user_media(user, filename)

    @app.get("/media-token/<token>/<path:filename>")
    def media_token(token: str, filename: str) -> Any:
        # Card iframes are sandboxed into an opaque origin, so cookies are not
        # reliably sent for their subresources. This unguessable token lets
        # those iframes load the signed-in user's media without a cookie.
        user = None
        for candidate in state.users.values():
            if hmac.compare_digest(token, state.media_token(candidate.name)):
                user = candidate
                break
        if user is None:
            abort(404)
        return serve_user_media(user, filename)

    @app.get("/browse")
    @login_required
    def browse() -> Any:
        user = current_user(state)
        assert user is not None
        query = request.args.get("q", "").strip()
        page = max(request.args.get("page", 1, type=int), 1)
        per_page = 25
        search_error = None
        with user_collection(state, user) as col:
            try:
                note_ids = col.find_notes(query)
            except Exception:
                search_error = "Invalid search query."
                note_ids = []
            total = len(note_ids)
            pages = max(1, math.ceil(total / per_page))
            page = min(page, pages)
            start = (page - 1) * per_page
            notes = []
            for note_id in note_ids[start : start + per_page]:
                note = col.get_note(note_id)
                model = col.models.get(note.mid)
                fields = [
                    (name, plain_text(value)[:160])
                    for name, value in zip(note.keys(), note.fields)
                ]
                notes.append(
                    {
                        "id": note.id,
                        "notetype": model["name"] if model else "",
                        "tags": note.tags,
                        "fields": fields,
                    }
                )
        return render_template(
            "browse.html",
            query=query,
            notes=notes,
            total=total,
            page=page,
            pages=pages,
            search_error=search_error,
        )

    @app.route("/notes/new", methods=["GET", "POST"])
    @login_required
    def note_new() -> Any:
        user = current_user(state)
        assert user is not None
        if request.method == "POST":
            notetype_id = request.form.get("notetype_id", type=int) or 0
            deck_id = request.form.get("deck_id", type=int) or 0
            with user_collection(state, user, write=True) as col:
                model = col.models.get(notetype_id)
                deck_ids = {deck["id"] for deck in list_decks(col)}
                errors = []
                if model is None:
                    errors.append("Please choose a note type.")
                if deck_id not in deck_ids:
                    errors.append("Please choose a deck.")
                fields = []
                if model is not None:
                    fields = [
                        request.form.get(f"field_{index}", "")
                        for index in range(len(model["flds"]))
                    ]
                    if not fields[0].strip():
                        errors.append("The first field cannot be empty.")
                if not errors and model is not None:
                    note = col.new_note(model)
                    for index, value in enumerate(fields):
                        note.fields[index] = value
                    note.tags = request.form.get("tags", "").split()
                    col.add_note(note, deck_id)
                    flash("Note added.", "success")
                    return redirect(url_for("note_edit", note_id=note.id))
                for message in errors:
                    flash(message, "error")
                return render_template(
                    "note_form.html",
                    mode="new",
                    notetypes=list_notetypes(col),
                    decks=list_decks(col),
                    notetype_id=notetype_id,
                    deck_id=deck_id,
                    field_names=[
                        field["name"] for field in model["flds"]
                    ] if model else [],
                    field_values=fields,
                    tags=request.form.get("tags", ""),
                )

        notetype_id = request.args.get("notetype_id", type=int)
        deck_id = request.args.get("deck_id", type=int) or session.get("deck_id")
        with user_collection(state, user) as col:
            notetypes = list_notetypes(col)
            decks = list_decks(col)
            deck_ids = {deck["id"] for deck in decks}
            if deck_id not in deck_ids:
                deck_id = decks[0]["id"] if decks else 0
            model = col.models.get(notetype_id) if notetype_id else None
            if model is None and notetypes and notetype_id is None:
                model = None
            field_names = (
                [field["name"] for field in model["flds"]] if model else []
            )
            selected_notetype = model["id"] if model else (notetype_id or 0)
        return render_template(
            "note_form.html",
            mode="new",
            notetypes=notetypes,
            decks=decks,
            notetype_id=selected_notetype,
            deck_id=deck_id,
            field_names=field_names,
            field_values=[],
            tags="",
        )

    @app.route("/notes/<int:note_id>/edit", methods=["GET", "POST"])
    @login_required
    def note_edit(note_id: int) -> Any:
        user = current_user(state)
        assert user is not None
        if request.method == "POST":
            with user_collection(state, user, write=True) as col:
                note = get_note_or_404(col, note_id)
                model = col.models.get(note.mid)
                if model is None:
                    abort(404)
                for index in range(len(model["flds"])):
                    note.fields[index] = request.form.get(f"field_{index}", "")
                note.tags = request.form.get("tags", "").split()
                col.update_note(note)
            flash("Note updated.", "success")
            return redirect(url_for("note_edit", note_id=note_id))

        with user_collection(state, user) as col:
            note = get_note_or_404(col, note_id)
            model = col.models.get(note.mid)
            if model is None:
                abort(404)
            field_names = [field["name"] for field in model["flds"]]
            field_values = list(note.fields)
            tags = " ".join(note.tags)
            notetype_name = model["name"]
        return render_template(
            "note_form.html",
            mode="edit",
            note_id=note_id,
            notetype_name=notetype_name,
            field_names=field_names,
            field_values=field_values,
            tags=tags,
        )

    @app.post("/notes/<int:note_id>/delete")
    @login_required
    def note_delete(note_id: int) -> Any:
        user = current_user(state)
        assert user is not None
        with user_collection(state, user, write=True) as col:
            get_note_or_404(col, note_id)
            col.remove_notes([note_id])
        flash("Note deleted.", "success")
        return redirect(url_for("browse"))

    @app.get("/transfer")
    @login_required
    def transfer() -> Any:
        return render_template("transfer.html")

    @app.post("/import")
    @login_required
    def import_package() -> Any:
        user = current_user(state)
        assert user is not None
        uploaded = request.files.get("package")
        if uploaded is None or not uploaded.filename:
            flash("Choose an .apkg or .colpkg file to import.", "error")
            return redirect(url_for("transfer"))
        suffix = Path(uploaded.filename).suffix.lower()
        if suffix not in {".apkg", ".colpkg"}:
            flash("Only .apkg and .colpkg files can be imported.", "error")
            return redirect(url_for("transfer"))
        fd, temp_path = tempfile.mkstemp(suffix=suffix, prefix="anki-web-import-")
        os.close(fd)
        try:
            uploaded.save(temp_path)
            with user_collection(
                state, user, write=True, force_media=True
            ) as col:
                options = import_export_pb2.ImportAnkiPackageOptions(
                    merge_notetypes=True,
                    with_scheduling=True,
                    with_deck_configs=True,
                )
                request_proto = import_export_pb2.ImportAnkiPackageRequest(
                    package_path=temp_path,
                    options=options,
                )
                col.import_anki_package(request_proto)
            flash("Package imported.", "success")
        except SyncServiceError:
            raise
        except Exception:
            logger.exception("package import failed for %s", user.name)
            flash("Could not import that package. Is it a valid Anki file?", "error")
        finally:
            try:
                os.unlink(temp_path)
            except OSError:
                pass
        return redirect(url_for("transfer"))

    @app.post("/export")
    @login_required
    def export_package() -> Any:
        user = current_user(state)
        assert user is not None
        fd, temp_path = tempfile.mkstemp(suffix=".colpkg", prefix="anki-web-export-")
        os.close(fd)
        try:
            with user_collection(state, user) as col:
                col.export_collection_package(temp_path, include_media=True, legacy=False)
            response = send_file(
                temp_path,
                as_attachment=True,
                download_name=f"{user.name}-anki.colpkg",
                mimetype="application/octet-stream",
                max_age=0,
            )

            @response.call_on_close
            def cleanup() -> None:
                try:
                    os.unlink(temp_path)
                except OSError:
                    pass

            return response
        except BaseException:
            try:
                os.unlink(temp_path)
            except OSError:
                pass
            raise

    return app
