"""Train the model that calculates the PROBABILITY of home win (H), draw (D) and away win (A).

Step 1  compare candidate models on the validation seasons (training seasons only are used to fit)
Step 2  refit the chosen model on training + validation seasons and score it on the test seasons
Step 3  refit the chosen model on ALL seasons and save it for predict_match.py
Everything is saved in the data folder. All scores are "lower is better".
"""
import json
from datetime import datetime

import joblib
import pandas as pd
from sklearn.base import clone
from sklearn.dummy import DummyClassifier

from features import (
    DATA_PATH, FEATURE_COLUMNS, PROBABILITY_MODEL_PATH, PROBABILITY_PARAMS_PATH,
    PROBABILITY_REPORT_PATH, PROBABILITY_TEST_PREDICTIONS_PATH, TRAIN_END_SEASON,
    VALID_END_SEASON, build_features, split_train_valid_test,
)
from model_tools import (
    ORDER, Report, brier_score, calibration_table, candidate_models, log_loss, probabilities,
    ranked_probability_score, simple_params,
)

report = Report()
data, final_elo = build_features()
train, valid, test = split_train_valid_test(data)


def seasons_of(part):
    return f"{part['Season'].min()} to {part['Season'].max()}"


def scores(model, X, y):
    proba = probabilities(model, X)
    return {
        "log_loss": log_loss(y, proba),
        "brier": brier_score(y, proba),
        "rps": ranked_probability_score(y, proba),
    }


report.add("PROBABILITY MODEL (home win / draw / away win)")
report.add(f"Created: {datetime.now():%Y-%m-%d %H:%M}")
report.add(f"Data file: {DATA_PATH}")
report.add(f"Training:   {len(train):5d} matches, seasons {seasons_of(train)}")
report.add(f"Validation: {len(valid):5d} matches, seasons {seasons_of(valid)}")
report.add(f"Test:       {len(test):5d} matches, seasons {seasons_of(test)}")

X_train, y_train = train[FEATURE_COLUMNS], train["FTR"]
X_valid, y_valid = valid[FEATURE_COLUMNS], valid["FTR"]
X_test, y_test = test[FEATURE_COLUMNS], test["FTR"]

# ---------------------------------------------------------------- step 1: validation
# The baseline gives every match the home/draw/away frequencies of the training data
baseline = DummyClassifier(strategy="prior").fit(X_train, y_train)
baseline_valid = scores(baseline, X_valid, y_valid)

validation = {}
for name, model in candidate_models(balanced=False).items():
    validation[name] = scores(clone(model).fit(X_train, y_train), X_valid, y_valid)

ranking = sorted(validation.items(), key=lambda item: item[1]["log_loss"])
best_name = ranking[0][0]

report.add("\nSTEP 1 - VALIDATION (fitted on the training seasons)")
report.add(f"{'Model':<45}{'Log loss':>10}{'Brier':>9}{'RPS':>9}")
report.add(f"{'Baseline (training frequencies)':<45}{baseline_valid['log_loss']:>10.4f}{baseline_valid['brier']:>9.4f}{baseline_valid['rps']:>9.4f}")
for name, s in ranking:
    report.add(f"{name:<45}{s['log_loss']:>10.4f}{s['brier']:>9.4f}{s['rps']:>9.4f}")
report.add(f"\nChosen model (lowest log loss on validation): {best_name}")

# ---------------------------------------------------------------- step 2: test
trainval = pd.concat([train, valid])
X_trainval, y_trainval = trainval[FEATURE_COLUMNS], trainval["FTR"]

chosen = clone(candidate_models(balanced=False)[best_name]).fit(X_trainval, y_trainval)
baseline_final = DummyClassifier(strategy="prior").fit(X_trainval, y_trainval)
test_scores = scores(chosen, X_test, y_test)
baseline_test = scores(baseline_final, X_test, y_test)
test_proba = probabilities(chosen, X_test)

report.add("\nSTEP 2 - TEST (fitted on training + validation seasons, test seasons never used before)")
report.add(f"{'Model':<45}{'Log loss':>10}{'Brier':>9}{'RPS':>9}")
report.add(f"{'Baseline (training frequencies)':<45}{baseline_test['log_loss']:>10.4f}{baseline_test['brier']:>9.4f}{baseline_test['rps']:>9.4f}")
report.add(f"{best_name:<45}{test_scores['log_loss']:>10.4f}{test_scores['brier']:>9.4f}{test_scores['rps']:>9.4f}")

report.add("\nCalibration on the test seasons (when the model says X%, how often does it happen?):")
for outcome in ORDER:
    report.add(f"\nOutcome {outcome}")
    report.add(calibration_table(y_test, test_proba, outcome).to_string())

predictions = test[["Date", "Season", "HomeTeam", "AwayTeam", "FTR"]].copy()
predictions["P_Home"] = test_proba["H"].round(4)
predictions["P_Draw"] = test_proba["D"].round(4)
predictions["P_Away"] = test_proba["A"].round(4)
predictions["MostLikely"] = test_proba.idxmax(axis=1)
predictions.to_csv(PROBABILITY_TEST_PREDICTIONS_PATH, index=False)

# ---------------------------------------------------------------- step 3: final model
final_model = clone(candidate_models(balanced=False)[best_name]).fit(data[FEATURE_COLUMNS], data["FTR"])
joblib.dump(final_model, PROBABILITY_MODEL_PATH)

params = {
    "task": "probabilities (home win / draw / away win)",
    "created": f"{datetime.now():%Y-%m-%d %H:%M}",
    "model_name": best_name,
    "hyperparameters": simple_params(final_model),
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
    "test_scores": test_scores,
    "baseline_test": baseline_test,
}
PROBABILITY_PARAMS_PATH.write_text(json.dumps(params, indent=2, default=str), encoding="utf-8")

report.add("\nSTEP 3 - FINAL MODEL")
report.add(f"Refitted on all {len(data)} matches ({seasons_of(data)}) and saved to:")
report.add(f"  {PROBABILITY_MODEL_PATH}")
report.add(f"  {PROBABILITY_PARAMS_PATH}")
report.save(PROBABILITY_REPORT_PATH)
print(f"\nReport saved to {PROBABILITY_REPORT_PATH}")
