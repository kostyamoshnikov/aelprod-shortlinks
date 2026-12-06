import asyncio
import base64
import csv
import hashlib
import hmac
import io
import logging
import os
import re
import secrets
import sqlite3
from contextlib import asynccontextmanager, closing, contextmanager, suppress
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import parse_qs, unquote, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles


ROOT = Path(__file__).resolve().parent
SITE = "https://aelita-production.ru"
SHORT_DOMAIN = "https://aelprod.ru"
SHORT_ALIAS = "https://go.aelita-production.ru"
PUBLIC_SHORT_ORIGINS = (SHORT_DOMAIN, SHORT_ALIAS)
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
CODE = re.compile(r"[a-z0-9][a-z0-9-]{0,47}")
RESERVED = {"admin", "api", "assets", "check", "healthz", "privacy", "robots", "support"}
BOT = re.compile(r"bot\b|crawler|spider|slack-imgproxy|facebookexternalhit|"
                 r"preview|headlesschrome|curl/|wget/|python-requests|python-httpx", re.I)
SAFE_PATH = re.compile(r"/[A-Za-z0-9/._~-]*")
ALLOWED_QUERY = {"utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term"}
PRIVATE_SEGMENTS = {"account", "admin", "api", "auth", "go", "login", "out", "redirect", "reset"}
TRACKING_TAG = re.compile(r"[\w.-]{1,120}")
PERIODS = {"7", "30", "90", "365"}
LOG = logging.getLogger("aelshort")


def configuration():
    origin = os.getenv("AELSHORT_ORIGIN", SHORT_DOMAIN).rstrip("/")
    local = re.fullmatch(r"http://127\.0\.0\.1:\d{1,5}", origin)
    gateway = re.fullmatch(r"https://[a-z0-9]+(?:\.[a-z0-9]+)?\.apigw\.yandexcloud\.net", origin)
    if origin not in PUBLIC_SHORT_ORIGINS and not (local or gateway):
        raise RuntimeError("AELSHORT_ORIGIN должен указывать на aelprod.ru или тестовый адрес")
    partner_hosts = frozenset(filter(None, (
        host.strip().lower() for host in os.getenv("AELSHORT_PARTNER_HOSTS", "").split(",")
    )))
    if any(not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63}", host)
           or host in {urlsplit(item).hostname for item in (*PUBLIC_SHORT_ORIGINS, origin)}
           or host.endswith(".apigw.yandexcloud.net") for host in partner_hosts):
        raise RuntimeError("AELSHORT_PARTNER_HOSTS должен содержать точные домены партнёров")
    token = os.environ.get("AELSHORT_ADMIN_TOKEN", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token):
        raise RuntimeError("Задайте случайный AELSHORT_ADMIN_TOKEN длиной от 32 символов")
    return {
        "db": Path(os.environ.get("AELSHORT_DATABASE", ROOT / "data" / "links.sqlite3")),
        "origin": origin,
        "partner_hosts": partner_hosts,
        "auth": b"Basic " + base64.b64encode(f"team:{token}".encode()),
        "csrf": hmac.new(token.encode(), b"aelprod-admin-form-v1", hashlib.sha256).hexdigest(),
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


def initialize(config):
    os.umask(0o077)
    config["db"].parent.mkdir(parents=True, exist_ok=True)
    with database(config) as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS links (
                code TEXT PRIMARY KEY NOT NULL,
                destination TEXT NOT NULL,
                campaign TEXT NOT NULL,
                channel TEXT NOT NULL,
                placement TEXT NOT NULL,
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
    prune(config)


def prune(config):
    with database(config) as conn:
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


def approved_destination(value, partner_hosts=()):
    if not value or len(value) > 1600 or any(ord(char) <= 32 or ord(char) == 127 for char in value):
        raise ValueError("Укажи полный HTTPS-адрес публичной страницы.")
    try:
        parts = urlsplit(value)
        path = unquote(parts.path or "/", errors="strict")
        query = parse_qs(parts.query, keep_blank_values=True, max_num_fields=5, errors="strict")
    except ValueError as exc:
        raise ValueError("Проверь формат адреса назначения.") from exc
    host = parts.netloc.lower()
    if parts.scheme != "https" or parts.fragment:
        raise ValueError("Нужен HTTPS-адрес без фрагмента.")
    segments = path.strip("/").lower().split("/")
    if (not SAFE_PATH.fullmatch(path) or "//" in path or
            any(part in PRIVATE_SEGMENTS or part in {".", ".."} for part in segments)):
        raise ValueError("Укажи адрес публичной страницы события или материала.")
    if any(key not in ALLOWED_QUERY or len(vals) != 1 or
           not TRACKING_TAG.fullmatch(vals[0]) for key, vals in query.items()):
        raise ValueError("В адрес можно добавить только обычные UTM-метки.")
    if host == "t.me":
        allowed = bool(re.fullmatch(r"/(?:s/)?[A-Za-z][A-Za-z0-9_]{3,31}(?:/[0-9]+)?/?", path))
        allowed = allowed and not {"share", "proxy", "socks", "login", "joinchat", "addlist"}.intersection(segments)
    elif host == "vk.com":
        allowed = bool(re.fullmatch(r"/[A-Za-z0-9_][A-Za-z0-9_.-]{1,79}/?", path))
        allowed = allowed and not {"away.php", "redirect.php", "login.php", "authorize", "share.php"}.intersection(segments)
    elif re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.timepad\.ru", host):
        allowed = bool(re.fullmatch(r"/event/[0-9]+/?", path))
    else:
        allowed = host == "aelita-production.ru" or host in partner_hosts
    if not allowed:
        raise ValueError("Укажи публичную страницу Аэлиты, мероприятие Timepad, страницу Telegram или VK либо согласованный домен партнёра.")
    return urlunsplit(("https", host, path,
                       urlencode([(key, vals[0]) for key, vals in query.items()]), ""))


def checked_code(value, origin):
    raw = value.strip()
    if valid_code(raw):
        return raw
    if not raw or len(raw) > 1024:
        return None
    if any(raw.lower().startswith(urlsplit(item).netloc + "/") for item in (*PUBLIC_SHORT_ORIGINS, origin)):
        raw = "https://" + raw
    try:
        parts = urlsplit(raw)
    except ValueError:
        return None
    if f"{parts.scheme}://{parts.netloc.lower()}" not in (*PUBLIC_SHORT_ORIGINS, origin):
        return None
    code = parts.path.strip("/")
    return code if valid_code(code) else None


def lookup(config, code):
    if not valid_code(code):
        return None
    if store := config.get("store"):
        return store.lookup(code)
    with database(config) as conn:
        return conn.execute("SELECT * FROM links WHERE code = ?", (code,)).fetchone()


def click_counts(request):
    if request.method != "GET":
        return False
    agent = request.headers.get("user-agent", "")
    purpose = " ".join(request.headers.get(name, "") for name in ("sec-purpose", "purpose", "x-purpose"))
    return bool(agent and not BOT.search(agent) and not re.search(r"prefetch|prerender|preview", purpose, re.I))


def add_click(config, code):
    day = datetime.now(MSK).date()
    if store := config.get("store"):
        store.add_click(code, day, RETENTION_DAYS)
        return
    try:
        with database(config, timeout=0.25) as conn:
            conn.execute("""
                INSERT INTO daily_clicks (code, day, total)
                SELECT code, ?, 1 FROM links WHERE code = ? AND active = 1
                ON CONFLICT(code, day) DO UPDATE SET total = total + 1
            """, (day.isoformat(), code))
    except sqlite3.Error:
        LOG.warning("Один переход не попал в суточный итог")


def render(template, **values):
    return Template((ROOT / "templates" / f"{template}.html").read_text(encoding="utf-8")).substitute(values)


def page(title, body, code=200, *, robots="noindex,nofollow", scripts=""):
    return HTMLResponse(render("base", title=escape(title), body=body, robots=robots,
                               scripts=scripts, year=datetime.now(MSK).year), status_code=code)


def home(request):
    mark = (ROOT / "templates" / "aelita-mark.html").read_text(encoding="utf-8")
    return page("Короткие ссылки Аэлиты", render("home", mark=mark), robots="index,follow")


def privacy(request):
    return page("Статистика и данные", render("privacy"))


def verify(request):
    config = request.app.state.config
    raw = request.path_params.get("code", request.query_params.get("link", ""))
    code = checked_code(raw, config["origin"])
    row = lookup(config, code) if code else None
    if row is None:
        return page("Ссылка не найдена", render("result", status="Проверка ссылки",
                    title="Ссылка не найдена", detail="Проверьте адрес из афиши или сообщения.",
                    target="", action=""), 404)
    if not row["active"]:
        return page("Ссылка отключена", render("result", status="Выпущена Аэлитой",
                    title="Ссылка отключена", detail="Команда Аэлиты остановила переход по этой ссылке.",
                    target="", action=""), 410)
    try:
        destination = escape(approved_destination(row["destination"], config["partner_hosts"]))
    except ValueError:
        return PlainTextResponse("Переход временно недоступен.", status_code=503)
    detail = render("result", status="Выпущена Аэлитой", title="Официальная ссылка",
                    detail="Перед переходом можно сверить адрес назначения.",
                    target=f'<p class="target">{destination}</p>',
                    action=f'<a class="button" href="/{code}">Перейти по ссылке <span aria-hidden="true">→</span></a>')
    return page("Официальная ссылка", detail)


def redirect(request):
    config = request.app.state.config
    code = request.path_params["code"]
    row = lookup(config, code)
    if row is None or not row["active"]:
        return verify(request)
    try:
        destination = approved_destination(row["destination"], config["partner_hosts"])
    except ValueError:
        return PlainTextResponse("Переход временно недоступен.", status_code=503)
    if click_counts(request):
        add_click(config, code)
    return RedirectResponse(destination, status_code=302)


def authorize(request):
    supplied = request.headers.get("authorization", "").encode()
    if not hmac.compare_digest(supplied, request.app.state.config["auth"]):
        return PlainTextResponse("Вход для команды Аэлиты.", status_code=401,
                                 headers={"WWW-Authenticate": 'Basic realm="AELITA team", charset="UTF-8"'})
    return None


def chosen_period(request):
    value = request.query_params.get("days", "30")
    return value if value in PERIODS else "30"


def stats(config, days):
    if store := config.get("store"):
        return store.stats(cutoff(days))
    with database(config) as conn:
        return conn.execute("""
            SELECT l.*, COALESCE(SUM(d.total), 0) AS clicks
            FROM links l
            LEFT JOIN daily_clicks d ON d.code = l.code AND d.day >= ?
            GROUP BY l.code
            ORDER BY l.created_at DESC, l.code
        """, (cutoff(days),)).fetchall()


def display_origin(request, config):
    host = request.url.netloc.lower()
    for origin in (*PUBLIC_SHORT_ORIGINS, config["origin"]):
        if host == urlsplit(origin).netloc:
            return origin
    return config["origin"]


def dashboard(request, error="", code=200, fields=None):
    config = request.app.state.config
    days = chosen_period(request)
    rows = stats(config, int(days))
    origin = display_origin(request, config)
    fields = fields or {}
    channels = "".join(
        f'<option value="{key}"{" selected" if fields.get("channel") == key else ""}>{escape(label)}</option>'
        for key, label in CHANNELS.items()
    )
    periods = "".join(
        f'<option value="{value}"{" selected" if value == days else ""}>{value} дн.</option>'
        for value in sorted(PERIODS, key=int)
    )
    table = "".join(render("row", code=row["code"], url=escape(f'{origin}/{row["code"]}'),
                           short=escape(f'{urlsplit(origin).netloc}/{row["code"]}'),
                           campaign=escape(row["campaign"]), placement=escape(row["placement"]),
                           channel=escape(CHANNELS[row["channel"]]), clicks=row["clicks"],
                           state="Работает" if row["active"] else "Отключена",
                           toggle="Отключить" if row["active"] else "Включить",
                           next_state=int(not row["active"]), csrf=config["csrf"]) for row in rows)
    failure = f'<p class="form-error" role="alert">{escape(error)}</p>' if error else ""
    body = render("admin", channels=channels, table=table, periods=periods, days=days,
                  csrf=config["csrf"], clicks=sum(row["clicks"] for row in rows), count=len(rows),
                  error=failure, empty='<p class="empty">Выпусти первую ссылку для конкретного размещения.</p>' if not rows else "",
                  **{field: escape(fields.get(field, "")) for field in ("destination", "campaign", "placement", "code")})
    return page("Кабинет команды", body, code, scripts='<script defer src="/assets/qrcode.js"></script><script defer src="/assets/admin.js"></script>')


def admin(request):
    denied = authorize(request)
    return denied if denied is not None else dashboard(request)


async def checked_form(request):
    config = request.app.state.config
    if request.headers.get("origin") not in (*PUBLIC_SHORT_ORIGINS, config["origin"]):
        raise PermissionError
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("Ожидалась форма кабинета.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 8192:
            raise ValueError("Форма слишком длинная.")
        data.extend(chunk)
    fields = {key: values[0] for key, values in parse_qs(
        data.decode("utf-8"), keep_blank_values=True, max_num_fields=12, errors="strict"
    ).items()}
    if not hmac.compare_digest(fields.get("csrf", "").encode(), config["csrf"].encode()):
        raise PermissionError
    return fields


def label(value, field):
    result = value.strip()
    if not 1 <= len(result) <= 100 or any(ord(ch) < 32 or ord(ch) == 127 for ch in result):
        raise ValueError(f'Заполни поле «{field}» (до 100 символов).')
    return result


def save_link(config, fields):
    destination = approved_destination(fields.get("destination", "").strip(), config["partner_hosts"])
    code = fields.get("code", "").strip()
    if code and not valid_code(code):
        raise ValueError("Для кода используй строчные латинские буквы, цифры и дефис.")
    campaign = label(fields.get("campaign", ""), "Кампания")
    placement = label(fields.get("placement", ""), "Размещение")
    channel = fields.get("channel", "")
    if channel not in CHANNELS:
        raise ValueError("Выбери канал размещения.")
    for _ in range(5):
        new_code = code or secrets.token_hex(4)
        created = datetime.now(timezone.utc).isoformat()
        if store := config.get("store"):
            inserted = store.insert_link(new_code, destination, campaign, channel, placement, created)
        else:
            with database(config) as conn:
                inserted = conn.execute("""
                    INSERT INTO links (code, destination, campaign, channel, placement, created_at)
                    VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(code) DO NOTHING
                """, (new_code, destination, campaign, channel, placement, created)).rowcount
        if inserted:
            return
        if code:
            break
    raise ValueError("Этот код занят. Укажи другой код.")


def set_state(config, code, active):
    if store := config.get("store"):
        return store.set_state(code, active)
    with database(config) as conn:
        return conn.execute("UPDATE links SET active = ? WHERE code = ?", (int(active), code)).rowcount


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
            await run_in_threadpool(save_link, config, fields)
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
    return RedirectResponse("/admin/", status_code=303)


def csv_cell(text):
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def csv_report(request):
    denied = authorize(request)
    if denied is not None:
        return denied
    config = request.app.state.config
    begin = cutoff(int(chosen_period(request)))
    origin = display_origin(request, config)
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["Дата (МСК)", "Ссылка", "Кампания", "Канал", "Размещение", "Переходы"])
    if store := config.get("store"):
        rows = store.report(begin)
    else:
        with database(config) as conn:
            rows = conn.execute("""
                SELECT d.day, d.total, l.code, l.campaign, l.channel, l.placement
                FROM daily_clicks d JOIN links l ON l.code = d.code
                WHERE d.day >= ? ORDER BY d.day DESC, l.code
            """, (begin,)).fetchall()
    for row in rows:
        writer.writerow([row["day"], f'{origin}/{row["code"]}', csv_cell(row["campaign"]),
                         CHANNELS[row["channel"]], csv_cell(row["placement"]), row["total"]])
    return Response(output.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="aelprod-clicks.csv"'})


def health(request):
    config = request.app.state.config
    if store := config.get("store"):
        store.health()
    else:
        with database(config) as conn:
            conn.execute("SELECT 1 FROM links LIMIT 1").fetchone()
    return PlainTextResponse("ok")


async def headers(request, call_next):
    response = await call_next(request)
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; base-uri 'none'; "
        "object-src 'none'; frame-ancestors 'none'; form-action 'self'"
    )
    response.headers.setdefault("Cache-Control", "no-store")
    if request.url.path != "/":
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response


app = Starlette(
    lifespan=lifespan,
    middleware=[Middleware(BaseHTTPMiddleware, dispatch=headers)],
    routes=[
        Route("/", home),
        Route("/privacy", privacy),
        Route("/check", verify),
        Route("/check/{code}", verify),
        Route("/admin", lambda request: RedirectResponse("/admin/")),
        Route("/admin/", admin),
        Route("/admin/links", admin_change, methods=["POST"]),
        Route("/admin/links/{code}/state", admin_change, methods=["POST"]),
        Route("/admin/clicks.csv", csv_report),
        Route("/healthz", health),
        Mount("/assets", StaticFiles(directory=ROOT / "assets")),
        Route("/{code}", redirect),
    ],
)
