from pathlib import Path

import pandas as pd

from data.team_names import normalize_team_name
from model.features import _parse_dates


# Find the folder containing the original season CSV files.
PROJECT_DIR = Path(__file__).resolve().parent.parent
ODDS_DIR = PROJECT_DIR / "data" / "Seasons information"

# These columns identify a match across different datasets.
MATCH_KEYS = ["Season", "Date", "HomeTeam", "AwayTeam"]

# Bet365 odds: home win, draw and away win.
ODDS_COLUMNS = ["B365H", "B365D", "B365A"]


def load_betting_odds(seasons, source_dir=ODDS_DIR):
    """Read match results and Bet365 odds for the requested seasons."""
    frames = []

    # Read each requested season once.
    for season in sorted(set(seasons)):
        path = source_dir / f"{season}.csv"

        # Older CSV files may use a different text encoding.
        try:
            matches = pd.read_csv(path, encoding="utf-8-sig")
        except UnicodeDecodeError:
            matches = pd.read_csv(path, encoding="cp1252")

        # Stop if a column needed for the comparison is missing.
        required = [
            "Date", "HomeTeam", "AwayTeam", "FTR",
            *ODDS_COLUMNS,
        ]
        missing = [
            column for column in required
            if column not in matches.columns
        ]
        if missing:
            raise ValueError(f"{path.name}: missing columns {missing}")

        # Keep completed matches and only the columns we need.
        matches = matches.loc[
            matches["FTR"].isin(["H", "D", "A"]), required
        ].copy()

        # Add the season and standardize dates for matching.
        matches["Season"] = season
        matches["Date"] = _parse_dates(matches["Date"])

        # Reject missing names and standardize team names.
        for column in ("HomeTeam", "AwayTeam"):
            names = matches[column].astype("string")

            if (names.isna() | names.str.strip().eq("")).any():
                raise ValueError(f"{path.name}: missing {column}")

            matches[column] = names.map(normalize_team_name)

        frames.append(matches)

    # At least one season must be requested.
    if not frames:
        raise ValueError("No seasons were supplied")

    # Combine the seasons into one table.
    odds = pd.concat(frames, ignore_index=True)

    # Duplicate matches could produce an incorrect comparison.
    if odds.duplicated(MATCH_KEYS).any():
        raise ValueError("Duplicate matches found in betting odds")

    return odds