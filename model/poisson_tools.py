"""Poisson goal model: expected goals for the home and the away team.

Two Poisson regressions (one for home goals, one for away goals) use the SAME
features as the other models. From the two expected-goal values (lambdas) we build
a scoreline table P(home goals = i, away goals = j), and from that table:
    - the most likely score
    - P(home win), P(draw), P(away win)
"""
import numpy as np
import pandas as pd
from scipy.stats import poisson
from sklearn.impute import SimpleImputer
from sklearn.linear_model import PoissonRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

# Use a relative import when Django loads the model package.
if __package__:
    from .features import DATA_FOLDER
else:
    # Support training scripts executed directly from the terminal.
    from features import DATA_FOLDER

POISSON_MODEL_PATH = DATA_FOLDER / "poisson_model.joblib"
POISSON_PARAMS_PATH = DATA_FOLDER / "poisson_model_params.json"
POISSON_REPORT_PATH = DATA_FOLDER / "poisson_model_report.txt"
POISSON_TEST_PREDICTIONS_PATH = DATA_FOLDER / "poisson_test_predictions.csv"

ALPHAS = [0.0001, 0.001, 0.01, 0.1, 1.0, 10.0, 100.0]  # L2 strength, compared on validation
MAX_GOALS = 10  # the scoreline table covers 0..10 goals per team


def _pipeline(alpha):
    return Pipeline([
        ("imputer", SimpleImputer(strategy="median")),  # first matches have no form yet
        ("scaler", StandardScaler()),
        ("regressor", PoissonRegressor(alpha=alpha, max_iter=2000)),
    ])


def score_grid(lam_home, lam_away, max_goals=MAX_GOALS):
    """Array (n, G+1, G+1): grid[m, i, j] = P(home scores i, away scores j) in match m."""
    goals = np.arange(max_goals + 1)
    p_home = poisson.pmf(goals[None, :], np.asarray(lam_home, dtype=float)[:, None])
    p_away = poisson.pmf(goals[None, :], np.asarray(lam_away, dtype=float)[:, None])
    grid = p_home[:, :, None] * p_away[:, None, :]
    return grid / grid.sum(axis=(1, 2), keepdims=True)  # tiny tail beyond max_goals is dropped


def outcome_probabilities(grid, index):
    """Home win / draw / away win probabilities (columns H, D, A) from the scoreline table."""
    goals = np.arange(grid.shape[1])
    home_ahead = goals[:, None] > goals[None, :]
    level = goals[:, None] == goals[None, :]
    return pd.DataFrame({
        "H": grid[:, home_ahead].sum(axis=1),
        "D": grid[:, level].sum(axis=1),
        "A": grid[:, ~home_ahead & ~level].sum(axis=1),
    }, index=index)


def most_likely_scores(grid):
    """(home goals, away goals) of the single most likely scoreline in every match."""
    n, size, _ = grid.shape
    best = grid.reshape(n, -1).argmax(axis=1)
    return best // size, best % size


def result_from_score(home_goals, away_goals):
    return np.where(home_goals > away_goals, "H", np.where(home_goals == away_goals, "D", "A"))


class PoissonGoalModel:
    """Home goals ~ Poisson(lambda_home), away goals ~ Poisson(lambda_away)."""

    def __init__(self, alpha=1.0):
        self.alpha = alpha

    def fit(self, X, home_goals, away_goals):
        self.home_model_ = _pipeline(self.alpha).fit(X, home_goals)
        self.away_model_ = _pipeline(self.alpha).fit(X, away_goals)
        return self

    def expected_goals(self, X):
        return pd.DataFrame({
            "xG_Home": self.home_model_.predict(X),
            "xG_Away": self.away_model_.predict(X),
        }, index=X.index)

    def predict_grid(self, X):
        xg = self.expected_goals(X)
        return score_grid(xg["xG_Home"], xg["xG_Away"])

    def predict_proba(self, X):
        return outcome_probabilities(self.predict_grid(X), X.index)
