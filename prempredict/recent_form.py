import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from data.import_matches import DATABASE_PATH

from .match_feed import CHECK_INTERVAL
from .teams import CURRENT_SEASON


def load_recent_form(home, away, season=CURRENT_SEASON):
    """Return each team's last five completed results, oldest first."""
    # The importer stores the full rating-file names used by the team selections.
    query = """
        SELECT Date, CASE
            WHEN FTR = 'D' THEN 'D'
            WHEN (HomeTeam = :team AND FTR = 'H') OR (AwayTeam = :team AND FTR = 'A') THEN 'W'
            ELSE 'L'
        END
        FROM matches
        WHERE (HomeTeam = :team OR AwayTeam = :team) AND FTR IN ('H', 'D', 'A')
        ORDER BY Date DESC, id DESC
        LIMIT 5
    """
    try:
        with closing(sqlite3.connect(f"{DATABASE_PATH.as_uri()}?mode=ro", uri=True)) as connection:
            connection.execute("BEGIN")
            teams = {}
            for name in (home, away):
                rows = connection.execute(query, {"team": name}).fetchall()
                teams[name] = {"results": [result for _, result in reversed(rows)],
                               "latest_match": rows[0][0] if rows else None}
            snapshot = {"teams": teams}
            if connection.execute("SELECT 1 FROM sqlite_master WHERE name='feed_checks'").fetchone():
                check = connection.execute("SELECT checked_at FROM feed_checks WHERE season=?", (season,)).fetchone()
                if check:
                    snapshot["checked_at"] = check[0]
                    snapshot["overdue"] = datetime.now(timezone.utc) - datetime.fromisoformat(check[0]) > CHECK_INTERVAL
            return snapshot
    except sqlite3.Error:
        return {}
