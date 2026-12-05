"""Predict one match with the two saved models.

Examples (run from any folder):
    python predict_match.py "Arsenal FC" "Chelsea FC"
    python predict_match.py "Arsenal FC" "Chelsea FC" --season 2026-2027
    python predict_match.py                      (asks for the teams)

Team ratings come from  data/seasonal rating/<season>.xlsx
Elo and recent form come from the match data file (so keep it up to date).
Run train_result_model.py and train_probability_model.py first.
"""
import argparse
import json
import sys

import joblib
import pandas as pd

from features import (
    DATA_PATH, DEFAULT_SEASON, FEATURE_COLUMNS, PROBABILITY_MODEL_PATH, PROBABILITY_PARAMS_PATH,
    PROFILE_ATTRS, RESULT_MODEL_PATH, RESULT_PARAMS_PATH, build_features, fixture_features,
    load_season_ratings, resolve_team, team_state,
)
from model_tools import probabilities

parser = argparse.ArgumentParser(description="Predict one football match")
parser.add_argument("home_team", nargs="?", help="home team, e.g. 'Arsenal FC'")
parser.add_argument("away_team", nargs="?", help="away team, e.g. 'Chelsea FC'")
parser.add_argument("--season", default=DEFAULT_SEASON, help=f"season, default {DEFAULT_SEASON}")
args = parser.parse_args()

home_input = args.home_team or input("Home team: ")
away_input = args.away_team or input("Away team: ")
season = args.season

# ---- load the saved models
for path in (RESULT_MODEL_PATH, PROBABILITY_MODEL_PATH):
    if not path.exists():
        sys.exit(f"Missing {path}\nRun train_result_model.py and train_probability_model.py first.")
result_model = joblib.load(RESULT_MODEL_PATH)
probability_model = joblib.load(PROBABILITY_MODEL_PATH)

for params_path in (RESULT_PARAMS_PATH, PROBABILITY_PARAMS_PATH):
    saved = json.loads(params_path.read_text(encoding="utf-8"))
    if saved["feature_columns"] != FEATURE_COLUMNS:
        sys.exit("features.py changed since the models were trained - train them again.")

# ---- ratings of the season, Elo and recent form
try:
    ratings = load_season_ratings(season)
    home_team = resolve_team(home_input, ratings.index, season)
    away_team = resolve_team(away_input, ratings.index, season)
    if home_team == away_team:
        raise ValueError("Home team and away team must be different")
    data, final_elo = build_features(DATA_PATH, verbose=False)
    elo, form = team_state(data, final_elo, season)
except (ValueError, FileNotFoundError) as error:
    sys.exit(f"Error: {error}")

for team in (home_team, away_team):
    if team not in form.index:
        print(f"Warning: {team} has no matches in the data file; Elo starts at the default "
              "value and recent form is unknown.")

X = fixture_features(home_team, away_team, ratings, elo, form)

# ---- predictions
result = result_model.predict(X)[0]
proba = probabilities(probability_model, X).iloc[0]
result_text = {"H": f"{home_team} win", "D": "Draw", "A": f"{away_team} win"}[result]

print(f"\n{home_team} (home) vs {away_team} (away) - season {season}")
print(f"\nPredicted result: {result_text}")
print("\nProbabilities:")
print(f"  {home_team} win: {proba['H']:.1%}")
print(f"  Draw: {proba['D']:.1%}")
print(f"  {away_team} win: {proba['A']:.1%}")

inputs = pd.DataFrame({
    home_team: [X.loc[0, f"Home_{a}"] for a in PROFILE_ATTRS],
    away_team: [X.loc[0, f"Away_{a}"] for a in PROFILE_ATTRS],
}, index=PROFILE_ATTRS).round(2)
print("\nInputs used by the models (Form_* = average of the last 5 matches):")
print(inputs.to_string())
