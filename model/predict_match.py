
"""Predict one football match using the three saved models.

Terminal examples:
    python predict_match.py "Arsenal FC" "Chelsea FC"
    python predict_match.py "Arsenal FC" "Chelsea FC" --season 2026-2027
    python predict_match.py

This module can also be imported by the FastAPI endpoint.
"""

import argparse
import json
import sys

import joblib
import numpy as np
import pandas as pd

# Support both package imports (API) and direct execution (terminal).
try:
    from .features import (
        DATA_PATH,
        DEFAULT_SEASON,
        FEATURE_COLUMNS,
        PROBABILITY_MODEL_PATH,
        PROBABILITY_PARAMS_PATH,
        PROFILE_ATTRS,
        RESULT_MODEL_PATH,
        RESULT_PARAMS_PATH,
        build_features,
        fixture_features,
        load_season_ratings,
        resolve_team,
        team_state,
    )
    from .model_tools import probabilities
    from .poisson_tools import (
        POISSON_MODEL_PATH,
        POISSON_PARAMS_PATH,
    )
except ImportError:
    from features import (
        DATA_PATH,
        DEFAULT_SEASON,
        FEATURE_COLUMNS,
        PROBABILITY_MODEL_PATH,
        PROBABILITY_PARAMS_PATH,
        PROFILE_ATTRS,
        RESULT_MODEL_PATH,
        RESULT_PARAMS_PATH,
        build_features,
        fixture_features,
        load_season_ratings,
        resolve_team,
        team_state,
    )
    from model_tools import probabilities
    from poisson_tools import (
        POISSON_MODEL_PATH,
        POISSON_PARAMS_PATH,
    )



class PredictionError(Exception):
    """Base exception for prediction errors."""


class InvalidPredictionInput(PredictionError):
    """Invalid team names or match information."""


class PredictionSetupError(PredictionError):
    """Missing models, data or incompatible model configuration."""


def predict_match(home_input, away_input, season=DEFAULT_SEASON):
    """Predict a match and return results as a dictionary."""

    if not isinstance(home_input, str) or not home_input.strip():
        raise InvalidPredictionInput("Home team is required.")

    if not isinstance(away_input, str) or not away_input.strip():
        raise InvalidPredictionInput("Away team is required.")

    home_input = home_input.strip()
    away_input = away_input.strip()

    try:
        # Load saved models.
        model_paths = (
            RESULT_MODEL_PATH,
            PROBABILITY_MODEL_PATH,
            POISSON_MODEL_PATH,
        )

        for path in model_paths:
            if not path.exists():
                raise PredictionSetupError(
                    f"Missing model: {path.name}. "
                    "Train all three models first."
                )

        result_model = joblib.load(RESULT_MODEL_PATH)
        probability_model = joblib.load(PROBABILITY_MODEL_PATH)
        poisson_model = joblib.load(POISSON_MODEL_PATH)

        # Verify model feature compatibility.
        params_paths = (
            RESULT_PARAMS_PATH,
            PROBABILITY_PARAMS_PATH,
            POISSON_PARAMS_PATH,
        )

        for params_path in params_paths:
            if not params_path.exists():
                raise PredictionSetupError(
                    f"Missing model parameters: {params_path.name}"
                )

            saved = json.loads(
                params_path.read_text(encoding="utf-8")
            )

            if saved["feature_columns"] != FEATURE_COLUMNS:
                raise PredictionSetupError(
                    "features.py changed since the models were trained. "
                    "Train all three models again."
                )

        # Load seasonal ratings, Elo and recent form.
        ratings = load_season_ratings(season)

        home_team = resolve_team(
            home_input, ratings.index, season
        )

        away_team = resolve_team(
            away_input, ratings.index, season
        )

        if home_team == away_team:
            raise InvalidPredictionInput(
                "Home team and away team must be different."
            )

        data, final_elo = build_features(
            DATA_PATH, verbose=False
        )

        elo, form = team_state(data, final_elo, season)

        warnings = []

        for team in (home_team, away_team):
            if team not in form.index:
                warnings.append(
                    f"{team} has no matches in the data file; "
                    "Elo starts at the default value and "
                    "recent form is unknown."
                )

        # Build features for the requested fixture.
        X = fixture_features(
            home_team, away_team, ratings, elo, form
        )

        # Result model.
        result = result_model.predict(X)[0]

        # Probability model.
        proba = probabilities(
            probability_model, X
        ).iloc[0]

        # Poisson model.
        xg = poisson_model.expected_goals(X).iloc[0]

        grid = poisson_model.predict_grid(X)[0]

        poisson_proba = poisson_model.predict_proba(X).iloc[0]

        poisson_result = poisson_proba.idxmax()

        # Determine result for every possible scoreline.
        goals = np.arange(grid.shape[0])

        cell_result = np.where(
            goals[:, None] > goals[None, :],
            "H",
            np.where(
                goals[:, None] == goals[None, :],
                "D",
                "A",
            ),
        )

        # Find the most likely scoreline consistent with
        # the Poisson model's predicted result.
        consistent = np.where(
            cell_result == poisson_result,
            grid,
            0.0,
        )

        mode_home, mode_away = np.unravel_index(
            consistent.argmax(), consistent.shape
        )

        names = {
            "H": f"{home_team} win",
            "D": "Draw",
            "A": f"{away_team} win",
        }

        # Top 10 scorelines.
        flat = grid.ravel()
        top_indices = np.argsort(flat)[::-1][:10]

        top_scorelines = []

        for idx in top_indices:
            h, a = divmod(idx, grid.shape[1])

            top_scorelines.append({
                "score": f"{h}-{a}",
                "home_goals": int(h),
                "away_goals": int(a),
                "probability": float(grid[h, a]),
                "result": names[cell_result[h, a]],
            })

        # Model inputs.
        inputs = pd.DataFrame(
            {
                home_team: [
                    X.loc[0, f"Home_{a}"]
                    for a in PROFILE_ATTRS
                ],
                away_team: [
                    X.loc[0, f"Away_{a}"]
                    for a in PROFILE_ATTRS
                ],
            },
            index=PROFILE_ATTRS,
        ).round(2)

        # Return API-friendly data.
        return {
            "home_team": home_team,
            "away_team": away_team,
            "season": season,

            "predicted_results": {
                "result_model": names[result],
                "probability_model": names[proba.idxmax()],
                "poisson_model": names[poisson_result],
            },

            "probabilities": {
                "probability_model": {
                    "home_win": float(proba["H"]),
                    "draw": float(proba["D"]),
                    "away_win": float(proba["A"]),
                },
                "poisson_model": {
                    "home_win": float(poisson_proba["H"]),
                    "draw": float(poisson_proba["D"]),
                    "away_win": float(poisson_proba["A"]),
                },
            },

            "poisson_prediction": {
                "expected_goals": {
                    "home": float(xg["xG_Home"]),
                    "away": float(xg["xG_Away"]),
                },
                "predicted_score": {
                    "home": int(mode_home),
                    "away": int(mode_away),
                    "display": f"{mode_home}-{mode_away}",
                },
                "top_scorelines": top_scorelines,
            },

            "model_inputs": {
                "home": {
                    str(k): float(v)
                    for k, v in inputs[home_team].items()
                },
                "away": {
                    str(k): float(v)
                    for k, v in inputs[away_team].items()
                },
            },

            "warnings": warnings,
        }

    except PredictionError:
        raise

    except (ValueError, FileNotFoundError) as error:
        raise InvalidPredictionInput(str(error)) from error

    except (KeyError, json.JSONDecodeError) as error:
        raise PredictionSetupError(
            f"Invalid model configuration or data: {error}"
        ) from error

    except Exception as error:
        raise PredictionSetupError(
            f"Prediction failed: {error}"
        ) from error


def print_prediction(result):
    """Print predictions using the original terminal format."""

    home_team = result["home_team"]
    away_team = result["away_team"]
    season = result["season"]

    predicted = result["predicted_results"]
    probabilities_data = result["probabilities"]
    poisson = result["poisson_prediction"]

    names = {
        "home_win": f"{home_team} win",
        "draw": "Draw",
        "away_win": f"{away_team} win",
    }

    print(
        f"\n{home_team} (home) vs {away_team} (away) "
        f"- season {season}"
    )

    for warning in result["warnings"]:
        print(f"Warning: {warning}")

    print("\nPredicted result")
    print(
        f"  Result model (balanced classes):   "
        f"{predicted['result_model']}"
    )
    print(
        f"  Probability model (most likely):   "
        f"{predicted['probability_model']}"
    )
    print(
        f"  Poisson model (most likely):       "
        f"{predicted['poisson_model']}"
    )

    print("\nProbabilities")
    print(f"  {'':<28}{'Prob. model':>12}{'Poisson':>10}")

    for key in ("home_win", "draw", "away_win"):
        print(
            f"  {names[key]:<28}"
            f"{probabilities_data['probability_model'][key]:>12.1%}"
            f"{probabilities_data['poisson_model'][key]:>10.1%}"
        )

    xg = poisson["expected_goals"]
    score = poisson["predicted_score"]

    print("\nPoisson goal prediction")
    print(
        f"  Expected goals: {home_team} "
        f"{xg['home']:.2f} - {xg['away']:.2f} "
        f"{away_team}"
    )

    print(
        f"  Predicted score: {score['display']}  "
        f"(most likely score that gives: "
        f"{predicted['poisson_model']})"
    )

    print("  Top scorelines (all results):")

    for item in poisson["top_scorelines"]:
        print(
            f"    {item['score']}: "
            f"{item['probability']:.1%} "
            f"({item['result']})"
        )

    print(
        "\nInputs used by the models "
        "(Form_* = average of the last 5 matches):"
    )

    inputs = pd.DataFrame(
        {
            home_team: result["model_inputs"]["home"],
            away_team: result["model_inputs"]["away"],
        }
    ).round(2)

    print(inputs.to_string())


def main():
    """Existing terminal interface."""

    parser = argparse.ArgumentParser(
        description="Predict one football match"
    )

    parser.add_argument(
        "home_team",
        nargs="?",
        help="home team, e.g. 'Arsenal FC'",
    )

    parser.add_argument(
        "away_team",
        nargs="?",
        help="away team, e.g. 'Chelsea FC'",
    )

    parser.add_argument(
        "--season",
        default=DEFAULT_SEASON,
        help=f"season, default {DEFAULT_SEASON}",
    )

    args = parser.parse_args()

    home_input = args.home_team or input("Home team: ")
    away_input = args.away_team or input("Away team: ")

    try:
        result = predict_match(
            home_input,
            away_input,
            args.season,
        )

        print_prediction(result)

    except PredictionError as error:
        sys.exit(f"Error: {error}")


if __name__ == "__main__":
    main()
