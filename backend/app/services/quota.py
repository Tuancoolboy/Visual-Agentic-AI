"""Persistent daily prompt quota for the application's single local member."""
from contextlib import closing
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
import sqlite3
from zoneinfo import ZoneInfo

from app.schemas import DailyUsage

LOCAL_MEMBER = 'local-member'


class DailyLimitExceeded(Exception):
    def __init__(self, usage: DailyUsage):
        self.usage = usage
        super().__init__('DAILY_PROMPT_LIMIT')


class DailyQuota:
    def __init__(self, path: Path, limit: int = 10, timezone_name: str = 'Asia/Ho_Chi_Minh'):
        self.path = path
        self.limit = limit
        self.zone = ZoneInfo(timezone_name)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=5)) as connection, connection:
            connection.execute('CREATE TABLE IF NOT EXISTS prompt_usage (run_id TEXT PRIMARY KEY, member_id TEXT NOT NULL, day TEXT NOT NULL)')
            connection.execute('CREATE INDEX IF NOT EXISTS prompt_usage_member_day ON prompt_usage(member_id, day)')

    def _window(self, now: datetime | None):
        now = now or datetime.now(timezone.utc)
        if now.tzinfo is None:
            raise ValueError('Quota clock must be timezone-aware')
        local = now.astimezone(self.zone)
        reset = datetime.combine(local.date() + timedelta(days=1), time.min, tzinfo=self.zone)
        return local.date().isoformat(), reset.isoformat()

    def _usage(self, used: int, reset: str):
        return DailyUsage(limit=self.limit, used=used, remaining=max(0, self.limit-used), resets_at=reset, timezone=self.zone.key)

    def status(self, *, now: datetime | None = None) -> DailyUsage:
        day, reset = self._window(now)
        with closing(sqlite3.connect(self.path, timeout=5)) as connection:
            used = connection.execute('SELECT COUNT(*) FROM prompt_usage WHERE member_id=? AND day=?', (LOCAL_MEMBER, day)).fetchone()[0]
        return self._usage(used, reset)

    def consume(self, run_id: str, *, now: datetime | None = None) -> DailyUsage:
        """Atomically reserve one prompt; all browsers and backend instances share this counter."""
        day, reset = self._window(now)
        with closing(sqlite3.connect(self.path, timeout=5)) as connection, connection:
            connection.execute('BEGIN IMMEDIATE')
            used = connection.execute('SELECT COUNT(*) FROM prompt_usage WHERE member_id=? AND day=?', (LOCAL_MEMBER, day)).fetchone()[0]
            if used >= self.limit:
                raise DailyLimitExceeded(self._usage(used, reset))
            connection.execute('INSERT INTO prompt_usage(run_id,member_id,day) VALUES (?,?,?)', (run_id, LOCAL_MEMBER, day))
        return self._usage(used+1, reset)

    def refund(self, run_id: str) -> None:
        """Release only a prompt that failed before the run was accepted; retries are idempotent."""
        with closing(sqlite3.connect(self.path, timeout=5)) as connection, connection:
            connection.execute('DELETE FROM prompt_usage WHERE run_id=? AND member_id=?', (run_id, LOCAL_MEMBER))
