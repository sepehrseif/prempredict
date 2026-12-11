from django.conf import settings
from django.db import models
from django.utils import timezone


class Prediction(models.Model):
    """One prediction a fan made, saved as it was shown so retraining never changes it."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="predictions",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    # Team names as in the season rating files, e.g. "Arsenal FC".
    home = models.CharField(max_length=100)
    away = models.CharField(max_length=100)
    season = models.CharField(max_length=9)

    # Chances in whole percent; the three add up to 100.
    home_win = models.PositiveSmallIntegerField()
    draw = models.PositiveSmallIntegerField()
    away_win = models.PositiveSmallIntegerField()

    # Predicted score, its chance in percent, and expected goals from the Poisson model.
    home_goals = models.PositiveSmallIntegerField()
    away_goals = models.PositiveSmallIntegerField()
    score_chance = models.PositiveSmallIntegerField("predicted score chance", default=0)
    home_xg = models.FloatField("home expected goals")
    away_xg = models.FloatField("away expected goals")
    # Most likely scores overall: [[home goals, away goals, chance in percent], ...].
    likely_scores = models.JSONField(default=list, blank=True)
    recent_form = models.JSONField(default=dict, blank=True)

    version = models.CharField("model version", max_length=32)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "-created_at"])]

    def __str__(self):
        return f"{self.home} vs {self.away} ({timezone.localtime(self.created_at):%Y-%m-%d %H:%M})"

    @classmethod
    def record(cls, user, prediction, season):
        """Save a prempredict.predictions.MatchPrediction for this user."""
        home_win, draw, away_win = (outcome.percent for outcome in prediction.outcomes)
        return cls.objects.create(
            user=user,
            home=prediction.home.name,
            away=prediction.away.name,
            season=season,
            home_win=home_win,
            draw=draw,
            away_win=away_win,
            home_goals=prediction.predicted_score.home_goals,
            away_goals=prediction.predicted_score.away_goals,
            score_chance=prediction.predicted_score.percent,
            home_xg=round(prediction.expected_goals[0], 2),
            away_xg=round(prediction.expected_goals[1], 2),
            likely_scores=[
                [score.home_goals, score.away_goals, score.percent]
                for score in prediction.likely_scores
            ],
            version=prediction.version,
            recent_form=prediction.recent_form,
        )
