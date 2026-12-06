"""Persistence for the Yandex Cloud Functions deployment."""

import logging
from datetime import datetime, time, timedelta, timezone

import ydb
from ydb.iam import MetadataUrlCredentials


class YdbStore:
    def __init__(self, endpoint, database):
        self.driver = ydb.Driver(endpoint=endpoint, database=database,
                                 credentials=MetadataUrlCredentials())
        self.driver.wait(fail_fast=True, timeout=5)
        self.pool = ydb.SessionPool(self.driver)

    def query(self, declarations, statement, **values):
        params = {"$" + key: value for key, value in values.items()}

        def execute(session):
            prepared = session.prepare(declarations + "\n" + statement)
            result = session.transaction(ydb.SerializableReadWrite()).execute(
                prepared, params, commit_tx=True,
                settings=ydb.BaseRequestSettings().with_timeout(3).with_operation_timeout(2),
            )
            return result[0].rows if result else []

        return self.pool.retry_operation_sync(execute)

    def lookup(self, code):
        rows = self.query("DECLARE $code AS Utf8;",
                          "SELECT * FROM links WHERE code = $code;", code=code)
        return rows[0] if rows else None

    def add_click(self, code, day, retention_days):
        expires = datetime.combine(day + timedelta(days=retention_days), time.min, timezone.utc)
        try:
            self.query(
                "DECLARE $code AS Utf8; DECLARE $day AS Utf8; DECLARE $expires AS Timestamp;",
                """
                $today = SELECT code, total FROM daily_clicks WHERE day = $day;
                UPSERT INTO daily_clicks (code, day, total, expires_at)
                SELECT l.code AS code, $day AS day,
                       Unwrap(COALESCE(d.total, CAST(0 AS Uint64)) + CAST(1 AS Uint64)) AS total,
                       $expires AS expires_at
                FROM links AS l
                LEFT JOIN $today AS d ON l.code = d.code
                WHERE l.code = $code AND l.active = true;
                """,
                code=code, day=day.isoformat(), expires=expires,
            )
        except ydb.Error:
            logging.getLogger("aelshort").warning("Один переход не попал в суточный итог")

    def insert_link(self, code, destination, campaign, channel, placement, created_at):
        try:
            self.query(
                """
                DECLARE $code AS Utf8; DECLARE $destination AS Utf8;
                DECLARE $campaign AS Utf8; DECLARE $channel AS Utf8;
                DECLARE $placement AS Utf8; DECLARE $created AS Utf8;
                """,
                """
                INSERT INTO links (code, destination, campaign, channel, placement, created_at, active)
                VALUES ($code, $destination, $campaign, $channel, $placement, $created, true);
                """,
                code=code, destination=destination, campaign=campaign, channel=channel,
                placement=placement, created=created_at,
            )
            return True
        except ydb.PreconditionFailed:
            if self.lookup(code):
                return False
            raise

    def set_state(self, code, active):
        if self.lookup(code) is None:
            return False
        self.query("DECLARE $code AS Utf8; DECLARE $active AS Bool;",
                   "UPDATE links SET active = $active WHERE code = $code;",
                   code=code, active=bool(int(active)))
        return True

    def stats(self, begin):
        return self.query("DECLARE $begin AS Utf8;", """
            $counts = SELECT code, SUM(total) AS clicks
                      FROM daily_clicks WHERE day >= $begin GROUP BY code;
            SELECT l.*, COALESCE(c.clicks, CAST(0 AS Uint64)) AS clicks
            FROM links AS l LEFT JOIN $counts AS c ON l.code = c.code
            ORDER BY created_at DESC, code;
        """, begin=begin)

    def report(self, begin):
        return self.query("DECLARE $begin AS Utf8;", """
            SELECT d.day AS day, d.total AS total, l.code AS code,
                   l.campaign AS campaign, l.channel AS channel, l.placement AS placement
            FROM daily_clicks AS d JOIN links AS l ON l.code = d.code
            WHERE d.day >= $begin ORDER BY d.day DESC, l.code;
        """, begin=begin)

    def health(self):
        self.query("", "SELECT code FROM links LIMIT 1;")
