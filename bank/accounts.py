"""Авторизация для операторов и руководителей."""

import hashlib
import hmac
import re
import secrets
import time

from .validation import Problem, choice, field

LIFETIME = 7 * 86400
DEMO_EMAILS = {"manager": "manager@example.test", "operator": "operator@example.test"}
ITERATIONS = 600_000


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS).hex()


def credentials(data):
    email = field(data, "email", "Почта", 120).lower()
    password = data.get("password")
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise Problem(422, "Проверьте адрес электронной почты.")
    if not isinstance(password, str) or not 8 <= len(password) <= 128:
        raise Problem(422, "Пароль должен содержать от 8 до 128 символов.")
    return email, password


def register(db, data):
    name = field(data, "name", "Имя", 50)
    email, password = credentials(data)
    if db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone():
        raise Problem(409, "Эта почта уже зарегистрирована.")
    # В чистой базе руководителем становится только первый пользователь.
    role = (
        "operator"
        if db.execute("SELECT 1 FROM users LIMIT 1").fetchone()
        else "manager"
    )
    if data.get("role", role) != role:
        raise Problem(403, "Самостоятельное назначение роли недоступно.")
    salt = secrets.token_bytes(16)
    stored = salt.hex() + ":" + password_hash(password, salt)
    return db.execute(
        "INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)",
        (name, email, stored, role),
    ).lastrowid


def login(db, data):
    email, password = credentials(data)
    row = db.execute("SELECT id,password FROM users WHERE email=?", (email,)).fetchone()
    if row and row["password"]:
        salt, expected = row["password"].split(":")
        if hmac.compare_digest(password_hash(password, bytes.fromhex(salt)), expected):
            return row["id"]
    raise Problem(401, "Неверная почта или пароль.")


def demo_user(db, role="manager"):
    choice(role, DEMO_EMAILS, "Роль")
    row = db.execute(
        "SELECT id FROM users WHERE email=? AND password IS NULL", (DEMO_EMAILS[role],)
    ).fetchone()
    return row[0] if row else None


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def current_user(db, token):
    row = db.execute(
        """SELECT u.id,u.name,u.email,u.role FROM users AS u
                      JOIN sessions AS s ON u.id=s.user_id
                      WHERE s.digest=? AND s.expires>?""",
        (digest(token), time.time()),
    ).fetchone()
    return dict(row) if row else None


def end_session(db, token):
    db.execute(
        "DELETE FROM sessions WHERE digest=? OR expires<=?",
        (digest(token), time.time()),
    )


def new_session(db, user_id, old_token):
    end_session(db, old_token)
    token = secrets.token_urlsafe(32)
    db.execute(
        "INSERT INTO sessions VALUES (?,?,?)",
        (digest(token), user_id, int(time.time()) + LIFETIME),
    )
    return token
