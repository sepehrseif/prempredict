"""Bridge between the match screen and the trained models in model/.

The final home win / draw / away win chances are the average of the probability
model and the Poisson goal model, as whole percentages that add up to 100.
The Poisson model also gives the expected goals and the most likely scorelines.
"""
import json
import sys
from dataclasses import dataclass, field
from datetime import date, datetime

from django.conf import settings

from .recent_form import load_recent_form

# The saved Poisson model was pickled from scripts run inside model/, so loading it
# needs model/ on the import path (it unpickles as the module poisson_tools).
MODEL_DIR = settings.BASE_DIR / "model"
if str(MODEL_DIR) not in sys.path:
    sys.path.append(str(MODEL_DIR))

from model.features import DEFAULT_SEASON, PROBABILITY_PARAMS_PATH  # noqa: E402
from model.poisson_tools import POISSON_PARAMS_PATH  # noqa: E402
from model.predict_match import (  # noqa: E402
    InvalidPredictionInput,
    PredictionError,
    PredictionSetupError,
    predict_match,
)

__all__ = [
    "DEFAULT_SEASON", "InvalidPredictionInput", "MatchPrediction", "Outcome",
    "PredictionError", "PredictionSetupError", "Scoreline", "predict", "predict_match",
]

# The two models whose probabilities are averaged, with the file that describes each.
ENSEMBLE = {
    "probability_model": PROBABILITY_PARAMS_PATH,
    "poisson_model": POISSON_PARAMS_PATH,
}
OUTCOME_KEYS = ("home_win", "draw", "away_win")
# Below this gap (in percentage points) between the top two outcomes the match is a toss-up.
CLOSE_CALL = 5
# How many of the most likely scorelines the result lists.
LIKELY_SCORES = 3


@dataclass(frozen=True)
class Outcome:
    key: str  # home_win, draw or away_win
    label: str
    percent: int


@dataclass(frozen=True)
class Scoreline:
    home_goals: int
    away_goals: int
    percent: int  # chance of this exact score, rounded

    @property
    def outcome(self):
        if self.home_goals > self.away_goals:
            return "home_win"
        return "draw" if self.home_goals == self.away_goals else "away_win"

    def __str__(self):
        return f"{self.home_goals}–{self.away_goals}"


@dataclass(frozen=True)
class MatchPrediction:
    home: object  # prempredict.teams.Team
    away: object
    outcomes: tuple[Outcome, ...]
    version: str
    expected_goals: tuple[float, float]  # home, away
    predicted_score: Scoreline  # most likely score within the favourite outcome
    likely_scores: tuple[Scoreline, ...]  # most likely scores overall
    warnings: tuple[str, ...] = ()
    recent_form: dict = field(default_factory=dict)

    @property
    def recent_form_rows(self):
        for team in (self.home, self.away):
            entry = self.recent_form.get("teams", {}).get(team.name, {})
            results = entry.get("results", self.recent_form.get(team.name, []))
            latest = entry.get("latest_match")
            yield team.short_name, results, date.fromisoformat(latest) if latest else None

    @property
    def form_checked_at(self):
        checked = self.recent_form.get("checked_at")
        return datetime.fromisoformat(checked) if checked else None

    @property
    def favourite(self):
        return max(self.outcomes, key=lambda outcome: outcome.percent)

    @property
    def headline(self):
        """One plain sentence saying which way the match leans."""
        first, second = sorted(self.outcomes, key=lambda o: o.percent, reverse=True)[:2]
        if first.percent - second.percent < CLOSE_CALL:
            return "Too close to call"
        if first.key == "draw":
            return "A draw is the most likely result"
        team = self.home if first.key == "home_win" else self.away
        return f"{team.short_name} are favourites"

    @property
    def score_note(self):
        """Why this is the predicted score, in plain words."""
        score = self.predicted_score
        if score.outcome == "draw":
            return f"The most likely score if the match ends in a draw ({score.percent}% chance)"
        team = self.home if score.outcome == "home_win" else self.away
        return f"The most likely score if {team.short_name} win ({score.percent}% chance)"

    @property
    def explanation(self):
        """The three chances as a count out of 100 matches like this one."""
        home, draw, away = (outcome.percent for outcome in self.outcomes)
        return (
            f"If this match were played 100 times, {self.home.short_name} would win "
            f"about {home}, {draw} would end in a draw and {self.away.short_name} would "
            f"win about {away}."
        )


def whole_percentages(chances):
    """Round chances (summing to about 1) to whole percentages that sum to exactly 100."""
    total = sum(chances)
    exact = [100 * chance / total for chance in chances]
    percents = [int(value) for value in exact]
    # Hand the points lost to rounding down to the largest remainders.
    by_remainder = sorted(range(len(exact)), key=lambda i: exact[i] - percents[i], reverse=True)
    for i in by_remainder[: 100 - sum(percents)]:
        percents[i] += 1
    return percents


def average_chances(probabilities):
    """Average each outcome over the ensemble models, in OUTCOME_KEYS order."""
    return [
        sum(probabilities[model][key] for model in ENSEMBLE) / len(ENSEMBLE)
        for key in OUTCOME_KEYS
    ]


def model_version():
    """Version of the models in use: when the newest of them was trained."""
    created = []
    for path in ENSEMBLE.values():
        try:
            created.append(json.loads(path.read_text(encoding="utf-8"))["created"])
        except (OSError, ValueError, KeyError) as error:
            raise PredictionSetupError(f"Cannot read the model version from {path.name}") from error
    return datetime.strptime(max(created), "%Y-%m-%d %H:%M").strftime("v%Y.%m.%d-%H%M")


def scorelines(poisson_prediction):
    """The Poisson model's top scorelines, most likely first."""
    return tuple(
        Scoreline(item["home_goals"], item["away_goals"], round(100 * item["probability"]))
        for item in poisson_prediction["top_scorelines"]
    )


def predicted_score(scores, favourite):
    """Most likely score that gives the favourite outcome, so it agrees with the headline."""
    return next((score for score in scores if score.outcome == favourite), scores[0])


def from_saved(saved, home, away):
    """Rebuild the result shown to the fan from a saved history.models.Prediction."""
    return MatchPrediction(
        home=home,
        away=away,
        outcomes=(
            Outcome("home_win", f"{home.short_name} win", saved.home_win),
            Outcome("draw", "Draw", saved.draw),
            Outcome("away_win", f"{away.short_name} win", saved.away_win),
        ),
        version=saved.version,
        expected_goals=(saved.home_xg, saved.away_xg),
        predicted_score=Scoreline(saved.home_goals, saved.away_goals, saved.score_chance),
        likely_scores=tuple(Scoreline(*score) for score in saved.likely_scores),
        recent_form=saved.recent_form,
    )


def predict(home, away, season=DEFAULT_SEASON):
    """Predict home win, draw and away win for two teams from prempredict.teams."""
    result = predict_match(home.name, away.name, season)
    home_win, draw, away_win = whole_percentages(average_chances(result["probabilities"]))
    poisson = result["poisson_prediction"]
    scores = scorelines(poisson)
    # Same tie order as MatchPrediction.favourite: home win, then draw, then away win.
    favourite = max(zip((home_win, draw, away_win), OUTCOME_KEYS), key=lambda pair: pair[0])[1]
    return MatchPrediction(
        home=home,
        away=away,
        outcomes=(
            Outcome("home_win", f"{home.short_name} win", home_win),
            Outcome("draw", "Draw", draw),
            Outcome("away_win", f"{away.short_name} win", away_win),
        ),
        version=model_version(),
        expected_goals=(poisson["expected_goals"]["home"], poisson["expected_goals"]["away"]),
        predicted_score=predicted_score(scores, favourite),
        likely_scores=scores[:LIKELY_SCORES],
        warnings=tuple(result["warnings"]),
        recent_form=load_recent_form(home.name, away.name, season),
    )
