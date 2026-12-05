"""Candidate models, metrics and the report writer (shared by the training scripts)."""
import itertools
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ORDER = ["H", "D", "A"]  # column order of every probability table


class Report:
    """Print a line and keep it, so the same text can be saved to a file."""

    def __init__(self):
        self.lines = []

    def add(self, text=""):
        print(text)
        self.lines.append(str(text))

    def save(self, path):
        Path(path).write_text("\n".join(self.lines) + "\n", encoding="utf-8")


def candidate_models(balanced):
    """The models compared on the validation seasons.

    balanced=True  -> class_weight="balanced" (draws get a fair chance; for the result model)
    balanced=False -> normal weights (keeps probabilities honest; for the probability model)
    """
    weight = "balanced" if balanced else None
    models = {}
    for c in [0.01, 0.1, 1.0, 10.0]:
        models[f"LogisticRegression C={c}"] = Pipeline([
            ("imputer", SimpleImputer(strategy="median")),  # first matches have no form yet
            ("scaler", StandardScaler()),
            ("classifier", LogisticRegression(C=c, max_iter=2000, class_weight=weight)),
        ])
    for depth, rate, iters in itertools.product([2, 3], [0.03, 0.1], [100, 200]):
        models[f"GradientBoosting depth={depth} lr={rate} iter={iters}"] = HistGradientBoostingClassifier(
            max_depth=depth, learning_rate=rate, max_iter=iters, class_weight=weight, random_state=0
        )
    return models


def simple_params(model):
    """The model's hyperparameters as plain values that can be saved as JSON."""
    return {
        key: value
        for key, value in model.get_params(deep=True).items()
        if isinstance(value, (int, float, str, bool)) or value is None
    }


def probabilities(model, X):
    """Return probabilities in a consistent H, D, A order."""
    proba = pd.DataFrame(
        model.predict_proba(X),
        columns=model.classes_,
        index=X.index
    )

    return proba.reindex(columns=ORDER, fill_value=0.0)


def _onehot(y_true):
    return np.column_stack([(y_true == c).to_numpy() for c in ORDER]).astype(float)


def log_loss(y_true, proba):
    """Average of -log(probability given to the real result). Lower is better."""
    p = proba.to_numpy()[_onehot(y_true).astype(bool)]
    return float(-np.mean(np.log(np.clip(p, 1e-15, 1))))


def brier_score(y_true, proba):
    return float(np.mean(np.sum((proba.to_numpy() - _onehot(y_true)) ** 2, axis=1)))


def ranked_probability_score(y_true, proba):
    """Like Brier, but knows that H, D, A are ordered (H is closer to D than to A)."""
    diff = np.cumsum(proba.to_numpy(), axis=1) - np.cumsum(_onehot(y_true), axis=1)
    return float(np.mean(np.sum(diff[:, :2] ** 2, axis=1) / 2))


def calibration_table(y_true, proba, outcome):
    """Compare predicted and actual frequencies in probability groups."""

    bins = [0, 0.2, 0.3, 0.4, 0.5, 0.6, 1.0]

    table = pd.DataFrame({
        "predicted": proba[outcome],
        "actual": (y_true == outcome).astype(float),
    })

    table["bucket"] = pd.cut(
        table["predicted"],
        bins=bins,
        include_lowest=True
    )

    result = table.groupby(
        "bucket", observed=False
    ).agg(
        matches=("actual", "size"),
        predicted=("predicted", "mean"),
        actual=("actual", "mean")
    )

    return result.round(3)
