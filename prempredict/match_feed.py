"""Refresh the current season in the football SQLite database from Football-Data."""
import csv
import io
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from urllib.request import urlopen

from data.import_matches import DATABASE_PATH, convert_match, load_archive
from data.team_names import normalize_team_name

from .teams import CURRENT_SEASON, load_teams

CHECK_INTERVAL = timedelta(hours=6)
RESULT_COLUMNS = "Div Date HomeTeam AwayTeam FTHG FTAG FTR".split()
STAT_COLUMNS = "HTHG HTAG HTR Referee HS AS HST AST HF AF HC AC HY AY HR AR".split()


def download_season(season):
    code = "".join(year[-2:] for year in season.split("-"))
    with urlopen(f"https://football-data.co.uk/mmz4281/{code}/E0.csv", timeout=30) as response:
        return response.read().decode("utf-8-sig")


def season_results(contents, season):
    teams = {normalize_team_name(team.name): team for team in load_teams(season)}
    reader = csv.DictReader(io.StringIO(contents))
    if not set(RESULT_COLUMNS).issubset(reader.fieldnames or []):
        raise ValueError("Missing Premier League result columns")

    matches = {}
    start, end = map(int, season.split("-"))
    for row in reader:
        if row["Div"] != "E0" or None in row or None in row.values():
            raise ValueError(f"Invalid Premier League record on line {reader.line_num}")
        if not any(row[key].strip() for key in ("FTHG", "FTAG", "FTR")):
            continue  # An unplayed fixture.
        match = convert_match({key: row.get(key) for key in RESULT_COLUMNS + STAT_COLUMNS})
        home = teams.get(normalize_team_name(row["HomeTeam"]))
        away = teams.get(normalize_team_name(row["AwayTeam"]))
        if home is None or away is None or home == away:
            raise ValueError(f"Invalid team in feed on line {reader.line_num}")
        played = date.fromisoformat(match["Date"])
        if not date(start, 7, 1) <= played < date(end, 7, 1):
            raise ValueError(f"Match outside {season} on line {reader.line_num}")
        hg, ag = match["FTHG"], match["FTAG"]
        if hg is None or ag is None or min(hg, ag) < 0:
            raise ValueError(f"Missing or invalid full-time score on line {reader.line_num}")
        result = "D" if hg == ag else ("H" if hg > ag else "A")
        if match["FTR"] != result:
            raise ValueError(f"Score disagrees with result on line {reader.line_num}")
        match.update(HomeTeam=home.name, AwayTeam=away.name, Season=season)
        for stat in ("Overall", "Attack", "Midfield", "Defence"):
            home_rating = getattr(home, stat.lower())
            away_rating = getattr(away, stat.lower())
            match.update({f"Home_{stat}": home_rating, f"Away_{stat}": away_rating,
                          f"Diff_{stat}": home_rating - away_rating})
        fixture = home.name, away.name
        if fixture in matches:
            raise ValueError(f"Duplicate fixture on line {reader.line_num}")
        matches[fixture] = match
    if not matches:
        raise ValueError("Feed contains no completed matches")
    return matches


def refresh_results():
    season = CURRENT_SEASON
    with closing(sqlite3.connect(DATABASE_PATH, timeout=30)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='matches'").fetchone():
                load_archive(db)
            db.execute("CREATE TABLE IF NOT EXISTS feed_checks (season TEXT PRIMARY KEY, checked_at TEXT NOT NULL)")

        started = datetime.now(timezone.utc).isoformat()
        matches = season_results(download_season(season), season)
        with db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute("SELECT checked_at FROM feed_checks WHERE season=?", (season,)).fetchone()
            if previous and previous[0] >= started:
                return  # A concurrent refresh already published a newer check.
            existing = {(home, away): played for home, away, played in db.execute(
                "SELECT HomeTeam, AwayTeam, Date FROM matches WHERE Season=?", (season,)
            )}
            if existing.keys() - matches.keys():
                raise ValueError("Season feed is missing previously recorded fixtures")

            columns = list(next(iter(matches.values())))
            names = ", ".join(f'"{key}"' for key in columns)
            values = ", ".join(f":{key}" for key in columns)
            # Some releases omit optional statistics. Keep any already recorded for that game.
            updates = ", ".join(
                f'"{key}"=COALESCE(excluded."{key}", matches."{key}")'
                for key in ["FTHG", "FTAG", "FTR", *STAT_COLUMNS]
            )
            for fixture, match in matches.items():
                if fixture in existing and existing[fixture] != match["Date"]:
                    db.execute("UPDATE matches SET Date=? WHERE Season=? AND HomeTeam=? AND AwayTeam=?",
                               (match["Date"], season, *fixture))
            db.executemany(f"INSERT INTO matches ({names}) VALUES ({values}) "
                           f"ON CONFLICT(Div, Date, HomeTeam, AwayTeam) DO UPDATE SET {updates}", matches.values())
            db.execute("INSERT OR REPLACE INTO feed_checks VALUES (?, ?)", (season, started))
