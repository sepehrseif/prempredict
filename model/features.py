"""Paths, data loading and pre-match features (shared by all scripts in this folder).

Every feature is known BEFORE kickoff:
  - team ratings of the season
  - Elo rating before the match
  - average of the last 5 matches (the current match is excluded)
Match statistics of the match itself (goals, shots, cards...) are never used as inputs.
"""
import difflib
import re
from pathlib import Path

import numpy as np
import pandas as pd

# ---------------------------------------------------------------- folders
_WINDOWS_BASE = Path(r"C:\Users\abolf\Downloads\SEM\AI Applications\group07")
# If the Windows folder does not exist, use the parent of the folder this file is in
BASE_FOLDER = _WINDOWS_BASE if _WINDOWS_BASE.exists() else Path(__file__).resolve().parent.parent
DATA_FOLDER = BASE_FOLDER / "data"
MODEL_FOLDER = BASE_FOLDER / "model"
RATING_FOLDER = DATA_FOLDER / "seasonal rating"  # files like 2026-2027.xlsx
DATA_PATH = DATA_FOLDER / "matches_with_ratings_all_seasons.csv"

# Everything the training scripts produce is saved in the data folder
RESULT_MODEL_PATH = DATA_FOLDER / "result_model.joblib"
RESULT_PARAMS_PATH = DATA_FOLDER / "result_model_params.json"
RESULT_REPORT_PATH = DATA_FOLDER / "result_model_report.txt"
RESULT_TEST_PREDICTIONS_PATH = DATA_FOLDER / "result_test_predictions.csv"

PROBABILITY_MODEL_PATH = DATA_FOLDER / "probability_model.joblib"
PROBABILITY_PARAMS_PATH = DATA_FOLDER / "probability_model_params.json"
PROBABILITY_REPORT_PATH = DATA_FOLDER / "probability_model_report.txt"
PROBABILITY_TEST_PREDICTIONS_PATH = DATA_FOLDER / "probability_test_predictions.csv"

# ---------------------------------------------------------------- season split
TRAIN_END_SEASON = "2018-2019"       # training:   2006-2007 ... 2018-2019
VALID_END_SEASON = "2022-2023"       # validation: 2019-2020 ... 2022-2023
                                     # test:       every season after that
DEFAULT_SEASON = "2026-2027"

# ---------------------------------------------------------------- features
RATING_COLUMNS = ["Overall", "Attack", "Midfield", "Defence"]
FORM_STATS = ["Points", "GF", "GA", "SOT"]  # points, goals for, goals against, shots on target
FORM_WINDOW = 5

ELO_START = 1500
ELO_K = 20
ELO_HOME_ADVANTAGE = 60
ELO_SEASON_CARRYOVER = 0.75  # at a new season, Elo moves 25% back toward the start value

# One value per team; each becomes Home_x, Away_x and Diff_x
PROFILE_ATTRS = RATING_COLUMNS + ["Elo"] + [f"Form_{s}" for s in FORM_STATS]
FEATURE_COLUMNS = [f"{side}_{a}" for a in PROFILE_ATTRS for side in ("Home", "Away", "Diff")]

REQUIRED_COLUMNS = (
    ["Date", "Season", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "FTR", "HST", "AST"]
    + [f"Home_{c}" for c in RATING_COLUMNS]
    + [f"Away_{c}" for c in RATING_COLUMNS]
)


def _parse_dates(column):
    """Parse dates even when the CSV contains multiple date formats."""
    values = column.astype("string").str.strip()

    parsed = pd.Series(
        pd.NaT,
        index=column.index,
        dtype="datetime64[ns]"
    )

    date_formats = [
        (r"\d{2}/\d{2}/\d{2}", "%d/%m/%y"),
        (r"\d{2}/\d{2}/\d{4}", "%d/%m/%Y"),
        (r"\d{4}-\d{2}-\d{2}", "%Y-%m-%d"),
    ]

    for pattern, date_format in date_formats:
        mask = values.str.fullmatch(pattern, na=False) & parsed.isna()

        parsed.loc[mask] = pd.to_datetime(
            values.loc[mask],
            format=date_format,
            errors="coerce"
        )

    # Check for invalid or unsupported dates
    invalid = parsed.isna()

    if invalid.any():
        examples = values[invalid].drop_duplicates().head(10).tolist()
        raise ValueError(
            f"Could not parse {invalid.sum()} dates. "
            f"Examples: {examples}"
        )

    return parsed


def _expected_home(elo_home, elo_away):
    return 1 / (1 + 10 ** ((elo_away - (elo_home + ELO_HOME_ADVANTAGE)) / 400))


def _add_elo(data):
    elo, last_season = {}, None
    home_before, away_before = [], []
    for row in data.itertuples():
        if row.Season != last_season:
            for team in elo:
                elo[team] = ELO_START + ELO_SEASON_CARRYOVER * (elo[team] - ELO_START)
            last_season = row.Season
        e_home = elo.get(row.HomeTeam, ELO_START)
        e_away = elo.get(row.AwayTeam, ELO_START)
        home_before.append(e_home)  # saved BEFORE the result is used
        away_before.append(e_away)
        score = {"H": 1.0, "D": 0.5, "A": 0.0}[row.FTR]
        change = ELO_K * (score - _expected_home(e_home, e_away))
        elo[row.HomeTeam] = e_home + change
        elo[row.AwayTeam] = e_away - change
    data["Home_Elo"], data["Away_Elo"] = home_before, away_before
    return elo  # Elo after the last match


def _long_format(data):
    """One row per team per match (home and away rows stacked)."""
    sides = [
        ("Home", "FTHG", "FTAG", "HST", {"H": 3, "D": 1, "A": 0}),
        ("Away", "FTAG", "FTHG", "AST", {"A": 3, "D": 1, "H": 0}),
    ]
    frames = []
    for side, gf, ga, sot, points in sides:
        frames.append(pd.DataFrame({
            "MatchId": data.index,
            "Date": data["Date"],
            "Side": side,
            "Team": data[f"{side}Team"],
            "Points": data["FTR"].map(points),
            "GF": data[gf],
            "GA": data[ga],
            "SOT": data[sot],
        }))
    return pd.concat(frames).sort_values(["Team", "Date", "MatchId"], kind="stable")


def _add_form(data):
    long = _long_format(data)
    for stat in FORM_STATS:
        # shift(1) = only matches BEFORE the current one
        long[f"Form_{stat}"] = long.groupby("Team")[stat].transform(
            lambda s: s.shift(1).rolling(FORM_WINDOW, min_periods=1).mean()
        )
    for side in ("Home", "Away"):
        part = long[long["Side"] == side].set_index("MatchId")
        for stat in FORM_STATS:
            data[f"{side}_Form_{stat}"] = part[f"Form_{stat}"]


def build_features(path=DATA_PATH, verbose=True):
    """Load the CSV; return (data with all feature columns, final Elo of every team)."""
    data = pd.read_csv(path)
    missing = [c for c in REQUIRED_COLUMNS if c not in data.columns]
    if missing:
        raise ValueError(f"These columns are missing in {path}: {missing}")

    data["Date"] = _parse_dates(data["Date"])
    played = data["FTR"].isin(["H", "D", "A"])
    if verbose and (~played).any():
        print(f"Ignoring {(~played).sum()} rows without a result (matches not played yet)")
    data = data[played].sort_values("Date", kind="stable").reset_index(drop=True)

    final_elo = _add_elo(data)
    _add_form(data)
    for attr in PROFILE_ATTRS:
        data[f"Diff_{attr}"] = data[f"Home_{attr}"] - data[f"Away_{attr}"]
    return data, final_elo


def split_train_valid_test(data):
    """Time-based split by season (never random)."""
    season = data["Season"]
    train = data[season <= TRAIN_END_SEASON]
    valid = data[(season > TRAIN_END_SEASON) & (season <= VALID_END_SEASON)]
    test = data[season > VALID_END_SEASON]
    for name, part in (("training", train), ("validation", valid), ("test", test)):
        if part.empty:
            raise ValueError(f"The {name} set is empty - check TRAIN_END_SEASON / VALID_END_SEASON")
    return train, valid, test


# ---------------------------------------------------------------- future matches
def load_season_ratings(season):
    """Read data/seasonal rating/<season>.xlsx (columns: Team, Overall, Attack, Midfield, Defence)."""
    if not re.fullmatch(r"\d{4}-\d{4}", season):
        raise ValueError("Season must look like 2026-2027")
    path = RATING_FOLDER / f"{season}.xlsx"
    if not path.exists():
        raise FileNotFoundError(f"Rating file not found: {path}")
    ratings = pd.read_excel(path)
    missing = [c for c in ["Team"] + RATING_COLUMNS if c not in ratings.columns]
    if missing:
        raise ValueError(f"These columns are missing in {path.name}: {missing}")
    ratings["Team"] = ratings["Team"].astype(str).str.strip()
    return ratings.set_index("Team")[RATING_COLUMNS]


def resolve_team(name, valid_names, season):
    """Accept 'arsenal fc' or 'arsenal' and return the exact team name."""
    valid_names = list(valid_names)
    key = name.strip().lower()
    exact = {n.lower(): n for n in valid_names}
    if key in exact:
        return exact[key]
    partial = [n for n in valid_names if key and key in n.lower()]
    if len(partial) == 1:
        return partial[0]
    suggestions = partial or difflib.get_close_matches(name, valid_names, n=5, cutoff=0.4)
    hint = f" Did you mean: {', '.join(suggestions)}?" if suggestions else ""
    raise ValueError(f"Team '{name}' is not in the {season} rating file.{hint}")


def team_state(data, final_elo, season):
    """Elo and last-5 form of every team as of today (end of the data)."""
    last_season = data["Season"].max()
    if season < last_season:
        raise ValueError(f"The data already reaches {last_season}; predict that season or a later one")
    elo = dict(final_elo)
    if season > last_season:  # a new season: Elo moves back toward the start value, as in training
        elo = {t: ELO_START + ELO_SEASON_CARRYOVER * (e - ELO_START) for t, e in elo.items()}
    long = _long_format(data)
    form = long.groupby("Team").tail(FORM_WINDOW).groupby("Team")[FORM_STATS].mean()
    return elo, form


def fixture_features(home_team, away_team, ratings, elo, form):
    """Feature row for one future match (same columns as in training)."""
    profile = {}
    for side, team in (("Home", home_team), ("Away", away_team)):
        values = {c: ratings.loc[team, c] for c in RATING_COLUMNS}
        values["Elo"] = elo.get(team, ELO_START)
        for stat in FORM_STATS:
            values[f"Form_{stat}"] = form.loc[team, stat] if team in form.index else np.nan
        profile[side] = values
    row = {}
    for attr in PROFILE_ATTRS:
        row[f"Home_{attr}"] = profile["Home"][attr]
        row[f"Away_{attr}"] = profile["Away"][attr]
        row[f"Diff_{attr}"] = profile["Home"][attr] - profile["Away"][attr]
    return pd.DataFrame([row])[FEATURE_COLUMNS]
