import unittest
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from bookorbit_rpc.reading import ReadingActivity
from bookorbit_rpc.service import ReadingSession


class ReadingSessionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 13, 12, tzinfo=UTC)
        self.activity = ReadingActivity(1, 'Book', 'Author', 10, self.now)
        self.session = ReadingSession()
        self.timeout = 300

    def test_progress_preserves_timestamp(self) -> None:
        start = self.session.update(self.activity, self.now, self.timeout)
        self.assertEqual(start, int(self.now.timestamp() * 1000))
        for seconds in (60, 120, 240, 360):
            now = self.now + timedelta(seconds=seconds)
            activity = replace(self.activity, percentage=seconds / 10, updated_at=now)
            self.assertEqual(self.session.update(activity, now, self.timeout), start)

    def test_switch_book_resets_timestamp(self) -> None:
        self.session.update(self.activity, self.now, self.timeout)
        now = self.now + timedelta(seconds=60)
        activity = replace(self.activity, book_id=2, updated_at=now)
        self.assertEqual(
            self.session.update(activity, now, self.timeout), int(now.timestamp() * 1000)
        )

    def test_inactivity_resets_timestamp(self) -> None:
        self.session.update(self.activity, self.now, self.timeout)
        now = self.now + timedelta(seconds=300)
        self.assertIsNone(self.session.update(None, now, self.timeout))
        now += timedelta(seconds=60)
        activity = replace(self.activity, updated_at=now)
        self.assertEqual(
            self.session.update(activity, now, self.timeout), int(now.timestamp() * 1000)
        )

    def test_gap_between_syncs_resets_timestamp(self) -> None:
        self.session.update(self.activity, self.now, self.timeout)
        now = self.now + timedelta(seconds=300)
        activity = replace(self.activity, updated_at=now)
        self.assertEqual(
            self.session.update(activity, now, self.timeout), int(now.timestamp() * 1000)
        )

    def test_temporary_disconnect_preserves_timestamp(self) -> None:
        start = self.session.update(self.activity, self.now, self.timeout)
        now = self.now + timedelta(seconds=90)
        self.assertEqual(self.session.update(self.activity, now, self.timeout), start)
