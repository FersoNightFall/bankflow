"""Синтетическое отделение. Операции проходят через тот же код, что и формы."""

from datetime import datetime, timedelta
from random import Random

from .accounts import DEMO_EMAILS
from .service import decide, save_client, submit

NAMES = [
    "Соколова Анна",
    "Волков Иван",
    "Миронова Елена",
    "Шишкин Кирилл",
    "Новикова София",
    "Громов Максим",
    "Лебедева Дарья",
    "Орлов Никита",
    "Васильев Лев",
    "Белова Полина",
    "Карпов Даниил",
    "Морозова Ольга",
    "Ильин Вадим",
    "Осипова Алиса",
    "Белов Артём",
    "Смирнова Юлия",
    "Фомин Андрей",
    "Королёва Мария",
    "Крылов Антон",
    "Медведева Ева",
    "Мельников Павел",
    "Котова Полина",
    "Савельев Олег",
    "Ларина Дарья",
    "Романова Ангелина",
    "Кузнецов Михаил",
    "Куликова Алёна",
    "Захаров Арсений",
    "Логинова Наталья",
    "Субботин Роман",
    "Сергеев Сергей",
    "Гусева Ксения",
]


def seed(db):
    roles = {}
    for role, name in (("manager", "Елена Орлова"), ("operator", "Дмитрий Большаков")):
        uid = db.execute(
            "INSERT INTO users(name,email,role) VALUES(?,?,?)",
            (name, DEMO_EMAILS[role], role),
        ).lastrowid
        roles[role] = {"id": uid, "role": role}
    op, chief = roles["operator"], roles["manager"]
    rng = Random(42)
    end = datetime.now().replace(second=0, microsecond=0)
    index = 0

    def request(when, kind, account, value=0, target=None, action="approve", note=""):
        nonlocal index
        index += 1
        data = {
            "kind": kind,
            "nonce": f"demo-{index:05}",
            "amount": value * 100,
            "note": note,
            "target_id": target,
        }
        data["client_id" if kind == "open" else "account_id"] = account
        item, _ = submit(db, op, data, at=(when - timedelta(minutes=1)).isoformat())
        if action:
            detail = {
                "action": action,
                "reason": "Нужно уточнить реквизиты" if action == "reject" else "",
            }
            decide(
                db,
                op if action == "cancel" else chief,
                item["id"],
                detail,
                at=when.isoformat(),
            )

    base = end - timedelta(days=45)
    for i, name in enumerate(NAMES, 1):
        when = base + timedelta(minutes=15 * i)
        save_client(
            db, op, {"name": name, "phone": f"+7000000{i:04}"}, at=when.isoformat()
        )
        if i <= 29:
            request(when + timedelta(minutes=3), "open", i)
            amount = {1: 125000, 2: 36500}.get(i, rng.randrange(95, 290) * 1000)
            request(when + timedelta(minutes=9), "deposit", i, amount)
    request(base + timedelta(days=1), "open", 5)
    request(base + timedelta(days=2), "close", 30)
    request(base + timedelta(days=3), "block", 29)
    # Поступления и выдачи по кассе. Переводы внутри отделения их не меняют.
    for days in reversed(range(30)):
        when = (
            (end - timedelta(days=days)).replace(hour=10, minute=10)
            if days
            else end.replace(hour=0, minute=0)
        )
        add = (
            [78000, 96500, 69000, 124000, 102500, 149000, 136500][6 - days]
            if days < 7
            else rng.randrange(70, 145) * 1000
        )
        take = (
            [34500, 57000, 46000, 72500, 53500, 84500, 63000][6 - days]
            if days < 7
            else rng.randrange(32, 76) * 1000
        )
        moves = [
            ("deposit", 3 + days % 22, add // 2, None),
            ("withdraw", 3 + (days + 5) % 22, take, None),
            ("deposit", 3 + (days + 11) % 22, add - add // 2, None),
            ("transfer", 26, rng.randint(5, 25) * 100, 27),
        ]
        for k, (kind, aid, amount, target) in enumerate(moves):
            at = when + timedelta(
                minutes=(
                    k * 28
                    if days
                    else min(k * 17, max(0, (end - when).seconds // 60 - 45))
                )
            )
            request(at, kind, aid, amount, target)
        if days % 4 == 1:
            request(at, "withdraw", 25, 1000, action="reject")
        if days % 6 == 2:
            request(at, "deposit", 12, 500, action="cancel")
    for i, (kind, account, val, target, note) in enumerate(
        [
            ("unblock", 29, 0, None, "Клиент обратился в отделение"),
            ("block", 17, 0, None, "По просьбе клиента"),
            ("deposit", 14, 32000, None, "Через кассу"),
            ("withdraw", 8, 8500, None, "Выдача через кассу"),
            ("open", 31, 0, None, "Рублёвый счёт"),
            ("deposit", 3, 45000, None, "Пополнение в отделении"),
            ("transfer", 1, 12500, 2, "Перевод между клиентами"),
        ]
    ):
        request(
            end - timedelta(minutes=(6 - i) * 6), kind, account, val, target, None, note
        )
