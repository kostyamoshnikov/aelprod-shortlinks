import csv
import io
import os
import re
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from starlette.testclient import TestClient

from service import MSK, SHORT_ALIAS, SHORT_DOMAIN, add_click, app, database, prune


class ServiceTest(unittest.TestCase):
    def setUp(self):
        private_dir = self.enterContext(tempfile.TemporaryDirectory())
        token = "local-test-token-for-automated-tests"
        self.enterContext(patch.dict(os.environ, {
            "AELSHORT_DATABASE": str(Path(private_dir) / "links.sqlite3"),
            "AELSHORT_ADMIN_TOKEN": token,
            "AELSHORT_ORIGIN": SHORT_DOMAIN,
            "AELSHORT_PARTNER_HOSTS": "partner.example",
        }))
        self.client = self.enterContext(TestClient(app, base_url=SHORT_DOMAIN, follow_redirects=False))
        self.auth = ("team", token)
        admin = self.client.get("/admin/", auth=self.auth)
        self.assertEqual(admin.status_code, 200)
        self.csrf = re.search(r'name="csrf" value="([a-f0-9]{64})"', admin.text)[1]
        self.agent = {"User-Agent": "Mozilla/5.0 (Android) Chrome/141 Safari/537.36"}

    def create(self, code="od-tg", **fields):
        options = {
            "code": code, "destination": "https://aelita-production.ru/razgovor-o-kino-oderzhimost/?utm_source=telegram",
            "campaign": "Одержимость", "channel": "telegram", "placement": "Анонс в Telegram",
            "csrf": self.csrf,
        }
        options.update(fields)
        return self.client.post("/admin/links", auth=self.auth, data=options, headers={"Origin": SHORT_DOMAIN})

    def test_from_issuance_to_report_and_pause(self):
        self.assertEqual(self.create().status_code, 303)
        self.assertEqual(self.create("od-afisha", channel="print", placement="Афиша в фойе").status_code, 303)
        checked = self.client.get("/check", params={"link": "aelprod.ru/od-tg"}, headers=self.agent)
        self.assertEqual(checked.status_code, 200)
        self.assertIn("Выпущена Аэлитой", checked.text)
        self.assertNotIn("Анонс в Telegram", checked.text)
        self.assertEqual(self.client.head("/od-tg", headers=self.agent).status_code, 302)
        self.assertEqual(self.client.get("/od-tg", headers={"User-Agent": "TelegramBot"}).status_code, 302)
        self.assertEqual(self.client.get("/od-tg", headers={**self.agent, "Sec-Purpose": "prefetch"}).status_code, 302)
        hit = self.client.get("/od-tg?utm_source=unexpected", headers=self.agent)
        self.assertEqual(hit.status_code, 302)
        self.assertEqual(hit.headers["location"], "https://aelita-production.ru/razgovor-o-kino-oderzhimost/?utm_source=telegram")
        self.assertEqual(hit.headers["cache-control"], "no-store")
        self.assertNotIn("set-cookie", hit.headers)
        self.assertEqual(self.client.get("/od-afisha", headers=self.agent).status_code, 302)
        pause = self.client.post("/admin/links/od-tg/state", auth=self.auth,
                                 data={"active": "0", "csrf": self.csrf}, headers={"Origin": SHORT_DOMAIN})
        self.assertEqual(pause.status_code, 303)
        self.assertEqual(self.client.get("/od-tg", headers=self.agent).status_code, 410)
        self.assertEqual(self.client.get("/check/od-tg").status_code, 410)
        report = self.client.get("/admin/clicks.csv?days=7", auth=self.auth)
        rows = list(csv.DictReader(io.StringIO(report.content.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual(len(rows), 2)
        self.assertEqual({row["Канал"]: row["Переходы"] for row in rows},
                         {"Telegram": "1", "Афиша / печатный QR": "1"})

    def test_access_and_destination_rules(self):
        self.assertEqual(self.client.get("/admin/").status_code, 401)
        self.assertEqual(self.client.get("/admin/clicks.csv").status_code, 401)
        denied = self.client.post("/admin/links", auth=self.auth, data={"csrf": self.csrf},
                                  headers={"Origin": "https://example.test"})
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(self.create(csrf="invalid").status_code, 403)
        for invalid in ("http://aelita-production.ru/", "https://example.test/", "https://aelita-production.ru.evil.test/",
                        "https://aelita-production.ru/account/reset", "https://aelita-production.ru/?next=/events"):
            self.assertEqual(self.create(destination=invalid).status_code, 400)
        self.assertEqual(self.create("privacy").status_code, 400)
        self.assertEqual(self.create().status_code, 303)
        self.assertEqual(self.create().status_code, 400)
        self.assertEqual(self.client.get("/check", params={"link": "https://example.test/od-tg"}).status_code, 404)

    def test_external_destinations_and_shared_alias(self):
        destinations = {
            "event": "https://aelita.timepad.ru/event/12345/",
            "tg-post": "https://t.me/aelita_production/42",
            "vk-post": "https://vk.com/wall-123_45",
            "partner": "https://partner.example/events/demo",
        }
        host = {"Host": "go.aelita-production.ru"}
        for code, destination in destinations.items():
            self.assertEqual(self.create(code, destination=destination).status_code, 303)
            verify = self.client.get("/check", params={"link": f"go.aelita-production.ru/{code}"}, headers=host)
            self.assertEqual(verify.status_code, 200)
            self.assertIn(destination, verify.text)
            redirect = self.client.get(f"/{code}", headers={**self.agent, **host})
            self.assertEqual(redirect.headers["location"], destination)
        for invalid in (
            "https://go.aelita-production.ru/event",
            "https://t.me/share?url=https://example.test/",
            "https://vk.com/away.php",
            "https://aelita.timepad.ru/account/reset",
            "https://partner.example.evil.test/events/demo",
            "https://user@partner.example/events/demo",
        ):
            self.assertEqual(self.create("blocked", destination=invalid).status_code, 400)
        report = self.client.get("/admin/clicks.csv", auth=self.auth, headers=host)
        self.assertIn(f"{SHORT_ALIAS}/tg-post", report.content.decode("utf-8-sig"))
        pause = self.client.post("/admin/links/tg-post/state", auth=self.auth,
                                 data={"active": "0", "csrf": self.csrf},
                                 headers={**host, "Origin": SHORT_ALIAS})
        self.assertEqual(pause.status_code, 303)
        self.assertEqual(self.client.get("/tg-post", headers=host).status_code, 410)
        self.assertEqual(self.client.get("/tg-post").status_code, 410)

    def test_aggregate_retention_and_competing_writes(self):
        self.assertEqual(self.create(campaign="=Тест").status_code, 303)
        config = app.state.config
        with database(config) as conn:
            conn.execute("INSERT INTO daily_clicks VALUES ('od-tg', '2000-01-01', 1)")
        prune(config)
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(lambda _: add_click(config, "od-tg"), range(40)))
        with database(config) as conn:
            count, = conn.execute("SELECT day, total FROM daily_clicks").fetchall()
            self.assertEqual(tuple(count), (datetime.now(MSK).date().isoformat(), 40))
            names = [col["name"] for col in conn.execute("PRAGMA table_info(daily_clicks)")]
            self.assertEqual(names, ["code", "day", "total"])
        report = self.client.get("/admin/clicks.csv", auth=self.auth).content.decode("utf-8-sig")
        self.assertIn("'=Тест", report)


if __name__ == "__main__":
    unittest.main()
