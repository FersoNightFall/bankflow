"""Операции отделения. Все суммы выражены целым числом копеек."""

import re
from datetime import datetime

from .validation import Problem, choice, field, number, positive

LIMIT = 999_999_999_999
KINDS = {
    "transfer": "Перевод",
    "deposit": "Пополнение",
    "withdraw": "Снятие",
    "open": "Открытие счёта",
    "block": "Блокировка",
    "unblock": "Разблокировка",
    "close": "Закрытие счёта",
}
STATES = {
    "pending": "На рассмотрении",
    "approved": "Исполнена",
    "rejected": "Отклонена",
    "cancelled": "Отозвана",
}
ACCOUNT_STATES = {"active": "Активен", "blocked": "Заблокирован", "closed": "Закрыт"}
MONETARY = ("deposit", "withdraw", "transfer")


def now():
    return datetime.now().isoformat(timespec="seconds")


def require(user, role):
    if user["role"] != role:
        raise Problem(403, "У этой роли нет прав на данное действие.")


def row(db, table, key):
    labels = {"clients": "Клиент", "accounts": "Счёт", "requests": "Заявка"}
    if table not in labels or not positive(key):
        raise Problem(422, "Проверьте идентификатор записи.")
    result = db.execute(f"SELECT * FROM {table} WHERE id=?", (key,)).fetchone()
    if result is None:
        raise Problem(404, "Запись не найдена.")
    return dict(result)


def record(db, user, client, action, stamp, request=None):
    db.execute(
        """INSERT INTO events(actor_id,client_id,action,created_at,request_id)
        VALUES (?,?,?,?,?)""",
        (user["id"], client, action, stamp, request),
    )


def save_client(db, user, data, cid=None, *, at=None):
    require(user, "operator")
    stamp = at or now()
    current = row(db, "clients", cid) if cid is not None else {}
    if current and (
        not positive(data.get("revision")) or current["revision"] != data["revision"]
    ):
        raise Problem(409, "Данные клиента изменились. Откройте карточку заново.")
    form = current | data
    name = " ".join(field(form, "name", "ФИО", 90).split())
    if (
        len(name.split()) < 2
        or not re.fullmatch("[А-Яа-яЁёA-Za-z' -]+", name)
        or not all(any(ch.isalpha() for ch in w) for w in name.split())
    ):
        raise Problem(422, "Введите фамилию и имя буквами.")
    phone = re.sub(r"[ ()-]", "", field(form, "phone", "Телефон", 25))
    if not re.fullmatch(r"(?:[+]7|8)[0-9]{10}", phone):
        raise Problem(422, "Введите телефон в формате +7 000 000-00-00.")
    phone = "+7" + phone[-10:]
    if db.execute(
        "SELECT 1 FROM clients WHERE phone=? AND id<>?", (phone, cid or 0)
    ).fetchone():
        raise Problem(409, "Клиент с таким телефоном уже есть.")
    if cid is None:
        cid = db.execute(
            "INSERT INTO clients(name,phone,created_at) VALUES(?,?,?)",
            (name, phone, stamp),
        ).lastrowid
        action = "Клиент зарегистрирован"
    else:
        db.execute(
            "UPDATE clients SET name=?,phone=?,revision=revision+1 WHERE id=?",
            (name, phone, cid),
        )
        action = "Данные клиента изменены"
    record(db, user, cid, action, stamp)
    return row(db, "clients", cid)


def validate_accounts(db, r):
    """Повторная проверка при исполнении учитывает изменения после подачи."""
    kind = r["kind"]
    if kind == "open":
        return
    source = row(db, "accounts", r["account_id"])
    if source["client_id"] != r["client_id"]:
        raise Problem(422, "Счёт принадлежит другому клиенту.")
    expected = "blocked" if kind == "unblock" else "active"
    if source["status"] != expected:
        raise Problem(409, "Текущий статус счёта не позволяет провести операцию.")
    if kind == "close" and source["balance"] != 0:
        raise Problem(409, "Закрыть можно только счёт с нулевым остатком.")
    if kind == "transfer":
        if r["target_id"] == r["account_id"]:
            raise Problem(422, "Выберите другой счёт получателя.")
        if row(db, "accounts", r["target_id"])["status"] != "active":
            raise Problem(409, "Счёт получателя недоступен.")
    if kind in ("transfer", "withdraw") and source["balance"] < r["amount"]:
        raise Problem(409, "Недостаточно средств на счёте.")
    if kind in ("deposit", "transfer"):
        recipient = source if kind == "deposit" else row(db, "accounts", r["target_id"])
        if recipient["balance"] + r["amount"] > LIMIT:
            raise Problem(409, "Превышен предел остатка в учебной базе.")


def submit(db, user, data, *, at=None):
    require(user, "operator")
    stamp = at or now()
    kind = choice(data.get("kind"), KINDS, "Операция")
    nonce = field(data, "nonce", "Ключ заявки", 80)
    if not re.fullmatch(r"[a-zA-Z0-9_-]{8,80}", nonce):
        raise Problem(422, "Некорректный ключ заявки.")
    amount = (
        number(data.get("amount"), "Сумма в копейках", 1, LIMIT)
        if kind in MONETARY
        else 0
    )
    if kind not in MONETARY and (
        "amount" in data and (type(data["amount"]) is not int or data["amount"] != 0)
    ):
        raise Problem(422, "Эта операция не требует суммы.")
    aid, target = data.get("account_id"), data.get("target_id")
    if kind == "open":
        if aid is not None:
            raise Problem(422, "Для открытия достаточно выбрать клиента.")
        cid = row(db, "clients", data.get("client_id"))["id"]
    else:
        cid = row(db, "accounts", aid)["client_id"]
        if "client_id" in data and (
            not positive(data["client_id"]) or data["client_id"] != cid
        ):
            raise Problem(422, "Выберите счёт этого клиента.")
    if (kind != "transfer" and target is not None) or (
        kind == "transfer" and not positive(target)
    ):
        raise Problem(422, "Проверьте счёт получателя.")
    req = {
        "kind": kind,
        "client_id": cid,
        "account_id": aid,
        "target_id": target,
        "amount": amount,
        "note": field(data, "note", "Примечание", 250, False),
        "author_id": user["id"],
        "nonce": nonce,
    }
    previous = db.execute(
        "SELECT * FROM requests WHERE author_id=? AND nonce=?", (user["id"], nonce)
    ).fetchone()
    if previous:
        # После открытия у заявки появляется номер нового счёта.
        for key, value in req.items():
            if key == "account_id" and kind == "open":
                continue
            if previous[key] != value:
                raise Problem(409, "Ключ уже использован для другой заявки.")
        return dict(previous), False
    validate_accounts(db, req)
    rid = db.execute(
        """INSERT INTO requests(kind,client_id,account_id,target_id,amount,note,author_id,nonce,created_at)
            VALUES (:kind,:client_id,:account_id,:target_id,:amount,:note,:author_id,:nonce,:created_at)""",
        req | {"created_at": stamp},
    ).lastrowid
    record(db, user, cid, "Заявка создана", stamp, rid)
    return row(db, "requests", rid), True


def post_entry(db, rid, aid, delta, stamp):
    updated = db.execute(
        """UPDATE accounts SET balance=balance+?
        WHERE id=? AND status='active' AND balance+? BETWEEN 0 AND ?""",
        (delta, aid, delta, LIMIT),
    )
    if updated.rowcount != 1:
        raise Problem(409, "Операция невозможна. Проверьте счёт и остаток.")
    db.execute(
        """INSERT INTO entries(request_id,account_id,delta,balance_after,created_at)
        SELECT ?,id,?,balance,? FROM accounts WHERE id=?""",
        (rid, delta, stamp, aid),
    )


def execute_request(db, r, stamp):
    validate_accounts(db, r)
    kind, aid, rid = r["kind"], r["account_id"], r["id"]
    if kind == "open":
        aid = db.execute(
            "INSERT INTO accounts(client_id,opened_at) VALUES(?,?)",
            (r["client_id"], stamp),
        ).lastrowid
        db.execute("UPDATE requests SET account_id=? WHERE id=?", (aid, rid))
    elif kind in MONETARY:
        change = r["amount"] if kind == "deposit" else -r["amount"]
        post_entry(db, rid, aid, change, stamp)
        if kind == "transfer":
            post_entry(db, rid, r["target_id"], -change, stamp)
    else:
        status = {"block": "blocked", "unblock": "active", "close": "closed"}[kind]
        db.execute("UPDATE accounts SET status=? WHERE id=?", (status, aid))


def decide(db, user, rid, data, *, at=None):
    stamp = at or now()
    action = choice(data.get("action"), ("approve", "reject", "cancel"), "Решение")
    req = row(db, "requests", rid)
    if action == "cancel":
        if req["author_id"] != user["id"] or user["role"] != "operator":
            raise Problem(403, "Отозвать заявку может только её автор.")
    else:
        require(user, "manager")
        if req["author_id"] == user["id"]:
            raise Problem(403, "Нельзя согласовать собственную заявку.")
    if req["status"] != "pending":
        raise Problem(409, "Заявка уже обработана. Обновите список.")
    reason = field(data, "reason", "Причина отказа", 250, action == "reject")
    if action == "approve":
        execute_request(db, req, stamp)
    status = {"approve": "approved", "reject": "rejected", "cancel": "cancelled"}[
        action
    ]
    db.execute(
        """UPDATE requests SET status=?,reviewer_id=?,resolved_at=?,reason=? WHERE id=?""",
        (status, user["id"], stamp, reason, rid),
    )
    record(db, user, req["client_id"], "Заявка " + STATES[status].lower(), stamp, rid)
    return row(db, "requests", rid)
