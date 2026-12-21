"""Списки, выписки, динамика по дням и сверка остатков."""

import csv
import io
from datetime import date, timedelta

from .service import KINDS, STATES, row
from .validation import Problem, choice, positive

REQUESTS = """SELECT r.*, c.name AS client, d.name AS recipient, a.name AS author, m.name AS reviewer
 FROM requests r JOIN clients c ON c.id=r.client_id JOIN users a ON a.id=r.author_id
 LEFT JOIN accounts t ON t.id=r.target_id LEFT JOIN clients d ON d.id=t.client_id
 LEFT JOIN users m ON m.id=r.reviewer_id"""
ACCOUNTS = (
    """SELECT a.*,c.name AS client FROM accounts a JOIN clients c ON c.id=a.client_id"""
)
ENTRIES = """SELECT e.*, r.kind, c.name AS client, r.note
 FROM entries e JOIN requests r ON e.request_id=r.id JOIN accounts a ON e.account_id=a.id
 JOIN clients c ON c.id=a.client_id"""
EVENTS = """SELECT e.*,c.name AS client,u.name AS actor FROM events e JOIN clients c ON c.id=e.client_id JOIN users u ON e.actor_id=u.id"""


def listing(db, sql, params=()):
    return [dict(r) for r in db.execute(sql, params)]


def days_in(query):
    return int(choice(query.get("days", "7"), ("7", "14", "30"), "Период"))


def period(n):
    return [(date.today() - timedelta(days=i)).isoformat() for i in reversed(range(n))]


def summary(db, query):
    dates = period(days_in(query))
    trend = {d: {"day": d, "deposit": 0, "withdraw": 0, "transfer": 0} for d in dates}
    for item in db.execute(
        """SELECT substr(resolved_at,1,10) day,kind,SUM(amount) value FROM requests
         WHERE status='approved' AND amount>0 AND resolved_at>=? GROUP BY day,kind""",
        (dates[0],),
    ):
        if item["day"] in trend:
            trend[item["day"]][item["kind"]] = item["value"]
    # Перевод представлен двумя проводками, но в обороте учитывается один раз.
    totals = {
        kind: sum(day[kind] for day in trend.values())
        for kind in ("deposit", "withdraw", "transfer")
    }
    states = {k: 0 for k in STATES}
    for status, total in db.execute(
        "SELECT status,COUNT(*) FROM requests WHERE created_at>=? GROUP BY status",
        (dates[0],),
    ):
        states[status] = total
    mismatch = db.execute("""SELECT count(*) FROM accounts a WHERE a.balance !=
         (SELECT COALESCE(SUM(e.delta),0) FROM entries e WHERE e.account_id=a.id)""").fetchone()[
        0
    ]
    return {
        "days": list(trend.values()),
        "totals": totals,
        "states": states,
        "mismatch": mismatch,
    }


def collection(db, entity, query):
    if entity == "clients":
        return listing(db, "SELECT * FROM clients ORDER BY id DESC")
    if entity == "accounts":
        return listing(db, ACCOUNTS + " ORDER BY a.id")
    if entity == "entries":
        if query.get("account_id"):
            aid = query["account_id"]
            if (
                not aid.isascii()
                or not aid.isdigit()
                or len(aid) > 18
                or not positive(int(aid))
            ):
                raise Problem(422, "Проверьте номер счёта.")
            row(db, "accounts", int(aid))
            return listing(
                db, ENTRIES + " WHERE e.account_id=? ORDER BY e.id DESC", (int(aid),)
            )
        return listing(db, ENTRIES + " ORDER BY e.id DESC")
    if entity == "events":
        return listing(db, EVENTS + " ORDER BY e.id DESC")
    where, params = [], []
    for key, options in (("kind", KINDS), ("status", STATES)):
        if query.get(key):
            params.append(choice(query[key], options, key))
            where.append("r." + key + "=?")
    if query.get("days"):
        where.append("r.created_at>=?")
        params.append(period(days_in(query))[0])
    suffix = (" WHERE " + " AND ".join(where)) if where else ""
    return listing(db, REQUESTS + suffix + " ORDER BY r.id DESC", params)


def safe(v):
    if isinstance(v, str) and v.lstrip().startswith(("=", "-", "+", "@")):
        return "'" + v
    return v


def rub(value):
    return (
        ("-" if value < 0 else "")
        + str(abs(value) // 100)
        + ","
        + str(abs(value) % 100).zfill(2)
    )


def export(db, entity, query):
    data = []
    if entity == "entries":
        data.append(
            [
                "Дата",
                "Заявка",
                "Счёт",
                "Клиент",
                "Вид",
                "Изменение, руб.",
                "Остаток, руб.",
                "Примечание",
            ]
        )
        for e in collection(db, entity, query):
            data.append(
                [
                    e["created_at"],
                    e["request_id"],
                    e["account_id"],
                    e["client"],
                    KINDS[e["kind"]],
                    rub(e["delta"]),
                    rub(e["balance_after"]),
                    safe(e["note"]),
                ]
            )
    elif entity == "requests":
        data.append(
            [
                "Номер",
                "Создана",
                "Клиент",
                "Тип",
                "Счёт",
                "Счёт получателя",
                "Сумма, руб.",
                "Статус",
                "Автор",
                "Решение принял",
                "Дата решения",
                "Примечание",
                "Причина",
            ]
        )
        for r in collection(db, entity, query):
            data.append(
                [
                    r["id"],
                    r["created_at"],
                    r["client"],
                    KINDS[r["kind"]],
                    r["account_id"],
                    r["target_id"],
                    rub(r["amount"]),
                    STATES[r["status"]],
                    r["author"],
                    r["reviewer"],
                    r["resolved_at"],
                    safe(r["note"]),
                    safe(r["reason"]),
                ]
            )
    else:
        data.append(["Дата", "Пополнения, руб.", "Снятия, руб.", "Переводы, руб."])
        stats = summary(db, query)
        for day in stats["days"] + [dict(stats["totals"], day="Итого")]:
            data.append(
                [
                    day["day"],
                    rub(day["deposit"]),
                    rub(day["withdraw"]),
                    rub(day["transfer"]),
                ]
            )
    buf = io.StringIO(newline="")
    csv.writer(buf, delimiter=";").writerows(data)
    return buf.getvalue().encode("utf-8-sig")
