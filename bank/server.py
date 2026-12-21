"""HTTP-слой. Статические файлы и JSON API находятся на одном адресе."""

import json
import re
import sqlite3
import traceback
from datetime import date
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from . import accounts, database, reports, service
from .validation import Problem

WEB = Path(__file__).resolve().parents[1] / "web"
ASSETS = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
    "/mark.svg": ("mark.svg", "image/svg+xml"),
}
ASSETS["/icons.svg"] = ("icons.svg", "image/svg+xml")
for filename in ("regular.woff", "bold.woff"):
    ASSETS["/" + filename] = (filename, "font/woff")
MAX_BODY = 64 * 1024


def endpoint(db, method, path, query, data, token):
    """Возвращает HTTP-код, результат и, при входе/выходе, новую cookie."""
    user = accounts.current_user(db, token)
    if method == "GET" and path == "/api/health":
        db.execute("SELECT COUNT(*) FROM requests")
        return 200, {"status": "ok", "database": "sqlite"}, None
    if method == "GET" and path == "/api/session":
        return (
            200,
            {
                "user": user,
                "demo": bool(accounts.demo_user(db)),
                "setup": not db.execute("SELECT 1 FROM users LIMIT 1").fetchone(),
                "kinds": service.KINDS,
                "states": service.STATES,
                "accountStates": service.ACCOUNT_STATES,
                "today": date.today().isoformat(),
            },
            None,
        )
    if method == "POST" and path in ("/api/demo", "/api/login", "/api/register"):
        if path == "/api/demo":
            uid = accounts.demo_user(db, data.get("role", "manager"))
            if uid is None:
                raise Problem(403, "В этой базе нет деморежима.")
        elif path == "/api/login":
            uid = accounts.login(db, data)
        else:
            uid = accounts.register(db, data)
        new_token = accounts.new_session(db, uid, token)
        return (
            (201 if path == "/api/register" else 200),
            {"user": accounts.current_user(db, new_token)},
            new_token,
        )
    if method == "POST" and path == "/api/logout":
        accounts.end_session(db, token)
        return 200, {"ok": True}, ""
    if not user:
        raise Problem(401, "Войдите в систему.")
    return route(db, user, method, path, query, data)


def route(db, user, method, path, query, data):
    entity = path.removeprefix("/api/")
    resources = ("clients", "accounts", "requests", "entries", "events")
    if not path.startswith("/api/"):
        raise Problem(404, "Маршрут не найден.")
    if method == "GET":
        if entity == "state":
            return (
                200,
                {
                    **{k: reports.collection(db, k, {}) for k in resources},
                    "report": reports.summary(db, query),
                },
                None,
            )
        if entity == "report":
            return 200, reports.summary(db, query), None
        if entity in resources:
            return 200, {entity: reports.collection(db, entity, query)}, None
        if entity in ("requests.csv", "entries.csv", "report.csv"):
            return 200, reports.export(db, entity[:-4], query), None
    if method == "POST":
        if entity == "clients":
            return 201, service.save_client(db, user, data), None
        if entity == "requests":
            item, fresh = service.submit(db, user, data)
            return (201 if fresh else 200), item, None
    match = re.fullmatch(
        r"(requests|accounts|clients)/([1-9][0-9]{0,17})(/decision)?", entity
    )
    if match:
        table, key, suffix = match.groups()
        key = int(key)
        if table == "requests" and suffix and method == "POST":
            return 200, service.decide(db, user, key, data), None
        if not suffix and method == "PATCH" and table == "clients":
            return 200, service.save_client(db, user, data, key), None
        if not suffix and method == "GET":
            result = service.row(db, table, key)
            if table == "requests":
                result["entries"] = reports.listing(
                    db, "SELECT * FROM entries WHERE request_id=? ORDER BY id", (key,)
                )
                result["history"] = reports.listing(
                    db, reports.EVENTS + " WHERE e.request_id=? ORDER BY e.id", (key,)
                )
            return 200, result, None
    raise Problem(404, "Маршрут не найден.")


class Handler(BaseHTTPRequestHandler):
    server_version = "BankFlow/1.0"
    sys_version = ""

    def log_request(self, code="-", size="-"):
        # Не выводим в консоль пользовательский текст из параметров URL.
        self.log_message("%s %s %s", self.command, self.path.split("?")[0], code)

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def send(self, code, payload, mime="application/json", cookie=None):
        if not isinstance(payload, bytes):
            payload = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header(
            "Content-Type",
            mime
            + (
                "; charset=utf-8"
                if mime.startswith(("text/", "application/json"))
                else ""
            ),
        )
        self.send_header("Content-Length", str(len(payload)))
        self.send_header(
            "Cache-Control",
            "public, max-age=86400"
            if mime in ("image/jpeg", "font/woff")
            else "no-store",
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'self'; object-src 'none'",
        )
        if mime == "text/csv":
            name = self.path.split("?")[0].rsplit("/", 1)[-1][:-4]
            self.send_header(
                "Content-Disposition", f'attachment; filename="{name}.csv"'
            )
        if cookie is not None:
            duration = accounts.LIFETIME if cookie else 0
            self.send_header(
                "Set-Cookie",
                f"bankflow_session={cookie}; HttpOnly; Path=/; SameSite=Strict; Max-Age={duration}",
            )
        self.end_headers()
        self.wfile.write(payload)

    def read_json(self):
        length = self.headers.get("Content-Length", "0")
        if (
            not length.isdecimal()
            or len(length) > 10
            or self.headers.get("Transfer-Encoding")
        ):
            raise Problem(400, "Неверная длина запроса.")
        if int(length) > MAX_BODY:
            raise Problem(413, "Слишком большой объём данных.")
        if length == "0":
            return {}
        if self.headers.get_content_type() != "application/json":
            raise Problem(415, "Ожидается application/json.")
        try:
            raw = self.rfile.read(int(length)).decode("utf-8")
            data = json.loads(raw)
            json.dumps(data, ensure_ascii=False).encode()
        except (ValueError, RecursionError):
            raise Problem(400, "Проверьте синтаксис JSON.") from None
        if not isinstance(data, dict):
            raise Problem(400, "Ожидается объект JSON.")
        return data

    def dispatch(self):
        try:
            port = self.server.server_port
            hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
            if port == 80:
                hosts.update(("127.0.0.1", "localhost"))
            host = self.headers.get("Host", "").lower()
            origin = self.headers.get("Origin")
            if host not in hosts or (origin and origin != "http://" + host):
                raise Problem(403, "Используйте локальный адрес приложения.")
            url = urlsplit(self.path)
            if self.command == "GET" and url.path in ASSETS:
                name, mime = ASSETS[url.path]
                return self.send(200, (WEB / name).read_bytes(), mime)
            query = dict(parse_qsl(url.query, max_num_fields=40))
            cookies = SimpleCookie(self.headers.get("Cookie", ""))
            token = (
                cookies["bankflow_session"].value
                if "bankflow_session" in cookies
                else ""
            )
            write = self.command != "GET"
            data = self.read_json() if write else {}
            with database.transaction(self.server.db_path, write=write) as db:
                code, payload, cookie = endpoint(
                    db, self.command, url.path, query, data, token
                )
            mime = "text/csv" if isinstance(payload, bytes) else "application/json"
            self.send(code, payload, mime, cookie)
        except Problem as exc:
            self.send(exc.status, {"error": str(exc)})
        except (CookieError, ValueError):
            self.send(400, {"error": "Проверьте параметры запроса."})
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            return
        except sqlite3.OperationalError:
            traceback.print_exc()
            self.send(503, {"error": "База данных недоступна. Повторите запрос."})
        except Exception:  # noqa: BLE001 — граница HTTP, подробности остаются на сервере
            traceback.print_exc()
            self.send(500, {"error": "Внутренняя ошибка. Проверьте терминал сервера."})

    do_GET = do_POST = do_PATCH = do_DELETE = do_PUT = dispatch


def create_server(path, port=8000, demo=True):
    database.initialize(path, demo)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.db_path = path
    return server
