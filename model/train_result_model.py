"""Train the model that predicts the RESULT of a match: H (home win), D (draw) or A (away win).

Step 1  compare candidate models on the validation seasons (training seasons only are used to fit)
Step 2  refit the chosen model on training + validation seasons and score it on the test seasons
Step 3  refit the chosen model on ALL seasons and save it for predict_match.py
Everything is saved in the data folder.
"""
import json
from datetime import datetime

import joblib
import pandas as pd
from sklearn.base import clone
from sklearn.dummy import DummyClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score

from features import (
    DATA_PATH, FEATURE_COLUMNS, RESULT_MODEL_PATH, RESULT_PARAMS_PATH, RESULT_REPORT_PATH,
    RESULT_TEST_PREDICTIONS_PATH, TRAIN_END_SEASON, VALID_END_SEASON, build_features,
    split_train_valid_test,
)
from model_tools import ORDER, Report, candidate_models, simple_params

report = Report()
data, final_elo = build_features()
train, valid, test = split_train_valid_test(data)


def seasons_of(part):
    return f"{part['Season'].min()} to {part['Season'].max()}"


def scores(model, X, y):
    pred = model.predict(X)
    return {
        "accuracy": float(accuracy_score(y, pred)),
        "macro_f1": float(f1_score(y, pred, labels=ORDER, average="macro", zero_division=0)),
    }


report.add("RESULT MODEL (H / D / A)")
report.add(f"Created: {datetime.now():%Y-%m-%d %H:%M}")
report.add(f"Data file: {DATA_PATH}")
report.add(f"Training:   {len(train):5d} matches, seasons {seasons_of(train)}")
report.add(f"Validation: {len(valid):5d} matches, seasons {seasons_of(valid)}")
report.add(f"Test:       {len(test):5d} matches, seasons {seasons_of(test)}")

X_train, y_train = train[FEATURE_COLUMNS], train["FTR"]
X_valid, y_valid = valid[FEATURE_COLUMNS], valid["FTR"]
X_test, y_test = test[FEATURE_COLUMNS], test["FTR"]

# ---------------------------------------------------------------- step 1: validation
baseline = DummyClassifier(strategy="most_frequent").fit(X_train, y_train)
baseline_valid = scores(baseline, X_valid, y_valid)

validation = {}
for name, model in candidate_models(balanced=True).items():
    validation[name] = scores(clone(model).fit(X_train, y_train), X_valid, y_valid)

ranking = sorted(
    validation.items(), key=lambda item: (item[1]["macro_f1"], item[1]["accuracy"]), reverse=True
)
best_name = ranking[0][0]

report.add("\nSTEP 1 - VALIDATION (fitted on the training seasons)")
report.add(f"{'Model':<45}{'Accuracy':>10}{'Macro F1':>10}")
report.add(f"{'Baseline (most common result)':<45}{baseline_valid['accuracy']:>10.3f}{baseline_valid['macro_f1']:>10.3f}")
for name, s in ranking:
    report.add(f"{name:<45}{s['accuracy']:>10.3f}{s['macro_f1']:>10.3f}")
report.add(f"\nChosen model (best macro F1 on validation): {best_name}")

# ---------------------------------------------------------------- step 2: test
trainval = pd.concat([train, valid])
X_trainval, y_trainval = trainval[FEATURE_COLUMNS], trainval["FTR"]

chosen = clone(candidate_models(balanced=True)[best_name]).fit(X_trainval, y_trainval)
baseline_final = DummyClassifier(strategy="most_frequent").fit(X_trainval, y_trainval)
test_scores = scores(chosen, X_test, y_test)
baseline_test = scores(baseline_final, X_test, y_test)
test_pred = chosen.predict(X_test)

report.add("\nSTEP 2 - TEST (fitted on training + validation seasons, test seasons never used before)")
report.add(f"{'Baseline':<30} accuracy {baseline_test['accuracy']:.3f}   macro F1 {baseline_test['macro_f1']:.3f}")
report.add(f"{best_name:<30} accuracy {test_scores['accuracy']:.3f}   macro F1 {test_scores['macro_f1']:.3f}")
report.add("\nPrecision / recall per result:")
report.add(classification_report(y_test, test_pred, labels=ORDER, zero_division=0, digits=3))
report.add("Confusion matrix (rows = real result, columns = predicted):")
report.add(pd.DataFrame(confusion_matrix(y_test, test_pred, labels=ORDER), index=ORDER, columns=ORDER).to_string())

predictions = test[["Date", "Season", "HomeTeam", "AwayTeam", "FTR"]].copy()
predictions["Predicted"] = test_pred
predictions.to_csv(RESULT_TEST_PREDICTIONS_PATH, index=False)

# ---------------------------------------------------------------- step 3: final model
final_model = clone(candidate_models(balanced=True)[best_name]).fit(data[FEATURE_COLUMNS], data["FTR"])
joblib.dump(final_model, RESULT_MODEL_PATH)

params = {
    "task": "result (H / D / A)",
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
RESULT_PARAMS_PATH.write_text(json.dumps(params, indent=2, default=str), encoding="utf-8")

report.add("\nSTEP 3 - FINAL MODEL")
report.add(f"Refitted on all {len(data)} matches ({seasons_of(data)}) and saved to:")
report.add(f"  {RESULT_MODEL_PATH}")
report.add(f"  {RESULT_PARAMS_PATH}")
report.save(RESULT_REPORT_PATH)
print(f"\nReport saved to {RESULT_REPORT_PATH}")
