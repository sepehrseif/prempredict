from pathlib import Path

import pandas as pd

from data.team_names import normalize_team_name
from model.features import _parse_dates

# Reuse the metrics already used to evaluate our models.
from model.model_tools import (
    ORDER,
    brier_score,
    log_loss,
    ranked_probability_score,
)

# Use the same data files and test-season boundary as model training.
from model.features import (
    DATA_PATH,
    PROBABILITY_TEST_PREDICTIONS_PATH,
    VALID_END_SEASON,
)


# Locate the saved Poisson predictions for the test matches.
from model.poisson_tools import POISSON_TEST_PREDICTIONS_PATH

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


def evaluate_probabilities(actual_results, probabilities):
    """Calculate the three comparison metrics for the same matches."""
    # Empty data cannot produce meaningful scores.
    if len(actual_results) == 0:
        raise ValueError("No matches were supplied for evaluation")

    # Each result must have one matching probability row.
    if len(actual_results) != len(probabilities):
        raise ValueError("Results and probabilities have different lengths")

    # Check that results and probabilities use the same row indexes.
    if not actual_results.index.equals(probabilities.index):
        raise ValueError("Results and probabilities have different indexes")

    # Actual results must be home win, draw or away win.
    if not actual_results.isin(ORDER).all():
        raise ValueError("Actual results must contain only H, D or A")

    # Require a probability for each possible outcome.
    missing = [
        outcome for outcome in ORDER
        if outcome not in probabilities.columns
    ]
    if missing:
        raise ValueError(f"Missing probability columns: {missing}")

    # Put outcomes in H, D, A order and convert values to numbers.
    values = probabilities[ORDER].apply(
        pd.to_numeric, errors="coerce"
    )

    # Reject missing probabilities and values outside zero to one.
    invalid = values.isna() | values.lt(0) | values.gt(1)
    if invalid.any(axis=1).any():
        raise ValueError("Probabilities must be numbers between zero and one")

    # Allow small differences caused by saving rounded probabilities.
    totals = values.sum(axis=1)
    if (totals.sub(1.0).abs() > 0.0002).any():
        raise ValueError("Each probability row must sum to one")

    # Normalize small rounding differences before scoring.
    values = values.div(totals, axis=0)

    # Lower scores mean better predictions for all three metrics.
    return {
        "matches": len(actual_results),
        "log_loss": log_loss(actual_results, values),
        "brier": brier_score(actual_results, values),
        "rps": ranked_probability_score(actual_results, values),
    }



def class_prior_probabilities(past_results, match_index):
    """Use past outcome frequencies as probabilities for every test match."""
    # We need valid historical results to calculate frequencies.
    if len(past_results) == 0:
        raise ValueError("No past results were supplied")

    if not past_results.isin(ORDER).all():
        raise ValueError("Past results must contain only H, D or A")

    # Calculate the share of home wins, draws and away wins.
    # An outcome absent from the historical data gets probability zero.
    frequencies = (
        past_results.value_counts(normalize=True)
        .reindex(ORDER, fill_value=0.0)
    )

    # Give every test match the same historical probabilities.
    # Preserve the test indexes so evaluation rows stay aligned.
    return pd.DataFrame(
        {
            outcome: frequencies[outcome]
            for outcome in ORDER
        },
        index=match_index,
    )



def compare_probability_model():
    """Compare the probability model with two baselines on the same games."""
    # Read historical data and saved held-out predictions.
    history = pd.read_csv(DATA_PATH)
    predictions = pd.read_csv(PROBABILITY_TEST_PREDICTIONS_PATH)

    # Saved predictions must contain only test-season matches.
    if not predictions["Season"].gt(VALID_END_SEASON).all():
        raise ValueError("Saved predictions include non-test seasons")

    # Read odds and match them to each prediction.
    odds = load_betting_odds(predictions["Season"].unique())
    matched = align_predictions_with_odds(predictions, odds)

    # Check that predictions cover the current dataset's entire test set.
    # This prevents silently evaluating an outdated prediction file.
    current_test = history.loc[
        history["Season"].gt(VALID_END_SEASON)
        & history["FTR"].isin(ORDER),
        MATCH_KEYS + ["FTR"],
    ].copy()

    current_test = align_predictions_with_odds(current_test, odds)

    # Compare match identities rather than relying on CSV row order.
    saved_keys = pd.MultiIndex.from_frame(matched[MATCH_KEYS])
    current_keys = pd.MultiIndex.from_frame(current_test[MATCH_KEYS])

    if (
        len(saved_keys) != len(current_keys)
        or not saved_keys.isin(current_keys).all()
    ):
        raise ValueError(
            "Saved predictions do not match the current test dataset"
        )

    # Calculate class frequencies using only pre-test results.
    past_results = history.loc[
        history["Season"].le(VALID_END_SEASON)
        & history["FTR"].isin(ORDER),
        "FTR",
    ]
    prior = class_prior_probabilities(past_results, matched.index)

    # Convert betting odds into normalized outcome probabilities.
    betting = odds_to_probabilities(matched)

    # Rename saved model columns to the standard H, D, A names.
    model = matched[["P_Home", "P_Draw", "P_Away"]].rename(
        columns={
            "P_Home": "H",
            "P_Draw": "D",
            "P_Away": "A",
        }
    )



    # Read the saved Poisson predictions and match them to the odds.
    poisson_saved = pd.read_csv(POISSON_TEST_PREDICTIONS_PATH)
    poisson_matched = align_predictions_with_odds(poisson_saved, odds)

    # Both models must cover exactly the same test games.
    poisson_keys = pd.MultiIndex.from_frame(
        poisson_matched[MATCH_KEYS]
    )
    if (
        len(poisson_keys) != len(saved_keys)
        or not saved_keys.isin(poisson_keys).all()
    ):
        raise ValueError("Poisson predictions cover different test matches")

    # Put Poisson rows in the same match order as the probability model.
    poisson_matched = (
        poisson_matched.set_index(MATCH_KEYS)
        .reindex(saved_keys)
        .reset_index()
    )

    # Use the same outcome names as the existing scoring functions.
    poisson = poisson_matched[
        ["P_Home", "P_Draw", "P_Away"]
    ].rename(columns={
        "P_Home": "H",
        "P_Draw": "D",
        "P_Away": "A",
    })


       # Evaluate every method against exactly the same actual results.
    methods = {
        "Class prior": prior,
        "Bet365 odds": betting,
        "Probability model": model,
        "Poisson model": poisson,
    }

    rows = []
    for name, probabilities in methods.items():
        scores = evaluate_probabilities(matched["FTR"], probabilities)
        rows.append({"method": name, **scores})

    # Both models have passed validation; normalize rounding differences.
    model_normalized = model.div(model.sum(axis=1), axis=0)
    poisson_normalized = poisson.div(poisson.sum(axis=1), axis=0)

    # Give both models equal weight, as the website does.
    ensemble = (model_normalized + poisson_normalized) / 2

    # Score the combined probabilities on the same test matches.
    ensemble_scores = evaluate_probabilities(matched["FTR"], ensemble)
    rows.append({
        "method": "Website ensemble (50/50)",
        **ensemble_scores,
    })

    # Return the table without changing any saved files.
    return pd.DataFrame(rows)


def save_comparison_results(table, output_dir=PROJECT_DIR / "data"):
    """Save the comparison table and a short explanation of the method."""
    # Keep evaluation outputs beside the saved model files.
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    csv_path = output_dir / "baseline_comparison.csv"
    report_path = output_dir / "baseline_comparison_report.txt"

    # Save numeric results in a format that spreadsheets can read.
    table.to_csv(csv_path, index=False, float_format="%.8f")

    # Explain how the comparison was performed and its limitations.
    explanation = [
        "MODEL COMPARISON AGAINST BASELINES",
        "",
        f"Test seasons: seasons after {VALID_END_SEASON}.",
        "All methods are evaluated on the same completed test matches.",
        "Class prior uses completed training and validation results only.",
        "",
        "Betting odds source: Bet365 columns B365H, B365D and B365A",
        "from the original CSV files in data/Seasons information/.",
        "Implied probabilities: invert each odd, then divide by their total.",
        "Missing or invalid odds stop evaluation; no games are silently dropped.",
        "",
        "Model predictions come from the saved test-prediction CSV files.",
        "The final models refitted on all data are not used for this evaluation.",
        "The website ensemble gives each probability model equal weight.",
        "Saved predictions are rounded, so ensemble scores are approximate.",
        "",
        "Metrics: log loss, multiclass Brier score and RPS in H/D/A order.",
        "Lower scores are better for all three metrics.",
        "These scores measure prediction quality, not betting profitability.",
        "",
        table.to_string(
            index=False,
            float_format=lambda value: f"{value:.6f}",
        ),
    ]

    # Save the explanation and results as a readable text report.
    report_path.write_text(
        "\n".join(explanation) + "\n",
        encoding="utf-8",
    )

    return csv_path, report_path


# Run the comparison only when this module is executed as a command.
if __name__ == "__main__":
    results = compare_probability_model()
    saved_csv, saved_report = save_comparison_results(results)

    print(results.to_string(
        index=False,
        float_format=lambda value: f"{value:.6f}",
    ))
    print(f"\nTable saved to: {saved_csv}")
    print(f"Report saved to: {saved_report}")