import base64
import csv
import json
import secrets
from time import time
from urllib.parse import urlencode

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import io
import os
import re
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from html import escape
from pathlib import Path
from unittest.mock import patch

from starlette.testclient import TestClient

from service import AMVERA_HOST, AMVERA_ORIGIN, MSK, SHORT_DOMAIN, add_click, app, configuration, database, initialize, prune, save_link, stored_destination


class ServiceTest(unittest.TestCase):
    def setUp(self):
        private_dir = self.enterContext(tempfile.TemporaryDirectory())
        token = "local-test-token-for-automated-tests"
        self.telegram = Ed25519PrivateKey.generate()
        self.worker = Ed25519PrivateKey.generate()
        self.enterContext(patch("service.TELEGRAM_KEY", self.telegram.public_key().public_bytes_raw()))
        self.enterContext(patch.dict(os.environ, {
            "AELSHORT_CREW_BOT_ID": "818181",
            "AELSHORT_CREW_PUBLIC_KEY": base64.urlsafe_b64encode(self.worker.public_key().public_bytes_raw()).decode().rstrip("="),
            "AELSHORT_DATABASE": str(Path(private_dir) / "links.sqlite3"),
            "AELSHORT_ADMIN_TOKEN": token,
            "AELSHORT_ORIGIN": SHORT_DOMAIN,
            "AELSHORT_SQLITE_JOURNAL_MODE": "WAL",
        }))
        self.client = self.enterContext(TestClient(app, base_url=SHORT_DOMAIN, follow_redirects=False))
        self.auth = ("team", token)
        admin = self.client.get("/admin/", auth=self.auth)
        self.assertEqual(admin.status_code, 200)
        self.csrf = re.search(r'name="csrf" value="([a-f0-9]{64})"', admin.text)[1]
        self.agent = {"User-Agent": "Mozilla/5.0 (Android) Chrome/141 Safari/537.36"}

        self.owner = self.anonymous()
        self.assertEqual(self.nominate(101, True).status_code, 200)
        self.assertEqual(self.login(self.owner, 101).status_code, 303)

    def anonymous(self):
        client = TestClient(app, base_url=SHORT_DOMAIN, follow_redirects=False)
        self.addCleanup(client.close)
        return client

    def nominate(self, uid, owner=False, stamp=None, signer=None):
        body = json.dumps(dict(id=uid, owner=owner, name="<Имя>", ts=stamp or int(time()), nonce=secrets.token_hex())).encode()
        return self.client.post("/analytics/crew", content=body, headers={"Content-Type": "application/json",
                                "X-Crew-Sig": (signer or self.worker).sign(body).hex()})

    def proof(self, uid, stamp=None, bot="818181"):
        data = {"auth_date": str(stamp or int(time())), "query_id": secrets.token_hex(), "user": json.dumps({"id":uid})}
        signed = bot + ":WebAppData\n" + "\n".join(f"{k}={data[k]}" for k in sorted(data))
        signature = base64.urlsafe_b64encode(self.telegram.sign(signed.encode())).decode().rstrip("=")
        return urlencode(dict(data, signature=signature, hash="ignored"))

    def login(self, client, uid, raw=None, origin=SHORT_DOMAIN):
        return client.post("/analytics/session", data={"data": raw or self.proof(uid)}, headers={"Origin": origin})

    def decision(self, action, scope="", export=False):
        panel = self.owner.get("/analytics/access")
        self.assertEqual(panel.status_code, 200)
        self.assertIn("&lt;Имя&gt;", panel.text)
        fields = dict(re.findall(r'name="(csrf|revision|uid)" value="([^"]+)"', panel.text))
        return dict(fields, action=action, scope=scope, export=str(int(export)))

    def decide(self, fields, client=None, origin=SHORT_DOMAIN):
        return (client or self.owner).post("/analytics/action", data=fields, headers={"Origin": origin})

    def test_stats_reject_unsigned_outdated_or_replayed_credentials(self):
        for path in ("/analytics/", "/check/unknown/stats", "/admin/clicks.csv"):
            self.assertEqual(self.client.get(path, auth=self.auth).status_code, 401)
            self.assertEqual(self.client.head(path).status_code, 401)
        self.assertEqual(self.client.get("/analytics/access").status_code, 403)
        self.assertEqual(self.nominate(202, True, signer=self.telegram).status_code, 403)
        self.assertEqual(self.nominate(202, True).status_code, 409)
        self.assertEqual(self.nominate(202, stamp=int(time())-200).status_code, 403)
        raw = self.proof(101)
        self.assertEqual(self.login(self.client, 101, raw, "https://example.test").status_code, 403)
        for proof in (raw+"&user=101", raw.replace("101", "102"), self.proof(101, bot="818182"),
                      self.proof(101, stamp=int(time())-200), self.proof(101, stamp=int(time())+120),
                      self.proof(202), "id=101&owner=true"):
            self.assertEqual(self.login(self.client, 101, proof).status_code, 403)
        result = self.login(self.client, 101, raw)
        self.assertEqual(result.status_code, 303)
        for flag in ("Secure", "HttpOnly", "SameSite=lax", "Max-Age=14400"):
            self.assertIn(flag, result.headers["set-cookie"])
        self.assertEqual(self.login(self.anonymous(), 101, raw+"&hash=2").status_code, 403)
        self.assertEqual(self.login(self.anonymous(), 101, raw).status_code, 403)
        with patch.dict(app.state.config, {"crew_key": ""}):
            self.assertEqual(self.owner.get("/analytics/").status_code, 401)
            self.assertEqual(self.nominate(101, True).status_code, 403)
        with database(app.state.config) as conn:
            conn.execute("UPDATE analytics_sessions SET expires=0")
        self.assertEqual(self.client.get("/analytics/").status_code, 401)

    def test_viewer_scope_export_and_revocation(self):
        for code, campaign in [("show-a", "Зал_1"), ("show-b", "Зал-1")]:
            self.create(code, campaign=campaign)
            self.client.get("/"+code, headers=self.agent)
        with database(app.state.config) as conn:
            conn.execute("UPDATE links SET short_code='aliasb',active=0 WHERE code='show-b'")
        admin = self.client.get("/admin/", auth=self.auth)
        for tag in ("clicks.csv", "/stats?", 'class="numeric"', "Переходы за"):
            self.assertNotIn(tag, admin.text)
        self.assertNotIn("/stats", self.client.get("/check/aliasb").text)
        self.assertEqual(self.client.get("/check/aliasb/stats").status_code, 401)
        self.assertEqual(self.owner.get("/check/aliasb/stats").status_code, 200)
        self.assertTrue(self.nominate(202).json()["notify"])
        self.assertFalse(self.nominate(202).json()["notify"])
        staff = self.anonymous()
        self.assertEqual(self.login(staff, 202).status_code, 403)
        allow = self.decision("allow", "one:Зал_1")
        self.assertEqual(self.decide(allow, origin="https://example.test").status_code, 403)
        self.assertEqual(self.decide(dict(allow, csrf="wrong")).status_code, 403)
        self.assertEqual(self.decide(dict(allow, scope="")).status_code, 400)
        self.assertEqual(self.decide(allow).status_code, 303)
        self.assertEqual(self.decide(allow).status_code, 409)
        self.assertEqual(self.login(staff, 202).status_code, 303)
        self.assertTrue(self.nominate(202).json()["active"])
        self.assertEqual(staff.get("/analytics/access").status_code, 403)
        self.assertEqual(staff.get("/admin/").status_code, 303)
        self.assertEqual(staff.get("/admin/clicks.csv?export=1").status_code, 403)
        report = staff.get("/analytics/?campaign=all&owner=1").text
        self.assertIn("show-a", report)
        self.assertNotIn("aliasb", report)
        self.assertNotIn("Зал-1", report)
        self.assertNotIn("Скачать CSV", report)
        self.assertEqual(staff.get("/check/show-b/stats").status_code, 404)
        self.assertEqual(staff.get("/check/aliasb/stats").status_code, 404)
        self.assertEqual(staff.get("/check/show-a/stats").status_code, 200)
        export = self.decision("allow", "one:Зал_1", True)
        staff_csrf = re.search(r'name="csrf" value="([^"]+)"', report)[1]
        self.assertEqual(self.decide(dict(export, csrf=staff_csrf), staff).status_code, 403)
        self.assertEqual(self.decide(export).status_code, 303)
        csvdata = staff.get("/admin/clicks.csv?campaign=all").text
        self.assertIn("show-a", csvdata)
        self.assertNotIn("aliasb", csvdata)
        self.assertEqual(self.decide(self.decision("allow", "all")).status_code, 303)
        self.assertEqual(staff.get("/check/aliasb/stats").status_code, 200)
        self.assertEqual(staff.get("/admin/clicks.csv").status_code, 403)
        self.assertEqual(self.decide(self.decision("remove")).status_code, 303)
        self.assertEqual(staff.get("/analytics/").status_code, 401)
        self.assertEqual(staff.get("/check/show-a/stats").status_code, 401)
        self.assertEqual(self.login(staff, 202).status_code, 403)
        self.nominate(202)
        self.assertEqual(self.decide(self.decision("remove")).status_code, 303)
        self.assertEqual(self.login(staff, 202).status_code, 403)
        self.nominate(202)
        self.decide(self.decision("allow", "all"))
        self.assertEqual(staff.get("/analytics/").status_code, 401)
        self.assertEqual(self.login(staff, 202).status_code, 303)
        current = staff.get("/analytics/").text
        csrf = re.search(r'name="csrf" value="([^"]+)"', current)[1]
        self.assertEqual(self.decide({"action":"logout","csrf":csrf}, staff).status_code, 303)
        self.assertEqual(staff.get("/analytics/").status_code, 401)

    def create(self, code="od-tg", **fields):
        options = {
            "code": code, "destination": "https://aelita-production.ru/razgovor-o-kino-oderzhimost/?utm_source=telegram",
            "campaign": "Одержимость", "channel": "telegram", "placement": "Анонс в Telegram",
            "csrf": self.csrf,
        }
        options.update(fields)
        return self.client.post("/admin/links", auth=self.auth, data=options, headers={"Origin": SHORT_DOMAIN})

    def test_utm_generator_and_qr_are_available_without_signin(self):
        self.assertIn('href="/utm/"', self.client.get("/").text)
        self.assertEqual(self.client.get("/utm").headers["location"], "/utm/")
        self.assertEqual(self.create("utm").status_code, 400)
        form = self.client.get("/utm/")
        self.assertEqual(form.status_code, 200)
        self.assertEqual(form.headers["referrer-policy"], "same-origin")
        self.assertIn('id="utm_source"', form.text)
        self.assertIn('id="utm_term"', form.text)
        self.assertIn('id="with-utm"', self.client.get("/admin/", auth=self.auth).text)
        destination = ("https://aelita-production.ru/tickets-buy/?performance=oderzhimost-2026-12-20"
                       "&attendance=online&utm_source=telegram&utm_medium=social&utm_campaign=kino")
        posted = self.client.post("/api/shorten", data={"link": destination}, headers={"Origin": SHORT_DOMAIN})
        page_url = posted.headers["location"]
        short_code = re.fullmatch(r"/check/([a-z0-9]{6})\?shortened=1", page_url)[1]
        card = self.client.get(page_url)
        self.assertIn(f'data-url="{SHORT_DOMAIN}/{short_code}"', card.text)
        self.assertIn('id="qr-download"', card.text)
        self.assertEqual(self.client.get("/"+short_code).headers["location"], destination)

    def test_preexisting_utm_code_still_resolves(self):
        with database(app.state.config) as conn:
            conn.execute("""INSERT INTO links(code,destination,campaign,channel,placement,created_at)
                            VALUES ('utm','https://example.org/old','Кино','print','Афиша','2026-09-10')""")
        self.assertEqual(self.client.get("/utm", headers=self.agent).headers["location"], "https://example.org/old")
        self.assertEqual(self.client.get("/utm/").status_code, 200)
        self.assertIn('<strong class="numeric">1</strong>', self.owner.get("/check/utm/stats").text)

    def test_filtering_matches_csv_and_survives_status_changes(self):
        self.create("tg-1", campaign="Зал_1")
        self.create("tg-2", campaign="Зал-1")
        self.create("vk-1", campaign="Зал_1", channel="vk")
        for code in ("tg-1", "tg-2", "vk-1"):
            self.client.get("/"+code, headers=self.agent)
        query = {"q":"зАЛ_1", "channel":"telegram", "state":"1", "days":"7"}
        def filtered(path):
            return self.owner.get("/admin/"+path, params=query) if path else self.client.get("/admin/", auth=self.auth, params=query)
        page = filtered("").text
        self.assertIn('href="/check/tg-1"', page)
        self.assertNotIn('href="/check/tg-2"', page)
        self.assertNotIn('href="/check/vk-1"', page)
        report = filtered("clicks.csv").content.decode("utf-8-sig")
        self.assertEqual(len(report.splitlines()), 2)
        self.assertIn("/tg-1;", report)
        paused = self.client.post("/admin/links/tg-1/state", auth=self.auth, params=query,
                                  headers={"Origin": SHORT_DOMAIN}, data={"active":"0", "csrf":self.csrf})
        self.assertIn("days=7", paused.headers["location"])
        self.assertIn("channel=telegram", paused.headers["location"])
        self.assertIn("По этим условиям ссылок нет.", filtered("").text)
        self.assertEqual(len(filtered("clicks.csv").content.decode("utf-8-sig").splitlines()), 1)
        query.update(state="0", q="https://aelprod.ru/tg-1")
        self.assertIn("/tg-1;", filtered("clicks.csv").content.decode("utf-8-sig"))

    def test_check_pasted_verification_url_does_not_count_a_visit(self):
        self.create("tg-1")
        for address in ("http://aelprod.ru/tg-1", "https://aelprod.ru/check/tg-1/stats?days=7",
                        "https://aelprod.ru/check?link=tg-1", "https://aelprod.ru/check?link=aelprod.ru%2Ftg-1"):
            self.assertEqual(self.client.get("/check", params={"link":address}, headers=self.agent).status_code, 200)
        self.assertIn('<strong class="numeric">0</strong>', self.owner.get("/check/tg-1/stats").text)

    def test_encoded_destination_must_fit_on_read(self):
        query = "&".join(key + "=" + "я"*110 for key in ["utm_source", "utm_medium", "utm_campaign"])
        self.assertEqual(self.create("long", destination="https://aelita-production.ru/?"+query).status_code, 400)
        self.assertEqual(self.client.get("/long").status_code, 404)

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
        paused = self.client.get("/check/od-tg")
        self.assertEqual(paused.status_code, 410)
        self.assertNotIn("Открыть напрямую", paused.text)
        self.assertNotIn("razgovor-o-kino-oderzhimost", paused.text)
        report = self.owner.get("/admin/clicks.csv?days=7")
        rows = list(csv.DictReader(io.StringIO(report.content.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual(len(rows), 2)
        self.assertEqual({row["Канал"]: row["Переходы"] for row in rows},
                         {"Telegram": "1", "Афиша / печатный QR": "1"})

    def test_redirect_headers_are_sent_before_click_is_recorded(self):
        self.assertEqual(self.create().status_code, 303)
        events = []

        async def observed_app(scope, receive, send):
            async def observe_send(message):
                await send(message)
                if message["type"] == "http.response.start":
                    events.append(message["status"])

            await app(scope, receive, observe_send)

        client = TestClient(observed_app, base_url=SHORT_DOMAIN, follow_redirects=False)
        self.addCleanup(client.close)
        with patch("service.add_click", side_effect=lambda config, code: events.append(code)):
            self.assertEqual(client.get("/od-tg", headers=self.agent).status_code, 302)
        self.assertEqual(events, [302, "od-tg"])

    def test_amvera_keeps_links_and_clicks_when_switching_journal_mode(self):
        self.assertEqual(self.create().status_code, 303)
        self.assertEqual(self.client.get("/od-tg", headers=self.agent).status_code, 302)
        with patch.dict(os.environ, {"AELSHORT_SQLITE_JOURNAL_MODE": "DELETE"}):
            config = configuration()

        initialize(config)
        with database(config) as conn:
            self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0], "delete")
            self.assertEqual(conn.execute("SELECT code FROM links").fetchone()[0], "od-tg")
            self.assertEqual(conn.execute("SELECT total FROM daily_clicks").fetchone()[0], 1)

    def test_access_and_destination_rules(self):
        legacy_entry = self.client.get("/admin/")
        self.assertEqual(legacy_entry.status_code, 303)
        self.assertEqual(legacy_entry.headers["location"], "/admin/login")
        login = self.client.get("/admin/login")
        self.assertEqual(login.status_code, 200)
        self.assertIn('href="/#link"', login.text)
        self.assertEqual(self.client.get("/admin/clicks.csv").status_code, 401)
        denied = self.client.post("/admin/links", auth=self.auth, data={"csrf": self.csrf},
                                  headers={"Origin": "https://example.test"})
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(self.create(csrf="invalid").status_code, 403)
        invalid_destinations = (
            "http://aelita-production.ru/", "https://aelita-production.ru/account/reset",
            "https://aelita-production.ru./?next=/events", "https://user:secret@example.org/",
            "https://127.0.0.1/", "http://[::1]/", "http://127.1/", "http://2130706433/",
            "http://0x7f.0.0.1/", "http://router.local/", "https://aelprod.ru/od-tg",
            "https://example.org:0/", "https://example.org:65536/", "https://example.org\\@test.org/",
            "https://exa+mple.org/", "https://[v1.example.org]/", "javascript:alert(1)",
        )
        for invalid in invalid_destinations:
            with self.subTest(destination=invalid):
                self.assertEqual(self.create(destination=invalid).status_code, 400)
        self.assertEqual(self.create("privacy").status_code, 400)
        self.assertEqual(self.create().status_code, 303)
        self.assertEqual(self.create().status_code, 303)
        self.assertEqual(self.create(campaign="Другое размещение").status_code, 400)
        self.assertEqual(self.client.get("/check", params={"link": "https://example.test/od-tg"}).status_code, 404)

    def test_link_stats_are_private_for_aelita_and_external_links(self):
        destination = "https://vk.com/video-1_2"
        self.assertEqual(self.create("team-vk", destination=destination).status_code, 303)
        external = self.create("", destination=destination, kind="external")
        self.assertEqual(external.status_code, 303)
        external_code = re.search(r"issued=([^&]+)", external.headers["location"])[1]
        self.assertNotEqual(external_code, "team-vk")
        repeated = self.create("", destination=destination, kind="external")
        self.assertEqual(repeated.headers["location"], f"/admin/?issued={external_code}&reused=1")
        for code in (external_code, "team-vk"):
            self.assertEqual(self.client.get(f"/{code}", headers=self.agent).status_code, 302)

        past = (datetime.now(MSK).date() - timedelta(days=14)).isoformat()
        with database(app.state.config) as conn:
            conn.execute("INSERT INTO daily_clicks VALUES (?, ?, 4)", (external_code, past))
        public_path = f"/check/{external_code}/stats"
        public = self.owner.get(public_path)
        self.assertEqual(public.status_code, 200)
        self.assertEqual(public.headers["cache-control"], "no-store")
        self.assertIn('<strong class="numeric">5</strong>', public.text)
        self.assertNotIn("Анонс в Telegram", public.text)
        self.assertNotIn("Одержимость", public.text)
        self.assertIn('<strong class="numeric">1</strong>', self.owner.get(f"{public_path}?days=7").text)
        checked = self.client.get(f"/check/{external_code}")
        self.assertIn("Внешняя короткая ссылка", checked.text)
        self.assertNotIn(f'href="{public_path}"', checked.text)
        self.assertEqual(self.client.get(public_path).status_code, 401)

        team = self.owner.get("/check/team-vk/stats")
        self.assertEqual(team.status_code, 200)
        self.assertNotIn("www-authenticate", team.headers)
        self.assertIn('<strong class="numeric">1</strong>', team.text)
        self.assertNotIn("Анонс в Telegram", team.text)
        self.assertNotIn("Одержимость", team.text)
        self.assertEqual(self.owner.get("/check/unknown/stats").status_code, 404)
        self.assertEqual(self.client.get("/admin/clicks.csv").status_code, 401)

    def test_team_changes_link_kind_and_preserves_click_history(self):
        destination = "https://example.org/guest"
        self.assertEqual(self.create("guest", destination=destination).status_code, 303)
        self.assertEqual(self.client.get("/guest", headers=self.agent).status_code, 302)
        path = "/admin/links/guest/kind"
        headers = {"Origin": SHORT_DOMAIN}
        fields = {"kind": "external", "csrf": self.csrf}
        self.assertEqual(self.client.post(path, data=fields, headers=headers).status_code, 401)
        invalid = self.client.post(path, auth=self.auth, data={**fields, "csrf": "invalid"}, headers=headers)
        self.assertEqual(invalid.status_code, 403)
        self.assertEqual(self.client.post(path, auth=self.auth, data=fields, headers=headers).status_code, 303)
        stats_path = "/check/guest/stats"
        self.assertIn('<strong class="numeric">1</strong>', self.owner.get(stats_path).text)
        restored = self.client.post(path, auth=self.auth, data={**fields, "kind": "aelita"}, headers=headers)
        self.assertEqual(restored.status_code, 303)
        self.assertIn("Выпущена Аэлитой", self.client.get("/check/guest").text)
        self.assertIn('<strong class="numeric">1</strong>', self.owner.get(stats_path).text)

        for domain, code in (("aelita-production.ru", "brand"), ("tickets.aelita-production.ru", "brand-tickets")):
            with self.subTest(domain=domain):
                site = f"https://{domain}/"
                self.assertEqual(self.create(code, destination=site, kind="external").status_code, 400)
                self.assertEqual(self.create(code, destination=site).status_code, 303)
                block = self.client.post(f"/admin/links/{code}/kind", auth=self.auth, data=fields, headers=headers)
                self.assertEqual(block.status_code, 400)
                self.assertEqual(self.owner.get(f"/check/{code}/stats").status_code, 200)

    def test_public_links_work_before_admin_is_configured(self):
        self.assertEqual(self.create().status_code, 303)
        with patch.dict(os.environ):
            os.environ.pop("AELSHORT_ADMIN_TOKEN")
            with TestClient(app, base_url=SHORT_DOMAIN, follow_redirects=False) as public:
                self.assertEqual(public.get("/healthz").status_code, 200)
                self.assertEqual(public.get("/od-tg", headers=self.agent).status_code, 302)
                self.assertEqual(public.get("/check/od-tg").status_code, 200)
                report = public.get("/check/od-tg/stats")
                self.assertEqual(report.status_code, 401)
                self.assertNotIn('class="numeric"', report.text)
                anonymous = public.post("/api/shorten", data={"link": "example.org/no-account"},
                                        headers={"Origin": SHORT_DOMAIN})
                self.assertEqual(anonymous.status_code, 303)
                self.assertIn("Короткая ссылка готова", public.get(anonymous.headers["location"]).text)
                self.assertEqual(public.get("/admin/").headers["location"], "/#link")
                self.assertEqual(public.get("/admin/clicks.csv").status_code, 401)
                for path in ("/admin/login",):
                    self.assertEqual(public.get(path, auth=self.auth).status_code, 503)
                for path in ("/admin/links", "/admin/links/od-tg/state", "/admin/links/od-tg/kind",
                             "/admin/matches"):
                    response = public.post(path, auth=self.auth, data={"csrf": self.csrf},
                                           headers={"Origin": SHORT_DOMAIN})
                    self.assertEqual(response.status_code, 503)

    def test_shortening_on_main_page_reuses_a_public_code_and_keeps_team_statistics_separate(self):
        target = "https://aelita-production.ru/?utm_source=public"
        self.assertEqual(self.create("team-original", destination=target).status_code, 303)
        home = self.client.get("/")
        self.assertIn('method="post" action="/api/shorten"', home.text)
        self.assertEqual(home.headers["referrer-policy"], "same-origin")
        data = {"link": target, "kind": "aelita", "code": "client-chosen"}
        headers = {"Origin": SHORT_DOMAIN}
        first = self.client.post("/api/shorten", data=data, headers=headers)
        self.assertEqual(first.status_code, 303)
        result = first.headers["location"]
        code = re.fullmatch(r"/check/([a-z0-9]{6})\?shortened=1", result)[1]
        self.assertEqual(self.client.post("/api/shorten", data=data, headers=headers).headers["location"], result)
        page = self.client.get(result)
        self.assertIn("Короткая ссылка готова", page.text)
        self.assertIn(f'value="{SHORT_DOMAIN}/{code}"', page.text)
        self.assertNotIn("Выпущена Аэлитой", page.text)
        self.assertIn('<details class="destination">', page.text)
        for pasted in (f"{SHORT_DOMAIN}{result}", f"{AMVERA_ORIGIN}/check/{code}/stats"):
            verified = self.client.get("/check", params={"link": pasted})
            self.assertEqual(verified.status_code, 200)
            self.assertIn(f'value="{SHORT_DOMAIN}/{code}"', verified.text)
            self.assertIn('<details class="destination" open>', verified.text)
        self.assertEqual(self.client.get(f"/{code}", headers=self.agent).headers["location"], target)
        stats = self.owner.get(f"/check/{code}/stats")
        self.assertIn('<strong class="numeric">1</strong>', stats.text)
        self.assertIn('<strong class="numeric">0</strong>', self.owner.get("/check/team-original/stats").text)
        self.assertEqual(self.client.get("/client-chosen").status_code, 404)
        self.assertNotIn(target.encode(), app.state.config["db"].read_bytes())

    def test_public_shortening_checks_origin_and_rejects_inactive_and_invalid_destinations(self):
        data = {"link": "https://example.org/public?x=3#entry"}
        headers = {"Origin": SHORT_DOMAIN}
        self.assertEqual(self.client.post("/api/shorten", data=data, headers={"Origin": "https://example.net"}).status_code, 403)
        denied = self.client.post("/api/shorten", data={"link": "https://127.0.0.1/"}, headers=headers)
        self.assertEqual(denied.status_code, 400)
        self.assertIn('role="alert"', denied.text)
        result = self.client.post("/api/shorten", data=data, headers=headers).headers["location"]
        code = re.fullmatch(r"/check/([a-z0-9]{6})\?shortened=1", result)[1]
        pause = self.client.post(f"/admin/links/{code}/state", auth=self.auth,
                                 data={"active": "0", "csrf": self.csrf}, headers=headers)
        self.assertEqual(pause.status_code, 303)
        self.assertEqual(self.client.post("/api/shorten", data=data, headers=headers).status_code, 400)
        self.assertEqual(self.client.get(f"/{code}").status_code, 410)

    def test_a_shorter_variant_of_a_legacy_public_code_keeps_one_counter(self):
        headers = {"Origin": SHORT_DOMAIN}
        destination = "https://example.org/legacy?source=fixture"
        form = {"link": destination}
        with patch("service.SHORT_CODE_LENGTH", 12), patch("service.SHORT_CODE_ALPHABET", "0123456789abcdef"):
            original = self.client.post("/api/shorten", data=form, headers=headers).headers["location"]
        old = re.fullmatch(r"/check/([a-f0-9]{12})\?shortened=1", original)[1]
        self.assertEqual(self.client.get(f"/{old}", headers=self.agent).headers["location"], destination)
        original_page = self.client.get(original)
        self.assertIn("Сделать короче", original_page.text)
        self.assertEqual(original_page.headers["referrer-policy"], "same-origin")
        compact = self.client.post("/api/shorten", data={"link": old}, headers=headers).headers["location"]
        alias = re.fullmatch(r"/check/([a-z0-9]{6})\?shortened=1", compact)[1]
        self.assertEqual(self.client.post("/api/shorten", data=form, headers=headers).headers["location"], compact)
        self.assertEqual(self.client.post("/api/shorten", data={"link": old}, headers=headers).headers["location"], compact)
        self.assertIn(f'value="{SHORT_DOMAIN}/{alias}"', self.client.get(original).text)
        self.assertIn(f'value="{SHORT_DOMAIN}/{alias}"', self.client.get(f"/check/{old}").text)
        self.assertEqual(self.client.get(f"/{alias}", headers=self.agent).headers["location"], destination)
        for code in (old, alias):
            self.assertIn('<strong class="numeric">2</strong>', self.owner.get(f"/check/{code}/stats").text)
        self.assertEqual(self.create(alias).status_code, 400)
        self.assertEqual(self.client.post(f"/admin/links/{old}/state", auth=self.auth,
                                          data={"active": "0", "csrf": self.csrf}, headers=headers).status_code, 303)
        self.assertEqual(self.client.get(f"/{old}").status_code, 410)
        self.assertEqual(self.client.get(f"/{alias}").status_code, 410)

    def test_smart_creation_reuses_only_the_same_placement_and_encrypts_the_url(self):
        destination = "https://t.me/some_channel?utm_source=story#details"
        first = self.create("", destination=destination)
        second = self.create("", destination=destination)
        other = self.create("", destination=destination, placement="Партнёрская рассылка")
        self.assertEqual((first.status_code, second.status_code, other.status_code), (303, 303, 303))
        code = re.search(r"issued=([^&]+)", first.headers["location"])[1]
        self.assertEqual(second.headers["location"], f"/admin/?issued={code}&reused=1")
        self.assertNotEqual(other.headers["location"], first.headers["location"])
        config = app.state.config
        with database(config) as conn:
            records = conn.execute("SELECT code, destination, destination_tag FROM links").fetchall()
        self.assertEqual(len(records), 2)
        self.assertEqual({row["destination_tag"] for row in records}, {records[0]["destination_tag"]})
        self.assertNotEqual(records[0]["destination"], records[1]["destination"])
        self.assertNotIn(destination.encode(), config["db"].read_bytes())
        key_path = config["db"].with_name(config["db"].name + ".key")
        self.assertEqual(key_path.stat().st_mode & 0o777, 0o600)
        restarted = configuration()
        initialize(restarted)
        self.assertEqual(stored_destination(restarted, records[0]), destination)
        hit = self.client.get(f"/{code}", headers=self.agent)
        self.assertEqual(hit.headers["location"], destination)

        form = {"destination": destination, "csrf": self.csrf}
        path = "/admin/matches"
        self.assertEqual(self.client.post(path, data=form, headers={"Origin": SHORT_DOMAIN}).status_code, 401)
        denied = self.client.post(path, auth=self.auth, data=form, headers={"Origin": "https://example.org"})
        self.assertEqual(denied.status_code, 403)
        matches = self.client.post(path, auth=self.auth, data=form, headers={"Origin": SHORT_DOMAIN})
        self.assertEqual(matches.status_code, 200)
        self.assertEqual({row["placement"] for row in matches.json()["matches"]}, {"Анонс в Telegram", "Партнёрская рассылка"})

    def test_old_record_remains_readable_and_is_reused_after_schema_update(self):
        db = app.state.config["db"].with_name("old.sqlite3")
        destination = "https://example.org/old?ref=legacy"
        with sqlite3.connect(db) as conn:
            conn.execute("""
                CREATE TABLE links (
                    code TEXT PRIMARY KEY, destination TEXT NOT NULL, campaign TEXT NOT NULL,
                    channel TEXT NOT NULL, placement TEXT NOT NULL, created_at TEXT NOT NULL,
                    active INTEGER NOT NULL
                )
            """)
            conn.execute("INSERT INTO links VALUES (?, ?, 'Тест', 'site', 'Анонс', '2026-12-08', 1)", ("old", destination))
        config = {**configuration(), "db": db}
        initialize(config)
        with database(config) as conn:
            row = conn.execute("SELECT * FROM links WHERE code = 'old'").fetchone()
        self.assertIsNone(row["destination_tag"])
        self.assertEqual(row["kind"], "aelita")
        self.assertEqual(stored_destination(config, row), destination)
        fields = {"destination": destination, "campaign": "Тест", "channel": "site", "placement": "Анонс"}
        self.assertEqual(save_link(config, fields), ("old", True))

    def test_parallel_issuance_reuses_one_code_and_missing_key_is_reported(self):
        config = app.state.config
        fields = {"destination": "https://vk.com/club1", "campaign": "Повтор", "channel": "vk", "placement": "Пост"}
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(lambda _: save_link(config, fields), range(18)))
        self.assertEqual(len({code for code, _ in results}), 1)
        self.assertEqual(sum(not reused for _, reused in results), 1)
        key_path = config["db"].with_name(config["db"].name + ".key")
        key_path.unlink()
        with self.assertRaisesRegex(RuntimeError, "Отсутствует ключ"):
            initialize(configuration())
        self.assertFalse(key_path.exists())

    def test_public_external_destinations_keep_query_and_fragment(self):
        urls = {
            "external-tg": ("https://t.me/some_channel?start=abc%2B123&ref=x&ref=y#view", None),
            "external-vk": ("https://vk.com/video-1_2?list=a%26b&autoplay=1", None),
            "external-http": ("http://example.org:8080/news?id=42#details", None),
            "external-idn": ("https://пример.рф/path", "https://xn--e1afmkfd.xn--p1ai/path"),
            "external-ip": ("https://[2606:4700:4700::1111]/", None),
        }
        for code, (destination, canonical) in urls.items():
            with self.subTest(code=code):
                self.assertEqual(self.create(code, destination=destination).status_code, 303)
                check = self.client.get(f"/check/{code}")
                self.assertEqual(check.status_code, 200)
                self.assertIn("Перейти по ссылке", check.text)
                direct = f'href="{escape(canonical or destination)}" rel="noreferrer">Открыть напрямую</a>'
                self.assertIn(direct, check.text)
                self.assertIn(direct, self.client.get(f"/check/{code}?shortened=1").text)
                hit = self.client.get(f"/{code}", headers=self.agent)
                self.assertEqual(hit.status_code, 302)
                self.assertEqual(hit.headers["location"], canonical or destination)

    def test_live_project_and_checkout_urls_keep_their_destinations(self):
        tags = (
            "utm_source=partner_oderzhimost-2026-12-20&utm_medium=social"
            "&utm_campaign=show_social&clckid=dd7a1480"
        )
        site = "https://aelita-production.ru"
        checkout = "performance=oderzhimost-2026-12-20"
        urls = {
            "ael-test-project": f"{site}/razgovor-o-kino-oderzhimost/?{tags}",
            "ael-test-offline": f"{site}/tickets-buy/?{checkout}&{tags}",
            "ael-test-online": f"{site}/en/tickets-buy/?{checkout}&attendance=online&{tags}",
        }
        for code, destination in urls.items():
            with self.subTest(code=code):
                self.assertEqual(self.create(code, destination=destination).status_code, 303)
                self.assertEqual(self.client.get(f"/check/{code}").status_code, 200)
                hit = self.client.get(f"/{code}", headers=self.agent)
                self.assertEqual(hit.status_code, 302)
                self.assertEqual(hit.headers["location"], destination)
        report = self.owner.get("/admin/clicks.csv")
        rows = list(csv.DictReader(io.StringIO(report.content.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual([row["Переходы"] for row in rows], ["1", "1", "1"])

    def test_technical_host_issues_and_verifies_external_links(self):
        code = "preview-external"
        destination = "https://t.me/some_channel?utm_source=project#info"
        form = {
            "code": code, "destination": destination, "campaign": "Проверка",
            "channel": "telegram", "placement": "Технический адрес", "csrf": self.csrf,
        }
        path = f"{AMVERA_ORIGIN}/admin/links"
        for origin in (SHORT_DOMAIN, "https://another.msk1.amvera.tech"):
            denied = self.client.post(path, auth=self.auth, data=form, headers={"Origin": origin})
            self.assertEqual(denied.status_code, 403)
        created = self.client.post(path, auth=self.auth, data=form, headers={"Origin": AMVERA_ORIGIN})
        self.assertEqual(created.status_code, 303)
        dashboard = self.client.get(f"{AMVERA_ORIGIN}/admin/", auth=self.auth)
        self.assertIn(f'data-url="{AMVERA_ORIGIN}/{code}"', dashboard.text)
        verified = self.client.get(f"{SHORT_DOMAIN}/check", params={"link": f"{AMVERA_HOST}/{code}"})
        self.assertEqual(verified.status_code, 200)
        redirect = self.client.get(f"{AMVERA_ORIGIN}/{code}", headers=self.agent)
        self.assertEqual(redirect.status_code, 302)
        self.assertEqual(redirect.headers["location"], destination)
        report = self.client.get(f"{AMVERA_ORIGIN}/admin/clicks.csv", auth=self.auth)
        self.assertEqual(report.status_code, 401)
        self.assertEqual(self.owner.get(f"{AMVERA_ORIGIN}/admin/clicks.csv").status_code, 401)

    def test_checkout_parameters_are_limited_to_supported_addresses(self):
        site = "https://aelita-production.ru"
        cases = [
            "/razgovor-o-kino-oderzhimost/?performance=oderzhimost-2026-12-20",
            "/tickets-buy/?attendance=online",
            "/tickets-buy/?performance=oderzhimost-2026-12-20&attendance=other",
            "/tickets-buy/?performance=oderzhimost-2026-12-20&performance=another",
            "/tickets-buy/?performance=",
            "/tickets-buy/?performance=oderzhimost-2026-12-20&clckid=invalid",
        ]
        for path in cases:
            with self.subTest(path=path):
                self.assertEqual(self.create(destination=site + path).status_code, 400)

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
        report = self.owner.get("/admin/clicks.csv").content.decode("utf-8-sig")
        self.assertIn("'=Тест", report)


if __name__ == "__main__":
    unittest.main()
