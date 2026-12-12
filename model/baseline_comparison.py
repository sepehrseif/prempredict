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


def align_predictions_with_odds(predictions, odds):
    """Match saved predictions to odds using season, date and teams."""
    required = MATCH_KEYS + ["FTR"]

    # Both tables need match details and the actual result.
    for name, table in (("Predictions", predictions), ("Odds", odds)):
        missing = [
            column for column in required
            if column not in table.columns
        ]
        if missing:
            raise ValueError(f"{name}: missing columns {missing}")

    # Work on copies so the original tables stay unchanged.
    predictions = predictions.copy()
    odds = odds.copy()

    # Standardize both tables before matching their rows.
    for name, table in (("Predictions", predictions), ("Odds", odds)):
        table["Date"] = _parse_dates(table["Date"])

        for column in ("HomeTeam", "AwayTeam"):
            names = table[column].astype("string")

            if (names.isna() | names.str.strip().eq("")).any():
                raise ValueError(f"{name}: missing {column}")

            table[column] = names.map(normalize_team_name)

        # Each match must appear only once in each table.
        if table.duplicated(MATCH_KEYS).any():
            raise ValueError(f"{name}: duplicate matches")

    # Keep prediction order and require exactly one odds row per match.
    aligned = predictions.merge(
        odds[MATCH_KEYS + ["FTR"] + ODDS_COLUMNS],
        on=MATCH_KEYS,
        how="left",
        suffixes=("", "_odds"),
        validate="one_to_one",
        indicator=True,
        sort=False,
    )

    # Stop instead of silently excluding unmatched predictions.
    unmatched = aligned["_merge"].ne("both")
    if unmatched.any():
        raise ValueError(
            f"{unmatched.sum()} predictions have no matching odds record"
        )

    # Matching records must agree about the actual match result.
    if aligned["FTR"].ne(aligned["FTR_odds"]).any():
        raise ValueError("Predictions and odds disagree on match results")

    # Remove temporary columns used to check the match.
    return aligned.drop(columns=["FTR_odds", "_merge"])


def odds_to_probabilities(odds):
    """Convert decimal betting odds into normalized H, D and A probabilities."""
    # All three outcome odds are needed for a fair comparison.
    missing = [
        column for column in ODDS_COLUMNS
        if column not in odds.columns
    ]
    if missing:
        raise ValueError(f"Odds: missing columns {missing}")

    # Convert text values to numbers; invalid text becomes a missing value.
    values = odds[ODDS_COLUMNS].apply(
        pd.to_numeric, errors="coerce"
    )

    # Decimal odds must be finite numbers greater than one.
    invalid = (
        values.isna()
        | values.le(1)
        | values.isin([float("inf"), float("-inf")])
    )
    if invalid.any(axis=1).any():
        raise ValueError(
            "Betting odds must be finite numbers greater than one"
        )

    # Invert the odds to obtain the initial implied probabilities.
    implied = 1.0 / values

    # Normalize each match so its three probabilities sum to one.
    probabilities = implied.div(implied.sum(axis=1), axis=0)

    # Use the same outcome order as the existing model metrics.
    probabilities.columns = ["H", "D", "A"]

    return probabilities