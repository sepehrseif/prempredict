import sqlite3
from contextlib import closing
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.test import SimpleTestCase
from django.core.management import call_command

from data.import_matches import SCHEMA_PATH
from prempredict.match_feed import refresh_results
from prempredict.recent_form import load_recent_form

HEADER = "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR\n"
FIRST = "E0,28/11/2026,Arsenal,Hull,1,0,H\n"
SECOND = "E0,05/12/2026,Man City,Arsenal,0,2,A\n"
UNPLAYED = "E0,12/12/2026,Arsenal,Chelsea,,,\n"


class MatchFeedTests(SimpleTestCase):
    def setUp(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "matches.sqlite3"
        self.db = self.enterContext(closing(sqlite3.connect(path)))
        self.db.executescript(SCHEMA_PATH.read_text())
        self.enterContext(patch("prempredict.match_feed.DATABASE_PATH", path))
        self.enterContext(patch("prempredict.recent_form.DATABASE_PATH", path))
        self.download = self.enterContext(patch("prempredict.match_feed.download_season"))

    def test_new_and_corrected_matches_reach_form_and_reruns_keep_one_row_per_fixture(self):
        self.download.return_value = HEADER + FIRST
        refresh_results()
        first = load_recent_form("Arsenal FC", "Hull City")
        self.assertEqual(first["teams"]["Arsenal FC"], {"results": ["W"], "latest_match": "2026-11-28"})

        # The provider corrects the first match's date and score, and adds an away win.
        self.download.return_value = HEADER + FIRST.replace("28/11", "29/11").replace("1,0,H", "0,1,A") + SECOND + UNPLAYED
        refresh_results()
        refresh_results()
        updated = load_recent_form("Arsenal FC", "Hull City")
        self.assertEqual(updated["teams"]["Arsenal FC"], {"results": ["L", "W"], "latest_match": "2026-12-05"})
        self.assertEqual(updated["teams"]["Hull City"], {"results": ["W"], "latest_match": "2026-11-29"})
        self.assertTrue(updated["checked_at"])
        self.assertFalse(updated["overdue"])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM matches").fetchone()[0], 2)

    def test_feed_failures_preserve_results_and_last_successful_check(self):
        self.download.return_value = HEADER + FIRST + SECOND
        refresh_results()
        self.db.execute("UPDATE feed_checks SET checked_at='2026-01-01T12:00:00+00:00'")
        self.db.commit()
        previous = load_recent_form("Arsenal FC", "Hull City")
        self.assertTrue(previous["overdue"])
        for feed in [HEADER + FIRST, HEADER + FIRST + SECOND.replace("0,2,A", "0,2,D"), "<html>error</html>"]:
            with self.subTest(feed=feed):
                self.download.return_value = feed
                with self.assertRaises(ValueError):
                    refresh_results()
                self.assertEqual(load_recent_form("Arsenal FC", "Hull City"), previous)
        self.download.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            refresh_results()
        self.assertEqual(load_recent_form("Arsenal FC", "Hull City"), previous)

    def test_worker_retries_a_failed_check_and_resumes_the_six_hour_interval(self):
        command = "history.management.commands.refresh_match_results"
        with patch(f"{command}.refresh_results", side_effect=[TimeoutError(), None]) as refresh, \
                patch(f"{command}.time.sleep", side_effect=[None, KeyboardInterrupt()]) as sleep:
            with self.assertRaises(KeyboardInterrupt):
                call_command("refresh_match_results", "--watch", stdout=StringIO(), stderr=StringIO())
        self.assertEqual(refresh.call_count, 2)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [900, 21600])
