"""Интеграционные проверки реального HTTP-сервера с изолированной базой SQLite."""

import csv
import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

from backup import backup
from bank import database
from bank.server import create_server


class Client:
    def __init__(self, port):
        self.port = port
        self.cookie = ""

    def call(self, method, path, data=None, headers=None):
        h = {
            "Cookie": self.cookie,
            "Content-Type": "application/json",
            **(headers or {}),
        }
        body = (
            json.dumps(data).encode()
            if data is not None and not isinstance(data, bytes)
            else data
        )
        conn = HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request(method, path, body=body, headers=h)
            response = conn.getresponse()
            cookie = response.getheader("Set-Cookie")
            if cookie:
                self.cookie = cookie.split(";")[0]
            raw = response.read()
            value = (
                json.loads(raw)
                if response.getheader("Content-Type", "").startswith("application/json")
                else raw
            )
            return response.status, value
        finally:
            conn.close()


class ServerTests(unittest.TestCase):
    def setUp(self):
        quiet = patch("bank.server.Handler.log_request")
        quiet.start()
        self.addCleanup(quiet.stop)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.sqlite3"
        self.server = create_server(
            self.path, port=0, demo=self._testMethodName != "test_empty_setup"
        )
        self.addCleanup(self.server.server_close)
        self.thread = threading.Thread(
            target=self.server.serve_forever, args=(0.02,), daemon=True
        )
        self.thread.start()
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)
        self.client = Client(self.server.server_port)
        if self._testMethodName != "test_empty_setup":
            self.demo()

    def request(self, method, path, data=None, status=200, headers=None):
        code, body = self.client.call(method, "/api/" + path, data, headers)
        self.assertEqual(status, code, (path, body))
        return body

    def get(self, path, status=200):
        return self.request("GET", path, status=status)

    def demo(self, role="operator"):
        return self.request("POST", "demo", {"role": role})["user"]

    def add(self, kind="transfer", status=201, **extra):
        data = {"kind": kind, "nonce": "test-case-0001"}
        if kind == "open":
            data["client_id"] = 32
        else:
            data["account_id"] = 1
        if kind in ("transfer", "withdraw", "deposit"):
            data["amount"] = 1250050
        if kind == "transfer":
            data["target_id"] = 2
        return self.request("POST", "requests", data | extra, status)

    def decide(self, rid, action="approve", status=200, reason=""):
        return self.request(
            "POST",
            f"requests/{rid}/decision",
            {"action": action, "reason": reason},
            status,
        )

    def pair(self):
        return [self.get(f"accounts/{i}")["balance"] for i in [1, 2]]

    def test_health(self):
        self.assertEqual(self.get("health")["database"], "sqlite")
        self.get("missing", 404)

    def test_empty_setup(self):
        self.get("clients", 401)
        self.request("POST", "demo", {}, 403)
        person = {
            "name": "Алексей Петров",
            "email": "admin@example.test",
            "password": "test-pass-123",
        }
        self.assertEqual(
            self.request("POST", "register", person, 201)["user"]["role"], "manager"
        )
        self.assertEqual(self.get("state")["accounts"], [])
        self.request("POST", "register", person, 409)
        self.request(
            "POST",
            "register",
            person | {"role": "manager", "email": "other@example.test"},
            403,
        )
        self.assertEqual(
            self.request(
                "POST", "register", person | {"email": "other@example.test"}, 201
            )["user"]["role"],
            "operator",
        )
        self.request("POST", "logout", {})
        self.request("POST", "login", person | {"password": "xxxxxxxx"}, 401)
        self.assertEqual(
            self.request("POST", "login", person)["user"]["role"], "manager"
        )

    def test_logout(self):
        token = self.client.cookie
        self.request("POST", "logout")
        self.client.cookie = token
        self.get("requests", 401)

    def test_initial_state(self):
        state = self.get("state")
        self.assertEqual(len(state["clients"]), 32)
        self.assertEqual(len(state["accounts"]), 30)
        self.assertEqual(len(state["requests"]), 201)
        self.assertEqual(state["report"]["mismatch"], 0)
        self.assertEqual(sum(a["balance"] for a in state["accounts"]), 664000000)
        self.assertEqual(len(self.get("requests?status=pending")["requests"]), 7)

    def test_exact_transfer(self):
        self.demo("manager")
        self.assertEqual(self.pair(), [12500000, 3650000])
        self.decide(201)
        self.assertEqual(self.pair(), [11250000, 4900000])
        r = self.get("requests/201")
        self.assertEqual([e["delta"] for e in r["entries"]], [-1250000, 1250000])
        self.assertEqual(
            [e["actor"] for e in r["history"]], ["Дмитрий Большаков", "Елена Орлова"]
        )
        self.assertEqual(self.get("report")["mismatch"], 0)

    def test_kopecks(self):
        rid = self.add(amount=1)["id"]
        self.demo("manager")
        self.decide(rid)
        self.assertEqual(self.pair(), [12499999, 3650001])

    def test_roles(self):
        self.decide(201, status=403)
        self.demo("manager")
        self.decide(201, "cancel", 403)
        self.add(status=403)
        self.request("POST", "clients", {}, 403)

    def test_reject(self):
        self.demo("manager")
        self.decide(201, "reject", 422)
        r = self.decide(201, "reject", reason="Уточнить данные")
        self.assertEqual(r["status"], "rejected")
        self.assertEqual(self.pair(), [12500000, 3650000])
        self.assertEqual(self.get("requests/201")["entries"], [])

    def test_cancel(self):
        r = self.add()
        self.decide(r["id"], "cancel")
        self.demo("manager")
        self.decide(r["id"], status=409)
        self.assertEqual(self.pair(), [12500000, 3650000])

    def test_double_click(self):
        a = self.add()
        self.assertEqual(self.add(status=200)["id"], a["id"])
        self.add(amount=1, status=409)

    def test_open_and_close(self):
        r = self.add("open")
        self.demo("manager")
        a = self.decide(r["id"])["account_id"]
        self.assertEqual(self.get(f"accounts/{a}")["balance"], 0)
        self.demo()
        self.assertEqual(self.add("open", status=200)["account_id"], a)
        c = self.add("close", nonce="close-001", account_id=a)
        self.demo("manager")
        self.decide(c["id"])
        self.assertEqual(self.get(f"accounts/{a}")["status"], "closed")
        self.demo()
        self.add("deposit", account_id=a, nonce="refill-01", status=409)

    def test_nonzero_close(self):
        self.add("close", status=409)

    def test_amount_validation(self):
        for amount in (None, 0, 1.1, True, -1, "200", 1000000000000):
            self.add(amount=amount, status=422)
        self.add("block", amount=1, status=422)
        self.add(amount=12500001, status=409)
        self.add("deposit", amount=999999999999, status=409)

    def test_target(self):
        self.add(target_id=1, status=422)
        self.add(target_id=True, status=422)
        self.add(target_id=800, status=404)
        self.add(target_id=29, status=409)
        self.add(client_id=2, status=422)

    def test_block_recipient(self):
        b = self.add("block", account_id=2)
        self.demo("manager")
        self.decide(b["id"])
        self.decide(201, status=409)
        self.assertEqual(self.pair(), [12500000, 3650000])
        self.demo()
        u = self.add("unblock", account_id=2, nonce="test-unlock")
        self.demo("manager")
        self.decide(u["id"])
        self.decide(201)
        self.assertEqual(self.pair(), [11250000, 4900000])

    def test_revalidate_funds(self):
        cash = self.add("withdraw", amount=12000000)
        self.demo("manager")
        self.decide(cash["id"])
        self.decide(201, status=409)
        self.assertEqual(self.get("requests/201")["status"], "pending")
        self.assertEqual(self.pair(), [500000, 3650000])

    def test_rollback_second_entry(self):
        # Искусственный сбой после списания. Откат должен отменить оба изменения.
        with database.transaction(self.path, write=True) as db:
            db.execute("""CREATE TRIGGER stop_second BEFORE INSERT ON entries
                WHEN NEW.account_id=2 BEGIN SELECT RAISE(ABORT,'forced'); END""")
        self.demo("manager")
        with patch("bank.server.traceback.print_exc") as log:
            self.decide(201, status=500)
            log.assert_called_once()
        self.assertEqual(self.pair(), [12500000, 3650000])
        self.assertEqual(self.get("requests/201")["entries"], [])
        self.assertEqual(self.get("requests/201")["status"], "pending")

    def test_parallel_decisions(self):
        self.demo("manager")
        barrier = threading.Barrier(2)

        def approve(_):
            client = Client(self.server.server_port)
            client.cookie = self.client.cookie
            barrier.wait(timeout=5)
            return client.call(
                "POST", "/api/requests/201/decision", {"action": "approve"}
            )[0]

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(approve, range(2))), [200, 409])
        self.assertEqual(self.pair(), [11250000, 4900000])
        self.assertEqual(len(self.get("requests/201")["entries"]), 2)

    def test_new_client(self):
        data = {"name": "Петров Олег", "phone": "+7 000 099-23-45"}
        created = self.request("POST", "clients", data, 201)
        self.request("POST", "clients", data | {"phone": "80000992345"}, 409)
        path = "clients/" + str(created["id"])
        self.assertEqual(
            self.request("PATCH", path, {"revision": 1, "name": "Петров Павел"})[
                "revision"
            ],
            2,
        )
        self.request("PATCH", path, {"revision": 1, "name": "Петров Артём"}, 409)
        self.request("POST", "clients", data | {"phone": "000"}, 422)
        self.request("POST", "clients", data | {"name": "- -"}, 422)

    def test_report(self):
        before = self.get("report")
        self.assertEqual(len(before["days"]), 7)
        self.assertEqual(len(self.get("report?days=30")["days"]), 30)
        self.get("report?days=6", 422)
        self.demo("manager")
        self.decide(201)
        self.assertEqual(
            self.get("report")["totals"]["transfer"],
            before["totals"]["transfer"] + 1250000,
        )
        self.assertEqual(
            self.get("report")["totals"]["withdraw"], before["totals"]["withdraw"]
        )

    def test_csv(self):
        self.add(note="=1+1")
        raw = self.get("requests.csv?kind=transfer&status=pending")
        data = list(csv.reader(raw.decode("utf-8-sig").splitlines(), delimiter=";"))
        self.assertEqual(len(data), 3)
        self.assertEqual(data[1][-2], "'=1+1")
        self.assertEqual(data[1][6], "12500,50")
        self.assertIn("Итого", self.get("report.csv").decode("utf-8-sig"))
        self.assertIn(
            "125000,00", self.get("entries.csv?account_id=1").decode("utf-8-sig")
        )

    def test_bad_input(self):
        self.request("POST", "requests", b"{", 400)
        self.request("POST", "requests", [], 400)
        self.request("POST", "requests", b"0" * 66000, 413)
        self.request("POST", "requests", {}, 415, {"Content-Type": "text/plain"})
        self.request(
            "GET", "state", status=403, headers={"Origin": "https://example.org"}
        )
        self.get("entries?account_id=oops", 422)
        self.get("requests?status=missing", 422)

    def test_backup(self):
        dest = self.path.with_name("copy.sqlite3")
        backup(self.path, dest)
        self.assertRaises(FileExistsError, backup, self.path, dest)
        with database.transaction(dest) as db:
            self.assertEqual(
                db.execute("SELECT count(*) FROM sessions").fetchone()[0], 0
            )
            self.assertEqual(
                db.execute("SELECT count(*) FROM clients").fetchone()[0], 32
            )
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_reopen(self):
        self.demo("manager")
        self.decide(201)
        database.initialize(self.path)
        self.assertEqual(self.pair(), [11250000, 4900000])
        self.assertEqual(len(self.get("requests")["requests"]), 201)
