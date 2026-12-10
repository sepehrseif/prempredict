"""Train the Poisson goal model, evaluate it on the same split as the other models,
and compare it with the logistic-regression / gradient-boosting probability model
(and the result model, if its test predictions have a recognisable column).

Run train_probability_model.py (and train_result_model.py) first, so that their
test-prediction CSV files exist and can be used for the comparison.
"""
import json
from datetime import datetime

import joblib
import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.metrics import mean_absolute_error, mean_poisson_deviance

from features import (
    DATA_PATH, FEATURE_COLUMNS, PROBABILITY_TEST_PREDICTIONS_PATH, RESULT_TEST_PREDICTIONS_PATH,
    TRAIN_END_SEASON, VALID_END_SEASON, build_features, split_train_valid_test,
)
from model_tools import (
    ORDER, Report, brier_score, calibration_table, log_loss, probabilities,
    ranked_probability_score,
)
from poisson_tools import (
    ALPHAS, POISSON_MODEL_PATH, POISSON_PARAMS_PATH, POISSON_REPORT_PATH,
    POISSON_TEST_PREDICTIONS_PATH, PoissonGoalModel, most_likely_scores, result_from_score,
)

report = Report()
data, final_elo = build_features()
train, valid, test = split_train_valid_test(data)


def seasons_of(part):
    return f"{part['Season'].min()} to {part['Season'].max()}"


def fit_poisson(part, alpha):
    return PoissonGoalModel(alpha).fit(part[FEATURE_COLUMNS], part["FTHG"], part["FTAG"])


def outcome_scores(proba, y):
    return {
        "log_loss": log_loss(y, proba),
        "brier": brier_score(y, proba),
        "rps": ranked_probability_score(y, proba),
        "accuracy": float((proba.idxmax(axis=1) == y.values).mean()),
    }


def goal_scores(model, part):
    xg = model.expected_goals(part[FEATURE_COLUMNS])
    return {
        "deviance_home": mean_poisson_deviance(part["FTHG"], xg["xG_Home"]),
        "deviance_away": mean_poisson_deviance(part["FTAG"], xg["xG_Away"]),
        "mae_home": mean_absolute_error(part["FTHG"], xg["xG_Home"]),
        "mae_away": mean_absolute_error(part["FTAG"], xg["xG_Away"]),
    }


report.add("POISSON GOAL MODEL (expected goals -> score -> home win / draw / away win)")
report.add(f"Created: {datetime.now():%Y-%m-%d %H:%M}")
report.add(f"Data file: {DATA_PATH}")
report.add(f"Training:   {len(train):5d} matches, seasons {seasons_of(train)}")
report.add(f"Validation: {len(valid):5d} matches, seasons {seasons_of(valid)}")
report.add(f"Test:       {len(test):5d} matches, seasons {seasons_of(test)}")

X_valid, y_valid = valid[FEATURE_COLUMNS], valid["FTR"]
X_test, y_test = test[FEATURE_COLUMNS], test["FTR"]

# ---------------------------------------------------------------- step 1: validation
baseline = DummyClassifier(strategy="prior").fit(train[FEATURE_COLUMNS], train["FTR"])
baseline_valid = outcome_scores(probabilities(baseline, X_valid), y_valid)

validation = {}
for alpha in ALPHAS:
    model = fit_poisson(train, alpha)
    validation[f"Poisson alpha={alpha}"] = {
        **outcome_scores(model.predict_proba(X_valid), y_valid), **goal_scores(model, valid),
    }

# same selection rule as the probability model: lowest log loss on the H/D/A outcome
ranking = sorted(validation.items(), key=lambda item: item[1]["log_loss"])
best_name = ranking[0][0]
best_alpha = float(best_name.split("=")[1])

report.add("\nSTEP 1 - VALIDATION (fitted on the training seasons)")
report.add(f"{'Model':<25}{'Log loss':>10}{'Brier':>9}{'RPS':>9}{'Acc':>8}{'MAE H':>8}{'MAE A':>8}")
report.add(f"{'Baseline (frequencies)':<25}{baseline_valid['log_loss']:>10.4f}{baseline_valid['brier']:>9.4f}"
           f"{baseline_valid['rps']:>9.4f}{baseline_valid['accuracy']:>8.3f}")
for name, s in ranking:
    report.add(f"{name:<25}{s['log_loss']:>10.4f}{s['brier']:>9.4f}{s['rps']:>9.4f}"
               f"{s['accuracy']:>8.3f}{s['mae_home']:>8.3f}{s['mae_away']:>8.3f}")
report.add(f"\nChosen model (lowest outcome log loss on validation): {best_name}")

# ---------------------------------------------------------------- step 2: test
trainval = pd.concat([train, valid])
chosen = fit_poisson(trainval, best_alpha)
baseline_final = DummyClassifier(strategy="prior").fit(trainval[FEATURE_COLUMNS], trainval["FTR"])

grid = chosen.predict_grid(X_test)
xg = chosen.expected_goals(X_test)
proba = chosen.predict_proba(X_test)
mode_home, mode_away = most_likely_scores(grid)
result_from_mode = result_from_score(mode_home, mode_away)

poisson_test = outcome_scores(proba, y_test)
poisson_goals = goal_scores(chosen, test)
baseline_test = outcome_scores(probabilities(baseline_final, X_test), y_test)
score_hit = float(((mode_home == test["FTHG"].to_numpy()) & (mode_away == test["FTAG"].to_numpy())).mean())
mode_accuracy = float((result_from_mode == y_test.to_numpy()).mean())

report.add("\nSTEP 2 - TEST (fitted on training + validation seasons)")
report.add(f"{'Model':<25}{'Log loss':>10}{'Brier':>9}{'RPS':>9}{'Acc':>8}")
report.add(f"{'Baseline (frequencies)':<25}{baseline_test['log_loss']:>10.4f}{baseline_test['brier']:>9.4f}"
           f"{baseline_test['rps']:>9.4f}{baseline_test['accuracy']:>8.3f}")
report.add(f"{best_name:<25}{poisson_test['log_loss']:>10.4f}{poisson_test['brier']:>9.4f}"
           f"{poisson_test['rps']:>9.4f}{poisson_test['accuracy']:>8.3f}")

report.add("\nGoal predictions on the test seasons")
report.add(f"  Average goals   home: actual {test['FTHG'].mean():.3f}  predicted {xg['xG_Home'].mean():.3f}"
           f"   away: actual {test['FTAG'].mean():.3f}  predicted {xg['xG_Away'].mean():.3f}")
report.add(f"  MAE             home: {poisson_goals['mae_home']:.3f}   away: {poisson_goals['mae_away']:.3f}")
report.add(f"  Poisson deviance home: {poisson_goals['deviance_home']:.3f}   away: {poisson_goals['deviance_away']:.3f}")
report.add(f"  Exact score hit rate (most likely scoreline): {score_hit:.3f}")
report.add(f"  Result accuracy when the winner is taken from the most likely scoreline: {mode_accuracy:.3f}")

report.add("\nCalibration on the test seasons (when the model says X%, how often does it happen?):")
for outcome in ORDER:
    report.add(f"\nOutcome {outcome}")
    report.add(calibration_table(y_test, proba, outcome).to_string())

predictions = test[["Date", "Season", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "FTR"]].copy()
predictions["xG_Home"] = xg["xG_Home"].round(3)
predictions["xG_Away"] = xg["xG_Away"].round(3)
predictions["P_Home"] = proba["H"].round(4)
predictions["P_Draw"] = proba["D"].round(4)
predictions["P_Away"] = proba["A"].round(4)
predictions["MostLikely"] = proba.idxmax(axis=1)
predictions["PredScore"] = [f"{h}-{a}" for h, a in zip(mode_home, mode_away)]
predictions["ResultFromScore"] = result_from_mode
predictions.to_csv(POISSON_TEST_PREDICTIONS_PATH, index=False)

# ---------------------------------------------------------------- step 3: comparison
report.add("\nSTEP 3 - COMPARISON ON THE SAME TEST MATCHES")
rows = {"Baseline (frequencies)": baseline_test, f"Poisson ({best_name})": poisson_test}

other = None
if PROBABILITY_TEST_PREDICTIONS_PATH.exists():
    other = pd.read_csv(PROBABILITY_TEST_PREDICTIONS_PATH)
    same = (len(other) == len(test)
            and (other["HomeTeam"].to_numpy() == test["HomeTeam"].to_numpy()).all()
            and (other["AwayTeam"].to_numpy() == test["AwayTeam"].to_numpy()).all())
    if same:
        other_proba = pd.DataFrame(
            {"H": other["P_Home"].to_numpy(), "D": other["P_Draw"].to_numpy(), "A": other["P_Away"].to_numpy()},
            index=test.index,
        )
        rows["Probability model (LR / GB)"] = outcome_scores(other_proba, y_test)
    else:
        report.add("(probability_test_predictions.csv does not match the current test set - "
                   "run train_probability_model.py again)")
        other = None
else:
    report.add("(run train_probability_model.py first to include the probability model)")

report.add(f"\n{'Model':<40}{'Log loss':>10}{'Brier':>9}{'RPS':>9}{'Acc':>8}")
for name, s in rows.items():
    report.add(f"{name:<40}{s['log_loss']:>10.4f}{s['brier']:>9.4f}{s['rps']:>9.4f}{s['accuracy']:>8.3f}")
report.add("(log loss, Brier and RPS: lower is better; Acc: higher is better)")

# How often is each result predicted? Poisson rarely predicts a draw with plain argmax.
report.add("\nShare of each result: actual vs predicted (hard predictions)")
actual_share = y_test.value_counts(normalize=True).reindex(ORDER, fill_value=0)
hard = {
    "Actual": actual_share,
    "Poisson argmax": proba.idxmax(axis=1).value_counts(normalize=True).reindex(ORDER, fill_value=0),
    "Poisson scoreline": pd.Series(result_from_mode).value_counts(normalize=True).reindex(ORDER, fill_value=0),
}
if other is not None:
    hard["Probability model"] = other["MostLikely"].value_counts(normalize=True).reindex(ORDER, fill_value=0)
if RESULT_TEST_PREDICTIONS_PATH.exists():
    res = pd.read_csv(RESULT_TEST_PREDICTIONS_PATH)
    # the result model's prediction column: adjust the names here if yours differs
    column = next((c for c in ("Predicted", "PredictedResult", "Prediction", "Pred") if c in res.columns), None)
    if column is not None and len(res) == len(test):
        hard["Result model"] = res[column].value_counts(normalize=True).reindex(ORDER, fill_value=0)
        report.add(f"Result model accuracy: {(res[column].to_numpy() == y_test.to_numpy()).mean():.3f}")
    else:
        report.add("(result model column not recognised - edit the column names in this script to include it)")
report.add(pd.DataFrame(hard).round(3).to_string())

# ---------------------------------------------------------------- step 4: final model
final_model = fit_poisson(data, best_alpha)
joblib.dump(final_model, POISSON_MODEL_PATH)

params = {
    "task": "Poisson goals -> scoreline -> home win / draw / away win",
    "created": f"{datetime.now():%Y-%m-%d %H:%M}",
    "model_name": best_name,
    "alpha": best_alpha,
    "feature_columns": FEATURE_COLUMNS,
    "seasons": {
        "training": seasons_of(train),
        "validation": seasons_of(valid),
        "test": seasons_of(test),
        "final_model_trained_on": seasons_of(data),
    },
    "train_end_season": TRAIN_END_SEASON,
    "valid_end_season": VALID_END_SEASON,
    "validation_scores_all_models": validation,
    "baseline_validation": baseline_valid,
    "test_scores": {**poisson_test, **poisson_goals, "exact_score_hit_rate": score_hit,
                    "accuracy_from_most_likely_score": mode_accuracy},
    "baseline_test": baseline_test,
}
POISSON_PARAMS_PATH.write_text(json.dumps(params, indent=2, default=str), encoding="utf-8")

report.add("\nSTEP 4 - FINAL MODEL")
report.add(f"Refitted on all {len(data)} matches ({seasons_of(data)}) and saved to:")
report.add(f"  {POISSON_MODEL_PATH}")
report.add(f"  {POISSON_PARAMS_PATH}")
report.save(POISSON_REPORT_PATH)
print(f"\nReport saved to {POISSON_REPORT_PATH}")
