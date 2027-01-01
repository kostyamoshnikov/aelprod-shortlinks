import asyncio
import base64
import csv
import hashlib
import hmac
import io
import json
import logging
import os
import re
import secrets
import sqlite3
import tempfile
from contextlib import asynccontextmanager, closing, contextmanager, suppress
from datetime import datetime, timedelta, timezone
from html import escape
from ipaddress import ip_address
from pathlib import Path
from string import Template
from time import time
from urllib.parse import parse_qs, unquote, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.fernet import Fernet, InvalidToken
import personal
from starlette.applications import Starlette
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles


ROOT = Path(__file__).resolve().parent
SITE = "https://aelita-production.ru"
AELITA_HOST = urlsplit(SITE).hostname
SHORT_DOMAIN = "https://aelprod.ru"
AMVERA_HOST = "aelprod-aelita-production.msk1.amvera.tech"
AMVERA_ORIGIN = f"https://{AMVERA_HOST}"
MSK = ZoneInfo("Europe/Moscow")
RETENTION_DAYS = 365
CHANNELS = {
    "telegram": "Telegram",
    "vk": "ВКонтакте",
    "print": "Афиша / печатный QR",
    "email": "Рассылка",
    "partner": "Партнёр",
    "site": "Сайт",
    "other": "Другое",
}
LINK_KINDS = {
    "aelita": "Ссылка Аэлиты",
    "external": "Внешняя ссылка",
}
CODE = re.compile(r"[a-z0-9][a-z0-9-]{0,47}")
DNS_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
NUMERIC_HOST_LABEL = re.compile(r"(?:[0-9]+|0x[0-9a-f]*)")
LOCAL_SUFFIXES = (".local", ".localhost", ".internal", ".lan", ".home.arpa")
RESERVED = {"admin", "api", "assets", "check", "healthz", "privacy", "robots", "support"}
BOT = re.compile(r"bot\b|crawler|spider|slack-imgproxy|facebookexternalhit|"
                 r"preview|headlesschrome|curl/|wget/|python-requests|python-httpx", re.I)
SAFE_PATH = re.compile(r"/[A-Za-z0-9/._~-]*")
ALLOWED_QUERY = {"utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term"}
PRIVATE_SEGMENTS = {"account", "admin", "api", "auth", "go", "login", "out", "redirect", "reset"}
TRACKING_TAG = re.compile(r"[\w.-]{1,120}")
CLICKER_TAG = re.compile(r"[0-9a-fA-F]{8}")
PERFORMANCE_TAG = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,94}[a-z0-9])?")
ATTENDANCE_TAG = re.compile(r"offline|online")
CHECKOUT_PATHS = {"/tickets-buy", "/en/tickets-buy"}
PERIODS = {"7", "30", "90", "365"}
LOG = logging.getLogger("aelshort")
ADMIN_USER = "team"
ADMIN_COOKIE = "aelprod_admin_session"
ADMIN_SESSION_SECONDS = 12 * 60 * 60
ADMIN_SESSION = re.compile(r"v1\.([0-9]{1,12})\.[A-Za-z0-9_-]{32}\.[a-f0-9]{64}")
PUBLIC_LINKS_PER_MINUTE = 60
SHORT_CODE_LENGTH = 6
SHORT_CODE_ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789"


class PublicLinkLimitError(ValueError):
    pass


def configuration():
    origin = os.getenv("AELSHORT_ORIGIN", SHORT_DOMAIN).rstrip("/")
    if origin != SHORT_DOMAIN and not re.fullmatch(r"http://127\.0\.0\.1:\d{1,5}", origin):
        raise RuntimeError("AELSHORT_ORIGIN должен быть https://aelprod.ru или HTTP на 127.0.0.1 для теста")
    token = os.environ.get("AELSHORT_ADMIN_TOKEN", "")
    if token and not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token):
        raise RuntimeError("Задайте случайный AELSHORT_ADMIN_TOKEN длиной от 32 символов")
    journal_mode = os.environ.get("AELSHORT_SQLITE_JOURNAL_MODE", "WAL").upper()
    if journal_mode not in {"WAL", "DELETE"}:
        raise RuntimeError("AELSHORT_SQLITE_JOURNAL_MODE принимает WAL или DELETE")
    return {
        "crew_key": os.getenv("AELSHORT_CREW_PUBLIC_KEY", ""),
        "crew_bot": os.getenv("AELSHORT_CREW_BOT_ID", ""),
        "db": Path(os.environ.get("AELSHORT_DATABASE", ROOT / "data" / "links.sqlite3")),
        "origin": origin,
        "journal_mode": journal_mode,
        "auth": b"Basic " + base64.b64encode(f"{ADMIN_USER}:{token}".encode()) if token else None,
        "csrf": hmac.new(token.encode(), b"aelprod-admin-form-v1", hashlib.sha256).hexdigest() if token else None,
        "session_key": hmac.digest(token.encode(), b"aelprod-admin-session-v1", "sha256") if token else None,
    }


@contextmanager
def database(config, timeout=3.0):
    with closing(sqlite3.connect(config["db"], timeout=timeout)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        with conn:
            yield conn


def cutoff(days):
    return (datetime.now(MSK).date() - timedelta(days=days - 1)).isoformat()


def data_key(path, required):
    configured_key = os.environ.get("AELSHORT_DATA_KEY")
    if configured_key is not None:
        try:
            key = base64.b64decode(configured_key, altchars=b"-_", validate=True)
        except ValueError as exc:
            raise RuntimeError("Некорректный формат AELSHORT_DATA_KEY") from exc
    else:
        try:
            key = path.read_bytes()
        except FileNotFoundError:
            if required:
                raise RuntimeError("Отсутствует ключ зашифрованных ссылок")
            with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".url-key-", delete=False) as pending:
                tmp_path = Path(pending.name)
                try:
                    pending.write(secrets.token_bytes(32))
                    pending.flush()
                    os.fsync(pending.fileno())
                    try:
                        os.link(tmp_path, path)
                    except FileExistsError:
                        pass
                finally:
                    tmp_path.unlink()
            key = path.read_bytes()
    if len(key) != 32:
        raise RuntimeError("Ключ шифрования ссылок должен содержать 32 байта")
    return key


def destination_tag(config, destination):
    return hmac.digest(config["destination_index_key"], destination.encode("utf-8"), "sha256").hex()


def stored_destination(config, row):
    if row["destination_tag"] is None:
        return row["destination"]
    code, separator, destination = config["destination_cipher"].decrypt(
        row["destination"].encode("ascii")
    ).decode("utf-8").partition("\0")
    if not separator or code != row["code"]:
        raise InvalidToken
    return destination


def initialize(config):
    os.umask(0o077)
    config["db"].parent.mkdir(parents=True, exist_ok=True)
    with database(config) as conn:
        journal_mode = config["journal_mode"]
        applied_mode = conn.execute(f"PRAGMA journal_mode = {journal_mode}").fetchone()[0]
        if applied_mode.upper() != journal_mode:
            raise RuntimeError(f"SQLite не применила режим журнала {journal_mode}")
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS links (
                code TEXT PRIMARY KEY NOT NULL,
                destination TEXT NOT NULL,
                destination_tag TEXT,
                campaign TEXT NOT NULL,
                channel TEXT NOT NULL,
                placement TEXT NOT NULL,
                kind TEXT NOT NULL DEFAULT 'aelita' CHECK (kind IN ('aelita', 'external')),
                created_at TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
            );
            CREATE TABLE IF NOT EXISTS daily_clicks (
                code TEXT NOT NULL REFERENCES links(code),
                day TEXT NOT NULL,
                total INTEGER NOT NULL CHECK (total > 0),
                PRIMARY KEY (code, day)
            );
        """)
        stats_setup(conn)
        personal.initialize_book(conn)
        conn.execute("BEGIN IMMEDIATE")
        columns = {col["name"] for col in conn.execute("PRAGMA table_info(links)")}
        if "destination_tag" not in columns:
            conn.execute("ALTER TABLE links ADD COLUMN destination_tag TEXT")
        if "kind" not in columns:
            conn.execute("ALTER TABLE links ADD COLUMN kind TEXT NOT NULL DEFAULT 'aelita' "
                         "CHECK (kind IN ('aelita', 'external'))")
        if "short_code" not in columns:
            conn.execute("ALTER TABLE links ADD COLUMN short_code TEXT")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS links_short_code ON links(short_code)")
        conn.execute("CREATE INDEX IF NOT EXISTS links_destination_tag ON links(destination_tag)")
        conn.execute("CREATE INDEX IF NOT EXISTS links_legacy_destination ON links(destination) WHERE destination_tag IS NULL")
        sealed = conn.execute("SELECT code, destination, destination_tag FROM links WHERE destination_tag IS NOT NULL LIMIT 1").fetchone()
        key_path = config["db"].with_name(config["db"].name + ".key")
        key = data_key(key_path, required=sealed is not None)
        cipher_key = hmac.digest(key, b"aelprod/fernet/v1", "sha256")
        config["destination_cipher"] = Fernet(base64.urlsafe_b64encode(cipher_key))
        config["destination_index_key"] = hmac.digest(key, b"aelprod/destination-index/v1", "sha256")
        if sealed is not None:
            try:
                plaintext = stored_destination(config, sealed)
            except (InvalidToken, ValueError) as exc:
                raise RuntimeError("Ключ шифрования не подходит к существующей базе ссылок") from exc
            if not hmac.compare_digest(sealed["destination_tag"], destination_tag(config, plaintext)):
                raise RuntimeError("Ключ индекса не подходит к существующей базе ссылок")
    prune(config)


def prune(config):
    with database(config) as conn:
        personal.prune_books(conn, time())
        stats_cleanup(conn, int(time()))
        conn.execute("DELETE FROM daily_clicks WHERE day < ?", (cutoff(RETENTION_DAYS),))


async def prune_daily(config):
    while True:
        await asyncio.sleep(60 * 60)
        try:
            await run_in_threadpool(prune, config)
        except sqlite3.Error:
            LOG.error("Не удалось очистить старые суточные итоги")


@asynccontextmanager
async def lifespan(app):
    app.state.config = configuration()
    await run_in_threadpool(initialize, app.state.config)
    housekeeping = asyncio.create_task(prune_daily(app.state.config))
    try:
        yield
    finally:
        housekeeping.cancel()
        with suppress(asyncio.CancelledError):
            await housekeeping


def valid_code(code):
    return bool(CODE.fullmatch(code) and code not in RESERVED)


def approved_destination(value):
    if not value or len(value) > 1600 or "\\" in value or any(
        char.isspace() or ord(char) < 32 or 127 <= ord(char) <= 159 for char in value
    ):
        raise ValueError("Укажи полный публичный адрес с http:// или https://.")
    try:
        parts = urlsplit(value)
        host = parts.hostname or ""
        port = parts.port
    except ValueError as exc:
        raise ValueError("Проверь формат адреса назначения.") from exc
    if parts.scheme not in {"http", "https"} or not host or "@" in parts.netloc or port == 0:
        raise ValueError("Укажи публичный HTTP- или HTTPS-адрес без логина и пароля.")

    try:
        address = ip_address(host)
    except ValueError:
        try:
            ascii_host = host.encode("idna").decode("ascii").lower().removesuffix(".")
        except UnicodeError as exc:
            raise ValueError("Проверь доменное имя адреса назначения.") from exc
        labels = ascii_host.split(".")
        if ("[" in parts.netloc or "]" in parts.netloc or len(labels) < 2 or
                len(ascii_host) > 253 or ascii_host.endswith(LOCAL_SUFFIXES) or
                not all(DNS_LABEL.fullmatch(label) for label in labels) or
                NUMERIC_HOST_LABEL.fullmatch(labels[-1])):
            raise ValueError("Укажи адрес с публичным доменным именем.")
        if ascii_host in {urlsplit(SHORT_DOMAIN).hostname, AMVERA_HOST}:
            raise ValueError("Вставь исходный адрес вместо уже сокращённой ссылки Аэлиты.")
        if ascii_host == AELITA_HOST:
            return aelita_destination(parts)
        authority = ascii_host
    else:
        if "%" in host or not address.is_global or address.is_multicast:
            raise ValueError("Укажи публичный IP-адрес назначения.")
        if address.version == 6:
            expected = f"[{host}]"
            if parts.netloc.lower() != expected and not parts.netloc.lower().startswith(f"{expected}:"):
                raise ValueError("Проверь формат IPv6-адреса назначения.")
            authority = f"[{address}]"
        else:
            authority = str(address)

    if port is not None:
        authority += f":{port}"
    return urlunsplit((parts.scheme, authority, parts.path, parts.query, parts.fragment))


def aelita_destination(parts):
    if parts.scheme != "https" or parts.netloc.lower().removesuffix(".") != "aelita-production.ru" or parts.fragment:
        raise ValueError("Для сайта Аэлиты укажи HTTPS-адрес публичной страницы без фрагмента.")
    try:
        path = unquote(parts.path or "/", errors="strict")
        query = parse_qs(parts.query, keep_blank_values=True, max_num_fields=8, errors="strict")
    except ValueError as exc:
        raise ValueError("Проверь формат адреса назначения.") from exc
    segments = path.strip("/").lower().split("/")
    if (not SAFE_PATH.fullmatch(path) or "//" in path or
            any(part in PRIVATE_SEGMENTS or part in {".", ".."} for part in segments)):
        raise ValueError("Укажи адрес публичной страницы события или материала.")
    patterns = dict.fromkeys(ALLOWED_QUERY, TRACKING_TAG)
    patterns["clckid"] = CLICKER_TAG
    if path.rstrip("/") in CHECKOUT_PATHS:
        patterns.update(performance=PERFORMANCE_TAG, attendance=ATTENDANCE_TAG)
    for key, values in query.items():
        pattern = patterns.get(key)
        if pattern is None or len(values) != 1 or not pattern.fullmatch(values[0]):
            raise ValueError("Проверь параметры адреса: UTM, clckid или показ и формат покупки.")
    if "attendance" in query and "performance" not in query:
        raise ValueError("Чтобы выбрать формат покупки, добавь параметр performance.")
    return urlunsplit(("https", "aelita-production.ru", path,
                       urlencode([(key, vals[0]) for key, vals in query.items()]), ""))


def checked_code(value, origin, *, allow_query=True):
    raw = value.strip()
    if valid_code(raw):
        return raw
    if not raw or len(raw) > 1600:
        return None
    if raw.lower().startswith(("aelprod.ru/", f"{AMVERA_HOST}/")):
        raw = "https://" + raw
    try:
        parts = urlsplit(raw)
    except ValueError:
        return None
    authority = parts.netloc.lower().removesuffix(".")
    if parts.scheme not in {"https", "http"} or (
        authority not in {"aelprod.ru", AMVERA_HOST} and f"{parts.scheme}://{authority}" != origin
    ):
        return None
    code = parts.path.strip("/")
    if code == "check" and allow_query:
        # Decode one level of a copied verification page, with the same host checks.
        try:
            candidate = parse_qs(parts.query, max_num_fields=8).get("link", [""])[0]
        except ValueError:
            return None
        return checked_code(candidate, origin, allow_query=False)
    if code.startswith("check/"):
        code = code.removeprefix("check/").removesuffix("/stats")
    return code if valid_code(code) else None


def lookup(config, code):
    if not valid_code(code):
        return None
    with database(config) as conn:
        return conn.execute("SELECT * FROM links WHERE code = ? OR short_code = ?", (code, code)).fetchone()


def is_public_link(row):
    return row["kind"] == "external" and not row["campaign"] and not row["placement"]


def click_counts(request):
    if request.method != "GET":
        return False
    agent = request.headers.get("user-agent", "")
    purpose = " ".join(request.headers.get(name, "") for name in ("sec-purpose", "purpose", "x-purpose"))
    return bool(agent and not BOT.search(agent) and not re.search(r"prefetch|prerender|preview", purpose, re.I))


def add_click(config, code):
    day = datetime.now(MSK).date().isoformat()
    try:
        with database(config, timeout=0.25) as conn:
            conn.execute("""
                INSERT INTO daily_clicks (code, day, total)
                SELECT code, ?, 1 FROM links WHERE code = ? AND active = 1
                ON CONFLICT(code, day) DO UPDATE SET total = total + 1
            """, (day, code))
    except sqlite3.Error:
        LOG.warning("Один переход не попал в суточный итог")


def render(template, **values):
    return Template((ROOT / "templates" / f"{template}.html").read_text(encoding="utf-8")).substitute(values)


def page(title, body, code=200, *, robots="noindex,nofollow", scripts=""):
    return HTMLResponse(render("base", title=escape(title), body=body, robots=robots,
                               scripts=scripts, year=datetime.now(MSK).year), status_code=code)


def request_origin(request):
    host = request.headers.get("host", "").lower()
    if host in {AMVERA_HOST, f"{AMVERA_HOST}:443"}:
        return AMVERA_ORIGIN
    return request.app.state.config["origin"]


TOOLS = {"utm", "qr", "telegram", "links", "me"}
TG_PATHS = {"/telegram/", "/telegram.html", "/assets/telegram.html"}
PUBLIC_PAGES = TG_PATHS | {"/", "/utm/", "/qr/", "/links/"}


def home(request, *, address="", error="", status=200):
    mark = (ROOT / "templates" / "aelita-mark.html").read_text(encoding="utf-8")
    short_hosts = escape(f"{urlsplit(SHORT_DOMAIN).hostname} {AMVERA_HOST}")
    feedback_attributes = ' role="alert" data-state="error"' if error else ' role="status"'
    body = render("home", mark=mark, short_hosts=short_hosts, address=escape(address[:1600]),
                  feedback=escape(error), feedback_attributes=feedback_attributes,
                  invalid=' aria-invalid="true"' if error and status == 400 else "")
    scripts = ('<script defer src="/assets/home.js?v=10"></script>'
               '<script defer src="/assets/utm.js?v=12"></script>'
               '<script defer src="/assets/qrcode.js"></script>'
               '<script defer src="/assets/links.js"></script>')
    if request.url.path in TG_PATHS:
        scripts += '<script async id="tg-api" src="https://telegram.org/js/telegram-web-app.js"></script>'
    return page("AELITA Links 2.0", body, status,
                robots="index,follow" if status == 200 else "noindex,nofollow",
                scripts=scripts)


def utm_builder(request):
    return page("Генератор UTM-меток", render("utm", fields=render("utm-fields")),
                scripts=('<script defer src="/assets/utm.js?v=12"></script>'
                         '<script defer src="/assets/qrcode.js"></script>'
                         '<script defer src="/assets/links.js"></script>'))


QR_SCRIPTS = ('<script defer src="/assets/qrcode.js"></script>'
              '<script defer src="/assets/qr.js?v=12"></script>')


def privacy(request):
    return page("Статистика и данные", render("privacy"))


def verify(request):
    config = request.app.state.config
    raw = request.path_params.get("code", request.query_params.get("link", ""))
    code = checked_code(raw, request_origin(request))
    row = lookup(config, code) if code else None
    if row is None:
        return page("Ссылка не найдена", render("result", status="Проверка ссылки",
                    title="Ссылка не найдена", detail="Сверьте короткий адрес или код.",
                    target="", action=""), 404)
    is_external = row["kind"] == "external"
    is_public = is_public_link(row)
    status = LINK_KINDS["external"] if is_external else "Выпущена Аэлитой"
    if is_public:
        status = "Публичная ссылка"
    if not row["active"]:
        return page("Ссылка отключена", render("result", status=status,
                    title="Ссылка отключена", detail="Команда Аэлиты остановила переход по этой ссылке.",
                    target="", action=""), 410)
    try:
        destination = approved_destination(stored_destination(config, row))
    except (InvalidToken, ValueError):
        return PlainTextResponse("Переход временно недоступен.", status_code=503)
    title = "Внешняя короткая ссылка" if is_external else "Официальная ссылка"
    if is_public:
        title = "Короткая ссылка"
    created = request.query_params.get("shortened") == "1"
    if created:
        title = "Короткая ссылка готова"
    share_code = row["short_code"] or code
    target = render("public-share", share_code=escape(share_code), short=escape(f"{config['origin']}/{share_code}"))
    target += render("destination", address=escape(destination),
                     host=escape(urlsplit(destination).netloc), expanded="" if created else " open")
    action = (f'<a class="button secondary" href="/{code}">Перейти по ссылке <span aria-hidden="true">→</span></a>'
              f'<a href="{escape(destination)}" rel="noreferrer">Открыть напрямую</a>')
    if is_public and not row["short_code"] and len(code) > SHORT_CODE_LENGTH:
        action += (f'<form action="/api/shorten" method="post"><input type="hidden" name="link" value="{code}">'
                   '<button class="secondary" type="submit">Сделать короче</button></form>')
    detail = render("result", status=status, title=title, detail="", target=target, action=action)
    return page(title, detail + render("qr"), scripts=QR_SCRIPTS + '<script defer src="/assets/copy-link.js?v=10"></script>')


def redirect(request):
    config = request.app.state.config
    code = request.path_params["code"]
    row = lookup(config, code)
    # Look up legacy codes and aliases before resolving any public tool.
    if code in TOOLS and row is None:
        return RedirectResponse(f"/{code}/", status_code=307)
    if row is None or not row["active"]:
        return verify(request)
    try:
        destination = approved_destination(stored_destination(config, row))
    except (InvalidToken, ValueError):
        return PlainTextResponse("Переход временно недоступен.", status_code=503)
    count = BackgroundTask(add_click, config, row["code"]) if click_counts(request) else None
    return RedirectResponse(destination, status_code=302, background=count)


def session_signature(key, payload):
    return hmac.new(key, payload.encode("ascii"), hashlib.sha256).hexdigest()


def signed_admin_session(key):
    expires = int(time()) + ADMIN_SESSION_SECONDS
    payload = f"v1.{expires}.{secrets.token_urlsafe(24)}"
    return f"{payload}.{session_signature(key, payload)}"


def has_admin_session(request):
    key = request.app.state.config["session_key"]
    if key is None:
        return False
    ticket = request.cookies.get(ADMIN_COOKIE, "")
    match = ADMIN_SESSION.fullmatch(ticket)
    if match is None or int(match[1]) <= int(time()):
        return False
    payload, signature = ticket.rsplit(".", 1)
    return hmac.compare_digest(signature, session_signature(key, payload))


def login_page(message="", status=200):
    error = f'<p class="form-error" role="alert">{escape(message)}</p>' if message else ""
    return page("Вход в кабинет", render("login", username=ADMIN_USER, error=error), status)


def admin_unavailable():
    return page("Кабинет команды", render("result", status="Кабинет команды",
                title="Вход пока недоступен", detail="Доступ для команды ещё настраивается.",
                target="", action='<a href="/">Перейти к коротким ссылкам</a>'), 503)


def authorize(request):
    expected = request.app.state.config["auth"]
    if expected is None:
        return PlainTextResponse("Кабинет команды пока не настроен.", status_code=503)
    supplied = request.headers.get("authorization", "").encode()
    if hmac.compare_digest(supplied, expected) or has_admin_session(request):
        return None
    if "text/html" in request.headers.get("accept", ""):
        return RedirectResponse("/admin/login", status_code=303)
    return PlainTextResponse("Вход для команды Аэлиты.", status_code=401,
                             headers={"WWW-Authenticate": 'Basic realm="AELITA team", charset="UTF-8"'})


def chosen_period(request):
    value = request.query_params.get("days", "30")
    return value if value in PERIODS else "30"


def period_options(days):
    return "".join(
        f'<option value="{value}"{" selected" if value == days else ""}>{value} дн.</option>'
        for value in sorted(PERIODS, key=int)
    )


# Telegram provides a signed identity. Only the pinned CREW worker can nominate
# its configured owner or submit a pending request. Never accept roles from a form.
TELEGRAM_KEY = bytes.fromhex("e7bf03a2fa4602af4580703d88dda5bb59f32ed8b02a56c187fe7d34caed242d")
STATS_COOKIE = "__Host-aelprod_stats"
STATS_TTL = 4 * 3600


def stats_setup(conn):
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS analytics_acl (
            issuer TEXT NOT NULL, uid INTEGER NOT NULL, name TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('owner','pending','viewer')),
            campaign TEXT, can_export INTEGER NOT NULL, updated INTEGER NOT NULL,
            revision TEXT NOT NULL, PRIMARY KEY (issuer,uid)
        );
        CREATE UNIQUE INDEX IF NOT EXISTS analytics_owner ON analytics_acl(issuer) WHERE role='owner';
        CREATE TABLE IF NOT EXISTS analytics_sessions (
            token_hash TEXT PRIMARY KEY, issuer TEXT NOT NULL, uid INTEGER NOT NULL, expires INTEGER NOT NULL,
            FOREIGN KEY(issuer,uid) REFERENCES analytics_acl(issuer,uid) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS analytics_used (digest TEXT PRIMARY KEY, expires INTEGER NOT NULL);
    """)


def stats_cleanup(conn, now):
    conn.execute("DELETE FROM analytics_used WHERE expires < ?", (now,))
    conn.execute("DELETE FROM analytics_sessions WHERE expires <= ?", (now,))
    conn.execute("DELETE FROM analytics_acl WHERE role='pending' AND updated < ?", (now-7*86400,))


def issuer(config):
    if re.fullmatch(r"[1-9][0-9]{4,15}", config["crew_bot"]) and re.fullmatch(r"[\w-]{43}", config["crew_key"], re.ASCII):
        return config["crew_bot"] + ":" + config["crew_key"]
    return None


def fresh(stamp, now):
    return type(stamp) is int and now - 180 <= stamp <= now + 30


def user_id(uid):
    return type(uid) is int and 0 < uid < 2**53


async def crew_update(request):
    config = request.app.state.config
    authority = issuer(config)
    if not authority or request.headers.get("content-type") != "application/json":
        return Response(status_code=403)
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 2048:
            return Response(status_code=413)
        body.extend(chunk)
    now = int(time())
    try:
        key = Ed25519PublicKey.from_public_bytes(base64.urlsafe_b64decode(config["crew_key"] + "="))
        sig = bytes.fromhex(request.headers.get("x-crew-sig", ""))
        key.verify(sig, bytes(body))
        data = json.loads(body)
        uid, owner, name = data["id"], data["owner"], data["name"]
        if not (user_id(uid) and type(owner) is bool and isinstance(name, str) and fresh(data["ts"], now)):
            raise ValueError
        name = " ".join("".join(c for c in name if c.isprintable()).split())[:120]
    except (InvalidSignature, TypeError, KeyError, ValueError):
        return Response(status_code=403)
    return await run_in_threadpool(record_request, config, authority, uid, owner, name, now, sig)


def record_request(config, authority, uid, owner, name, now, sig):
    with database(config) as conn:
        conn.execute("BEGIN IMMEDIATE")
        stats_cleanup(conn, now)
        if not conn.execute("INSERT OR IGNORE INTO analytics_used VALUES (?,?)", (sig.hex(), now+240)).rowcount:
            return Response(status_code=409)
        row = conn.execute("SELECT role FROM analytics_acl WHERE issuer=? AND uid=?", (authority, uid)).fetchone()
        if row and (not owner or row["role"] == "owner"):
            return JSONResponse({"active": row["role"] != "pending", "notify": False})
        if owner and conn.execute("SELECT 1 FROM analytics_acl WHERE issuer=? AND role='owner'", (authority,)).fetchone():
            return Response(status_code=409)
        conn.execute("INSERT OR REPLACE INTO analytics_acl VALUES (?,?,?,?,NULL,?,?,?)",
                     (authority, uid, name, "owner" if owner else "pending", int(owner), now, secrets.token_hex(16)))
        return JSONResponse({"active": owner, "notify": not owner})


def telegram_identity(raw, bot, now):
    # Telegram third-party validation. Reject ambiguous encodings before canonicalisation.
    params = parse_qs(raw, keep_blank_values=True, strict_parsing=True, errors="strict", max_num_fields=32)
    if any(len(v) != 1 or not re.fullmatch(r"[a-zA-Z0-9_]+", k) or "\n" in v[0] or "\r" in v[0]
           for k, v in params.items()):
        raise ValueError
    signature = params.pop("signature")[0]
    params.pop("hash", None)
    if not re.fullmatch(r"[A-Za-z0-9_-]{86}(?:==)?", signature):
        raise ValueError
    proof = base64.urlsafe_b64decode(signature.rstrip("=") + "==")
    signed = bot + ":WebAppData\n" + "\n".join(f"{k}={params[k][0]}" for k in sorted(params))
    Ed25519PublicKey.from_public_bytes(TELEGRAM_KEY).verify(proof, signed.encode("utf-8"))
    user = json.loads(params["user"][0])
    if not fresh(int(params["auth_date"][0]), now) or not user_id(user["id"]) or user.get("is_bot"):
        raise ValueError
    return user["id"], proof.hex()


def stats_gate(status=401, message="Откройте статистику в личном чате с АЭЛИТА CREW."):
    return page("Закрытая статистика", render("stats-login", message=escape(message)), status)


def stats_login(request):
    return page("Статистика ссылок", render("stats-login", message="Для входа откройте отчёты в Telegram."),
                scripts='<script defer src="/assets/stats-login.js?v=13"></script>')


async def stats_start(request):
    config = request.app.state.config
    now = int(time())
    try:
        fields = await read_same_origin_form(request)
        if not issuer(config):
            raise ValueError
        uid, proof = telegram_identity(fields["data"], config["crew_bot"], now)
    except (InvalidSignature, PermissionError, ValueError, TypeError, KeyError):
        return stats_gate(403, "Войти не удалось. Заново откройте статистику через /stats в CREW.")
    return await run_in_threadpool(open_stats_session, config, uid, proof, now, fields.get("access") == "1")


def open_stats_session(config, uid, proof, now, access):
    authority = issuer(config)
    with database(config) as conn:
        conn.execute("BEGIN IMMEDIATE")
        stats_cleanup(conn, now)
        if not conn.execute("INSERT OR IGNORE INTO analytics_used VALUES (?,?)", (proof, now+240)).rowcount:
            return stats_gate(403, "Вход уже использован. Откройте отчёты заново через CREW.")
        row = conn.execute("SELECT role FROM analytics_acl WHERE issuer=? AND uid=?", (authority, uid)).fetchone()
        if not row or row["role"] == "pending":
            return stats_gate(403, "Заявка на рассмотрении." if row else "В CREW нажмите «Запросить доступ».")
        token = secrets.token_hex(32)
        conn.execute("INSERT INTO analytics_sessions VALUES (?,?,?,?)",
                     (hashlib.sha256(token.encode()).hexdigest(), authority, uid, now+STATS_TTL))
    response = RedirectResponse("/analytics/access" if access and row["role"] == "owner" else "/analytics/", 303)
    response.set_cookie(STATS_COOKIE, token, max_age=STATS_TTL, httponly=True, secure=True, samesite="lax", path="/")
    return response


def stats_access(request):
    config = request.app.state.config
    token = request.cookies.get(STATS_COOKIE, "")
    if not re.fullmatch("[0-9a-f]{64}", token) or not issuer(config):
        return None
    with database(config) as conn:
        return conn.execute("""
            SELECT a.*, s.token_hash FROM analytics_sessions s
            JOIN analytics_acl a ON s.issuer=a.issuer AND s.uid=a.uid
            WHERE s.issuer=? AND s.token_hash=? AND s.expires>? AND a.role IN ('owner','viewer')
        """, (issuer(config), hashlib.sha256(token.encode()).hexdigest(), int(time()))).fetchone()


def stats_csrf(request):
    return hashlib.sha256(("stats-form-v1:" + request.cookies[STATS_COOKIE]).encode()).hexdigest()


def access_panel(request):
    actor = stats_access(request)
    if not actor or actor["role"] != "owner":
        return stats_gate(403, "Управлять доступом может только владелец.")
    with database(request.app.state.config) as conn:
        items = conn.execute("""SELECT * FROM analytics_acl WHERE issuer=? AND role!='owner'
                             AND (role!='pending' OR updated>=?) ORDER BY role,updated DESC""",
                             (actor["issuer"], int(time())-7*86400)).fetchall()
        campaigns = [r[0] for r in conn.execute("SELECT DISTINCT campaign FROM links WHERE campaign<>'' ORDER BY campaign")]
    forms = []
    for row in items:
        pending = row["role"] == "pending"
        choices = [("all", "Все ссылки, включая ссылки без кампании")] + [("one:"+c, c) for c in campaigns]
        current = None if pending else "one:"+row["campaign"] if row["campaign"] is not None else "all"
        options = "".join(f'<option value="{escape(k)}"{" selected" if k == current else ""}>{escape(v)}</option>'
                          for k, v in choices)
        forms.append(render("stats-person", name=escape(row["name"] or "Пользователь Telegram"), uid=row["uid"],
                            csrf=stats_csrf(request), revision=row["revision"], options=options,
                            checked=" checked" if row["can_export"] else "", status="Заявка" if pending else "Есть доступ",
                            save="Разрешить" if pending else "Сохранить",
                            remove="Отклонить" if pending else "Отозвать доступ"))
    return page("Управление доступом", render("stats-access", people="".join(forms) or
                '<p>Заявок нет. Доступ есть только у вас.</p>'))


async def stats_action(request):
    actor = await run_in_threadpool(stats_access, request)
    try:
        fields = await read_same_origin_form(request)
        if not actor or not hmac.compare_digest(fields.get("csrf", "").encode(), stats_csrf(request).encode()):
            raise PermissionError
    except (PermissionError, ValueError):
        return stats_gate(403)
    return await run_in_threadpool(change_access, request.app.state.config, actor, fields)


def change_access(config, actor, fields):
    with database(config) as conn:
        conn.execute("BEGIN IMMEDIATE")
        action = fields.get("action")
        if action == "logout":
            conn.execute("DELETE FROM analytics_sessions WHERE token_hash=?", (actor["token_hash"],))
            response = RedirectResponse("/analytics/login", 303)
            response.delete_cookie(STATS_COOKIE, secure=True, httponly=True, path="/")
            return response
        if actor["role"] != "owner" or action not in ("allow", "remove"):
            return stats_gate(403)
        args = (actor["issuer"], fields.get("uid", ""), fields.get("revision", ""))
        where = "issuer=? AND uid=? AND revision=? AND role!='owner'"
        stats_cleanup(conn, int(time()))
        if not conn.execute(f"SELECT 1 FROM analytics_acl WHERE {where}", args).fetchone():
            return page("Доступ", '<p>Заявка изменилась. <a href="/analytics/access">Обновить список</a></p>', 409)
        if action == "remove":
            conn.execute(f"DELETE FROM analytics_acl WHERE {where}", args)
        else:
            scope = fields.get("scope", "")
            campaign = scope[4:] if scope.startswith("one:") else None
            if scope != "all" and (not campaign or not conn.execute(
                    "SELECT 1 FROM links WHERE campaign=? LIMIT 1", (campaign,)).fetchone()):
                return PlainTextResponse("Выберите кампанию.", status_code=400)
            conn.execute(f"""UPDATE analytics_acl SET role='viewer',campaign=?,can_export=?,updated=?,revision=?
                             WHERE {where}""", (campaign, int(fields.get("export") == "1"), int(time()),
                                               secrets.token_hex(16), *args))
    return RedirectResponse("/analytics/access", 303)


def analytics(request):
    actor = stats_access(request)
    if not actor:
        return stats_gate()
    filters, days = report_filters(request), chosen_period(request)
    rows = stats(request.app.state.config, int(days), filters, actor["campaign"])
    query = escape(urlencode({"days": days, **filters}))
    table = "".join(render("stats-row", code=escape(row["short_code"] or row["code"]), days=days,
                           campaign=escape(row["campaign"] or "Без кампании"), placement=(" · " + escape(row["placement"])) if row["placement"] else "",
                           channel=escape(CHANNELS[row["channel"]]), clicks=row["clicks"],
                           state="Работает" if row["active"] else "Отключена") for row in rows)
    return page("Статистика ссылок", render("analytics", table=table, days=days, periods=period_options(days),
                scope=escape(actor["campaign"] or "Все ссылки"), clicks=sum(r["clicks"] for r in rows),
                count=len(rows), csrf=stats_csrf(request), search=escape(filters.get("q", "")),
                access='<a href="/analytics/access">Управление доступом</a>' if actor["role"] == "owner" else "",
                export=f'<a class="button secondary" href="/admin/clicks.csv?{query}">Скачать CSV</a>' if actor["can_export"] else "",
                empty="" if rows else "<p>По этим условиям ссылок нет.</p>",
                channels=filter_options(CHANNELS, filters.get("channel"), "Все каналы"),
                states=filter_options({"1":"Работает","0":"Отключена"}, filters.get("state"), "Все статусы")))


def link_stats(request):
    actor = stats_access(request)
    if not actor:
        return stats_gate()
    code = request.path_params["code"]
    if not valid_code(code):
        return PlainTextResponse("Ссылка не найдена.", status_code=404)

    days = chosen_period(request)
    with database(request.app.state.config) as conn:
        row = conn.execute("""
            SELECT (
                SELECT COALESCE(SUM(total), 0) FROM daily_clicks
                WHERE code = links.code AND day >= ?
            ) AS clicks
            FROM links WHERE (code = ? OR short_code = ?) AND (? IS NULL OR campaign = ?)
        """, (cutoff(int(days)), code, code, actor["campaign"], actor["campaign"])).fetchone()
    if row is None:
        return PlainTextResponse("Ссылка не найдена.", status_code=404)

    short = escape(f'{urlsplit(request_origin(request)).netloc}/{code}')
    return page("Статистика переходов", render("link-stats", code=code, short=short,
                days=days, periods=period_options(days), clicks=row["clicks"]))


def report_filters(request):
    params = request.query_params
    filters = {}
    search = params.get("q", "").strip()[:100]
    if search:
        filters["q"] = search
    if params.get("channel") in CHANNELS:
        filters["channel"] = params["channel"]
    if params.get("state") in {"0", "1"}:
        filters["state"] = params["state"]
    return filters


def report_where(conn, filters, campaign=None):
    clauses, args = [], []
    if campaign is not None:
        clauses.append("l.campaign = ?")
        args.append(campaign)
    if "channel" in filters:
        clauses.append("l.channel = ?")
        args.append(filters["channel"])
    if "state" in filters:
        clauses.append("l.active = ?")
        args.append(int(filters["state"]))
    if "q" in filters:
        # SQLite lower() does not fold Cyrillic. Match literal text, including % and _.
        conn.create_function("fold", 1, str.casefold)
        clauses.append("instr(fold(l.code || ' ' || coalesce(l.short_code,'') || ' ' || l.campaign || ' ' || l.placement), ?) > 0")
        args.append((checked_code(filters["q"], SHORT_DOMAIN) or filters["q"]).casefold())
    return " AND ".join(clauses) or "1", args


def filter_options(options, current, title):
    return f'<option value="">{title}</option>' + "".join(
        f'<option value="{key}"{" selected" if key == current else ""}>{escape(value)}</option>'
        for key, value in options.items()
    )


def stats(config, days, filters, campaign):
    with database(config) as conn:
        where, args = report_where(conn, filters, campaign)
        return conn.execute(f"""
            SELECT l.code, l.short_code, l.kind, l.campaign, l.channel, l.placement, l.active,
                   COALESCE(SUM(d.total), 0) AS clicks
            FROM links l
            LEFT JOIN daily_clicks d ON d.code = l.code AND d.day >= ?
            WHERE {where}
            GROUP BY l.code
            ORDER BY l.created_at DESC, l.code
        """, (cutoff(days), *args)).fetchall()


def dashboard(request, error="", code=200, fields=None):
    config = request.app.state.config
    origin = request_origin(request)
    host = urlsplit(origin).netloc
    days = chosen_period(request)
    filters = report_filters(request)
    report_query = escape(urlencode({"days": days, **filters}))
    with database(config) as conn:
        where, args = report_where(conn, filters)
        rows = conn.execute(f"""SELECT l.code,l.short_code,l.kind,l.campaign,l.channel,l.placement,l.active
                                FROM links l WHERE {where} ORDER BY l.created_at DESC,l.code""", args).fetchall()
    fields = fields or {}
    channels = "".join(
        f'<option value="{key}"{" selected" if fields.get("channel") == key else ""}>{escape(label)}</option>'
        for key, label in CHANNELS.items()
    )
    kinds = "".join(
        f'<option value="{kind}"{" selected" if fields.get("kind", "aelita") == kind else ""}>{title}</option>'
        for kind, title in LINK_KINDS.items()
    )

    def render_row(row):
        share_code = row["short_code"] or row["code"]
        return render("row", code=escape(row["code"]), share_code=escape(share_code),
                           url=escape(f"{origin}/{share_code}"), short=escape(f"{host}/{share_code}"),
                           alias=f'<span class="muted cell-detail">Также {escape(row["code"])}</span>' if row["short_code"] else "",
                           report_query=report_query,
                           campaign=escape(row["campaign"]), placement=escape(row["placement"]),
                           channel=escape(CHANNELS[row["channel"]]),
                           link_kind=LINK_KINDS[row["kind"]],
                           scope_action="Отметить как ссылку Аэлиты" if row["kind"] == "external" else "Отметить как внешнюю",
                           next_kind="aelita" if row["kind"] == "external" else "external",
                           state="Работает" if row["active"] else "Отключена",
                           toggle="Отключить" if row["active"] else "Включить",
                           disabled="" if row["active"] else " disabled",
                           next_state=int(not row["active"]), csrf=config["csrf"])

    table = "".join(map(render_row, rows))
    failure = f'<p class="form-error" role="alert">{escape(error)}</p>' if error else ""
    issued_code = request.query_params.get("issued", "")
    issued = lookup(config, issued_code) if valid_code(issued_code) else None
    summary = ""
    if issued is not None:
        label_text = "Найдена готовая ссылка" if request.query_params.get("reused") == "1" else "Ссылка выпущена"
        short_url = escape(f"{origin}/{issued['short_code'] or issued_code}")
        state = " <span class=\"muted\">Ссылка отключена</span>" if not issued["active"] else ""
        summary = (f'<p role="status"><strong>{label_text}.</strong> '
                   f'<a href="/check/{issued_code}">{short_url}</a>{state}</p>')
        if issued["active"]:
            summary += f'<button class="secondary copy" type="button" data-url="{short_url}">Копировать</button>'
    body = render("admin", channels=channels, table=table, periods=period_options(days), days=days, kinds=kinds,
                  csrf=config["csrf"], count=len(rows),
                  error=failure, issued=summary, qr=render("qr"), utm_fields=render("utm-fields"),
                  report_query=report_query, search=escape(filters.get("q", "")),
                  channel_filters=filter_options(CHANNELS, filters.get("channel"), "Все каналы"),
                  state_filters=filter_options({"1": "Работает", "0": "Отключена"}, filters.get("state"), "Все статусы"),
                  filter_inputs="".join(f'<input type="hidden" name="{key}" value="{escape(value)}">' for key, value in filters.items()),
                  empty=('<p class="empty">По этим условиям ссылок нет.</p>' if filters else
                         '<p class="empty">Выпусти первую ссылку для конкретного размещения.</p>') if not rows else "",
                  **{field: escape(fields.get(field, "")) for field in ("destination", "campaign", "placement", "code")})
    return page("Кабинет команды", body, code, scripts=QR_SCRIPTS +
                '<script defer src="/assets/admin.js?v=12"></script><script defer src="/assets/utm.js?v=12"></script>')


def incoming(request):
    code = request.query_params.get("from","")
    return code if valid_code(code) else ""


def admin(request):
    code = incoming(request)
    if authorize(request) is not None:
        target = "/admin/login" if request.app.state.config["auth"] else "/#link"
        if code and target == "/admin/login":
            target += "?from="+code
        return RedirectResponse(target, status_code=303)
    if code:
        row=lookup(request.app.state.config,code)
        if not row or not row["active"]:
            return dashboard(request,error="Этот адрес отключён или не найден.",code=404)
        try:
            destination=approved_destination(stored_destination(request.app.state.config,row))
        except (InvalidToken, ValueError):
            return dashboard(request,error="Переход временно недоступен.",code=503)
        return dashboard(request,fields={"destination":destination,"kind":row["kind"]})
    return dashboard(request)


async def read_same_origin_form(request):
    if request.headers.get("origin") != request_origin(request):
        raise PermissionError
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("Отправь данные с помощью формы на сайте.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 8192:
            raise ValueError("Форма слишком длинная.")
        data.extend(chunk)
    return {key: values[0] for key, values in parse_qs(
        data.decode("utf-8"), keep_blank_values=True, max_num_fields=12, errors="strict"
    ).items()}


async def checked_form(request):
    fields = await read_same_origin_form(request)
    csrf = request.app.state.config["csrf"]
    if csrf is None or not hmac.compare_digest(fields.get("csrf", "").encode(), csrf.encode()):
        raise PermissionError
    return fields


async def admin_login(request):
    config = request.app.state.config
    if config["auth"] is None:
        return admin_unavailable()
    forward = "/admin/" + ("?from="+incoming(request) if incoming(request) else "")
    if request.method in {"GET", "HEAD"}:
        if has_admin_session(request):
            return RedirectResponse(forward, status_code=303)
        return login_page()
    try:
        fields = await read_same_origin_form(request)
    except PermissionError:
        return login_page("Открой страницу входа и отправь форму ещё раз.", 403)
    except ValueError:
        return login_page("Проверь логин и пароль.", 400)
    credentials = f'{fields.get("username", "")}:{fields.get("password", "")}'
    supplied = b"Basic " + base64.b64encode(credentials.encode())
    if not hmac.compare_digest(supplied, config["auth"]):
        return login_page("Неверный логин или пароль.", 403)
    response = RedirectResponse(forward, status_code=303)
    response.set_cookie(ADMIN_COOKIE, signed_admin_session(config["session_key"]),
                        max_age=ADMIN_SESSION_SECONDS, path="/admin", httponly=True,
                        secure=request_origin(request).startswith("https://"), samesite="lax")
    return response


async def admin_logout(request):
    response = RedirectResponse("/admin/login", status_code=303)
    if not has_admin_session(request):
        return response
    try:
        await checked_form(request)
    except (PermissionError, ValueError):
        return PlainTextResponse("Открой кабинет и повтори выход с его страницы.", status_code=403)
    response.delete_cookie(ADMIN_COOKIE, path="/admin", httponly=True,
                           secure=request_origin(request).startswith("https://"), samesite="lax")
    return response


def label(value, field):
    result = value.strip()
    if not 1 <= len(result) <= 100 or any(ord(ch) < 32 or ord(ch) == 127 for ch in result):
        raise ValueError(f'Заполни поле «{field}» (до 100 символов).')
    return result


def checked_link_kind(kind, destination):
    if kind not in LINK_KINDS:
        raise ValueError("Выбери тип ссылки.")
    if kind == "external":
        hostname = urlsplit(destination).hostname
        if hostname == AELITA_HOST or hostname.endswith(f".{AELITA_HOST}"):
            raise ValueError("Для адресов основного сайта выбери тип «Ссылка Аэлиты».")
    return kind


def code_in_use(conn, code):
    return conn.execute("SELECT 1 FROM links WHERE code = ? OR short_code = ?", (code, code)).fetchone() is not None


def generate_short_code(conn):
    for _ in range(8):
        code = "".join(secrets.choice(SHORT_CODE_ALPHABET) for _ in range(SHORT_CODE_LENGTH))
        if valid_code(code) and code not in TOOLS and not code_in_use(conn, code):
            return code
    raise ValueError("Не удалось подобрать короткий код. Попробуй ещё раз.")


def public_short_code(conn, row):
    if row["short_code"]:
        return row["short_code"]
    code = row["code"]
    if len(code) <= SHORT_CODE_LENGTH:
        return code
    alias = generate_short_code(conn)
    conn.execute("UPDATE links SET short_code = ? WHERE code = ?", (alias, code))
    return alias


def shorten_existing_code(config, code):
    if len(code) <= SHORT_CODE_LENGTH:
        return code
    with database(config) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM links WHERE code = ?", (code,)).fetchone()
        if row is not None and row["active"] and is_public_link(row):
            return public_short_code(conn, row)
    return code


def save_link(config, fields, *, public=False):
    destination = approved_destination(fields.get("destination", "").strip())
    # Reject addresses that would be unreadable by the redirect handler after encoding.
    if len(destination) > 1600:
        raise ValueError("После кодирования адрес длиннее 1600 знаков. Сократите параметры.")
    if public:
        kind, code, campaign, placement, channel = "external", "", "", "", "site"
    else:
        kind = checked_link_kind(fields.get("kind", "aelita"), destination)
        code = fields.get("code", "").strip()
        if code in TOOLS - {"utm"} and lookup(config, code) is None:
            raise ValueError("Этот адрес занят разделом AELITA Links.")
        if code == "analytics" and lookup(config, code) is None:
            raise ValueError("Код analytics занят разделом статистики.")
        if code == "utm" and lookup(config, code) is None:
            raise ValueError("Код utm занят генератором меток. Выберите другой код.")
        if code and not valid_code(code):
            raise ValueError("Для кода используй строчные латинские буквы, цифры и дефис.")
        campaign = label(fields.get("campaign", ""), "Кампания")
        placement = label(fields.get("placement", ""), "Размещение")
        channel = fields.get("channel", "")
        if channel not in CHANNELS:
            raise ValueError("Выбери канал размещения.")
    tag = destination_tag(config, destination)
    with database(config) as conn:
        conn.execute("BEGIN IMMEDIATE")
        same_placement = conn.execute("""
            SELECT code, active, short_code FROM links
            WHERE (destination_tag = ? OR (destination_tag IS NULL AND destination = ?))
              AND campaign = ? AND channel = ? AND placement = ? AND kind = ?
              AND (? = '' OR code = ?)
            ORDER BY active DESC, created_at, code LIMIT 1
        """, (tag, destination, campaign, channel, placement, kind, code, code)).fetchone()
        if same_placement is not None:
            if public:
                if not same_placement["active"]:
                    raise ValueError("Короткая ссылка на этот адрес отключена.")
                return public_short_code(conn, same_placement), True
            return same_placement["code"], True

        now = datetime.now(timezone.utc)
        if public:
            recent = conn.execute("""
                SELECT COUNT(*) FROM links
                WHERE campaign = '' AND placement = '' AND created_at >= ?
            """, ((now - timedelta(minutes=1)).isoformat(),)).fetchone()[0]
            if recent >= PUBLIC_LINKS_PER_MINUTE:
                raise PublicLinkLimitError("Сейчас много запросов. Попробуй ещё раз через минуту.")

        if code and code_in_use(conn, code):
            raise ValueError("Этот код занят. Укажи другой код.")
        new_code = code or generate_short_code(conn)
        ciphertext = config["destination_cipher"].encrypt(f"{new_code}\0{destination}".encode("utf-8")).decode("ascii")
        conn.execute("""
            INSERT INTO links (code, destination, destination_tag, campaign, channel, placement, kind, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (new_code, ciphertext, tag, campaign, channel, placement, kind, now.isoformat()))
        return new_code, False


async def shorten(request):
    address = ""
    try:
        fields = await read_same_origin_form(request)
        address = fields.get("link", "").strip()
        code = checked_code(address, request_origin(request))
        if code:
            code = await run_in_threadpool(shorten_existing_code, request.app.state.config, code)
            return RedirectResponse(f"/check/{code}?shortened=1", status_code=303)
        destination = address
        if not re.match(r"[a-z][a-z0-9+.-]*://", destination, re.I):
            destination = f"https://{destination}"
        code, _ = await run_in_threadpool(save_link, request.app.state.config,
                                          {"destination": destination}, public=True)
    except PermissionError:
        return home(request, error="Открой главную страницу и отправь форму ещё раз.", status=403)
    except PublicLinkLimitError as error:
        response = home(request, address=address, error=str(error), status=429)
        response.headers["Retry-After"] = "60"
        return response
    except ValueError as error:
        return home(request, address=address, error=str(error), status=400)
    except sqlite3.Error:
        LOG.warning("Выпуск публичной ссылки временно недоступен")
        return home(request, address=address, error="Сервис временно недоступен. Попробуй ещё раз.", status=503)
    return RedirectResponse(f"/check/{code}?shortened=1", status_code=303)


def known_links(config, value):
    destination = approved_destination(value.strip())
    with database(config) as conn:
        rows = conn.execute("""
            SELECT COALESCE(short_code, code) AS code, active, campaign, channel, placement, kind FROM links
            WHERE destination_tag = ? OR (destination_tag IS NULL AND destination = ?)
            ORDER BY active DESC, created_at DESC, code LIMIT 10
        """, (destination_tag(config, destination), destination)).fetchall()
    return [{**dict(row), "channel": CHANNELS[row["channel"]]} for row in rows]


async def admin_matches(request):
    denied = authorize(request)
    if denied is not None:
        return denied
    try:
        fields = await checked_form(request)
        matches = await run_in_threadpool(known_links, request.app.state.config, fields.get("destination", ""))
    except PermissionError:
        return JSONResponse({"error": "Открой кабинет и повтори действие с его страницы."}, status_code=403)
    except ValueError as error:
        return JSONResponse({"error": str(error)}, status_code=400)
    return JSONResponse({"matches": matches})


def set_state(config, code, active):
    with database(config) as conn:
        return conn.execute("UPDATE links SET active = ? WHERE code = ?", (int(active), code)).rowcount


def set_link_kind(config, code, kind):
    with database(config) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM links WHERE code = ?", (code,)).fetchone()
        if row is None:
            return False
        destination = ""
        if kind == "external":
            try:
                destination = approved_destination(stored_destination(config, row))
            except (InvalidToken, ValueError) as error:
                raise ValueError("Адрес назначения временно недоступен.") from error
        checked_link_kind(kind, destination)
        conn.execute("UPDATE links SET kind = ? WHERE code = ?", (kind, code))
        return True


async def admin_link_kind(request):
    denied = authorize(request)
    if denied is not None:
        return denied
    code = request.path_params["code"]
    if not valid_code(code):
        return PlainTextResponse("Неверный код ссылки.", status_code=400)
    try:
        fields = await checked_form(request)
        changed = await run_in_threadpool(set_link_kind, request.app.state.config, code, fields.get("kind", ""))
    except PermissionError:
        return PlainTextResponse("Открой кабинет и повтори действие с его страницы.", status_code=403)
    except ValueError as error:
        return await run_in_threadpool(dashboard, request, str(error), 400)
    if not changed:
        return PlainTextResponse("Ссылка не найдена.", status_code=404)
    return back_to_report(request)


def back_to_report(request):
    query = urlencode({"days": chosen_period(request), **report_filters(request)})
    return RedirectResponse(f"/admin/?{query}#report-heading", status_code=303)


async def admin_change(request):
    denied = authorize(request)
    if denied is not None:
        return denied
    fields = {}
    try:
        fields = await checked_form(request)
        config = request.app.state.config
        code = request.path_params.get("code")
        if code is None:
            issued_code, reused = await run_in_threadpool(save_link, config, fields)
            query = {"issued": issued_code, "reused": int(reused)}
            if "days" in request.query_params:
                query.update(days=chosen_period(request), **report_filters(request))
            return RedirectResponse("/admin/?" + urlencode(query), status_code=303)
        else:
            new_state = fields.get("active")
            if not valid_code(code) or new_state not in ("0", "1"):
                return PlainTextResponse("Неверный код или статус.", status_code=400)
            if not await run_in_threadpool(set_state, config, code, new_state):
                return PlainTextResponse("Ссылка не найдена.", status_code=404)
    except PermissionError:
        return PlainTextResponse("Открой кабинет и повтори действие с его страницы.", status_code=403)
    except ValueError as error:
        return await run_in_threadpool(dashboard, request, str(error), 400, fields)
    return back_to_report(request)


def csv_cell(text):
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def csv_report(request):
    actor = stats_access(request)
    if not actor or not actor["can_export"]:
        return stats_gate(403 if actor else 401, "Для выгрузки CSV нужно отдельное разрешение владельца.")
    config = request.app.state.config
    origin = request_origin(request)
    begin = cutoff(int(chosen_period(request)))
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["Дата (МСК)", "Ссылка", "Кампания", "Канал", "Размещение", "Переходы"])
    with database(config) as conn:
        where, args = report_where(conn, report_filters(request), actor["campaign"])
        rows = conn.execute(f"""
            SELECT d.day, d.total, COALESCE(l.short_code, l.code) AS code, l.campaign, l.channel, l.placement
            FROM daily_clicks d JOIN links l ON l.code = d.code
            WHERE d.day >= ? AND {where} ORDER BY d.day DESC, l.code
        """, (begin, *args))
        for row in rows:
            writer.writerow([row["day"], f'{origin}/{row["code"]}', csv_cell(row["campaign"]),
                             CHANNELS[row["channel"]], csv_cell(row["placement"]), row["total"]])
    return Response(output.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="aelprod-clicks.csv"'})


async def employee_book(request):
    actor = await run_in_threadpool(stats_access, request)
    if actor is None:
        return stats_gate()
    action = ""
    if request.method == "POST":
        try:
            fields = await read_same_origin_form(request)
            if not hmac.compare_digest(fields.get("csrf","").encode(), stats_csrf(request).encode()):
                raise PermissionError
            action = fields.get("action")
            if action not in ("pin","unlink","clear"):
                raise PermissionError
        except (ValueError, PermissionError):
            return stats_gate(403)
    result = await run_in_threadpool(personal.employee,database,request.app.state.config,actor,action)
    if result.get("denied"):
        return stats_gate(403)
    def command(value,title):
        return (f'<form method="post" action="/analytics/book"><input type="hidden" name="csrf" value="{stats_csrf(request)}">'
                f'<button type="submit" class="secondary" name="action" value="{value}">{title}</button></form>')
    if result.get("linked"):
        detail = "<p>Кабинет связан. В личной коллекции откройте ссылку и нажмите «Передать в CREW».</p>"
        code = result.get("draft")
        if code and valid_code(code):
            detail += (f'<p>Ваш черновик · <a href="/check/{code}">aelprod.ru/{code}</a></p>'
                       f'<p><a class="button" href="/admin/?from={code}">Открыть для размещения</a></p>'
                       '<p>Для выпуска нужна отдельная авторизация в кабинете команды.</p>'+command("clear","Убрать черновик"))
        detail += command("unlink","Отвязать кабинет")
    else:
        detail = ('<p>В личном кабинете откройте «Кабинет» → «Для сотрудников» и введите одноразовый код. '
                  'Это позволит передать одну выбранную ссылку. Личная коллекция останется закрытой.</p>')
        if result.get("pin"):
            detail += ('<p>Одноразовый код действует 10 минут. Никому его не сообщайте.</p>'
                       f'<p><strong class="numeric">{result["pin"]}</strong></p>')
        detail += command("pin","Получить новый код" if result.get("pin") else "Получить код")
    return page("Связь с CREW",'<article class="shell narrow article"><a href="/analytics/">← Отчёты CREW</a>'
                '<h1>Мои ссылки и CREW</h1>'+detail+'<p><a href="/me/">Личный кабинет</a></p></article>')


async def personal_api(request):
    return await personal.handle(request, database, request_origin(request), issuer(request.app.state.config))


def health(request):
    with database(request.app.state.config) as conn:
        conn.execute("SELECT 1 FROM links LIMIT 1").fetchone()
    return PlainTextResponse("ok")


async def headers(request, call_next):
    response = await call_next(request)
    path = request.url.path
    form_page = path in {"/", "/check", "/utm/", "/api/shorten"} or path.startswith(("/admin/", "/check/"))
    response.headers["Referrer-Policy"] = "same-origin" if form_page else "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; base-uri 'none'; "
        "object-src 'none'; frame-ancestors 'none'; form-action 'self'"
    )
    if path == "/me/":
        response.headers["Content-Security-Policy"] = ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; form-action 'none'; base-uri 'none'")
    if path.startswith("/analytics/") or path.endswith(("/stats", "/clicks.csv")):
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Cache-Control"] = "no-store"
    apk = re.fullmatch(r"/assets/(Links-TWA-2\.0\.apk|AELITA-Links-[0-9]+\.[0-9]+(?:\.[0-9]+)?\.apk)", path)
    if apk and response.status_code in (200, 206):
        response.headers["Content-Type"] = "application/vnd.android.package-archive"
        response.headers["Content-Disposition"] = f'attachment; filename="{apk.group(1)}"'
    if path in TG_PATHS:
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self' https://telegram.org/js/telegram-web-app.js; "
            "img-src 'self' data:; object-src 'none'; form-action 'self'; base-uri 'none'; "
            "frame-ancestors https://web.telegram.org https://*.web.telegram.org")
    if path in PUBLIC_PAGES:
        response.headers["Referrer-Policy"] = "same-origin"
    public = (request.method == 'GET' and response.status_code == 200
              and not request.headers.get("authorization") and "set-cookie" not in response.headers
              and ((not request.url.query and path in PUBLIC_PAGES) or (path.startswith("/assets/") and (not request.url.query or request.url.query in {"v=20", "v=10", "v=12"}))))
    response.headers['Cache-Control'] = 'public, max-age=0, must-revalidate' if public else 'no-store'
    if request.url.path != "/":
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response


async def mobile_file(request):
    # Fixed, public paths only. User input is never used as a filename.
    names = {"/mobile-sw.js": ("mobile-sw.js", "application/javascript"), "/.well-known/assetlinks.json": ("assetlinks.json", "application/json")}
    filename, mime = names[request.url.path]
    return Response((ROOT / "assets" / filename).read_bytes(), media_type=mime)


app = Starlette(
    lifespan=lifespan,
    middleware=[Middleware(BaseHTTPMiddleware, dispatch=headers)],
    routes=[
        Route("/", home),
        Route("/mobile-sw.js", mobile_file),
        Route("/.well-known/assetlinks.json", mobile_file),
        Route("/telegram.html", home),
        Route("/assets/telegram.html", home),
        Route("/telegram/", home),
        Route("/links/", home),
        Route("/qr/", home),
        Route("/privacy", privacy),
        Route("/me/", personal.book),
        Route("/api/book", personal_api, methods=["GET","POST"]),
        Route("/utm/", utm_builder),
        Route("/api/shorten", shorten, methods=["POST"]),
        Route("/check", verify),
        Route("/check/{code}", verify),
        Route("/check/{code}/stats", link_stats),
        Route("/admin", lambda request: RedirectResponse("/admin/")),
        Route("/admin/", admin),
        Route("/admin/login", admin_login, methods=["GET", "POST"]),
        Route("/admin/logout", admin_logout, methods=["POST"]),
        Route("/admin/matches", admin_matches, methods=["POST"]),
        Route("/admin/links", admin_change, methods=["POST"]),
        Route("/admin/links/{code}/state", admin_change, methods=["POST"]),
        Route("/admin/links/{code}/kind", admin_link_kind, methods=["POST"]),
        Route("/admin/clicks.csv", csv_report),
        Route("/analytics/", analytics),
        Route("/analytics/book", employee_book, methods=["GET","POST"]),
        Route("/analytics/login", stats_login),
        Route("/analytics/session", stats_start, methods=["POST"]),
        Route("/analytics/crew", crew_update, methods=["POST"]),
        Route("/analytics/access", access_panel),
        Route("/analytics/action", stats_action, methods=["POST"]),
        Route("/healthz", health),
        Mount("/assets", StaticFiles(directory=ROOT / "assets")),
        Route("/{code}", redirect),
    ],
)


def configure_crypto(config):
    key = data_key(config['db'].with_name(config['db'].name+'.key'), required=True)
    cipher_key=hmac.digest(key,b'aelprod/fernet/v1','sha256')
    config['destination_cipher']=Fernet(base64.urlsafe_b64encode(cipher_key))
    config['destination_index_key']=hmac.digest(key,b'aelprod/destination-index/v1','sha256')
