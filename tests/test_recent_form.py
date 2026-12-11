import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from django.test import SimpleTestCase
from unittest.mock import patch

from prempredict.recent_form import load_recent_form


class RecentFormTests(SimpleTestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.path = Path(folder) / "matches.sqlite3"
        self.enterContext(patch("prempredict.recent_form.DATABASE_PATH", self.path))

    def test_latest_five_completed_matches_from_each_teams_perspective(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("CREATE TABLE matches (id INTEGER PRIMARY KEY, Date, HomeTeam, AwayTeam, FTR)")
            db.executemany("INSERT INTO matches (Date, HomeTeam, AwayTeam, FTR) VALUES (?, ?, ?, ?)", [
                ("2026-09-06", "Chelsea FC", "Arsenal FC", "A"),
                ("2026-09-01", "Arsenal FC", "Chelsea FC", "D"),
                ("2026-09-02", "Hull City", "Arsenal FC", "H"),
                ("2026-09-03", "Arsenal FC", "Fulham FC", "H"),
                ("2026-09-04", "Arsenal FC", "Hull City", "A"),
                ("2026-09-05", "Leeds United", "Arsenal FC", "D"),
                ("2026-09-07", "Arsenal FC", "Chelsea FC", None),
            ])
            db.commit()

        self.assertEqual(load_recent_form("Arsenal FC", "Chelsea FC")["teams"], {
            "Arsenal FC": {"results": ["L", "W", "L", "D", "W"], "latest_match": "2026-09-06"},
            "Chelsea FC": {"results": ["D", "L"], "latest_match": "2026-09-06"},
        })
        self.assertEqual(load_recent_form("Chelsea FC", "Brentford")["teams"]["Brentford"]["results"], [])

    def test_missing_database_is_left_missing(self):
        self.assertEqual(load_recent_form("Arsenal FC", "Chelsea FC"), {})
        self.assertFalse(self.path.exists())

    def test_unreadable_results_are_unavailable(self):
        self.path.write_bytes(b"invalid sqlite file")
        self.assertEqual(load_recent_form("Arsenal FC", "Chelsea FC"), {})
