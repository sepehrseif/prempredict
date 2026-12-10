import json
from unittest import mock

from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from prempredict import predictions
from prempredict.teams import CURRENT_SEASON, load_teams


def team(name):
    return next(t for t in load_teams(CURRENT_SEASON) if t.name == name)


def model_output(probability_model, poisson_model):
    keys = predictions.OUTCOME_KEYS
    return {
        "probabilities": {
            "probability_model": dict(zip(keys, probability_model)),
            "poisson_model": dict(zip(keys, poisson_model)),
        },
        "poisson_prediction": {
            "expected_goals": {"home": 1.5, "away": 1.0},
            "top_scorelines": [{"home_goals": 1, "away_goals": 0, "probability": 0.12}],
        },
        "warnings": [],
    }


class WholePercentagesTests(SimpleTestCase):
    def test_rounding_always_sums_to_100(self):
        for chances in [(1 / 3, 1 / 3, 1 / 3), (0.333, 0.333, 0.334), (0.695, 0.185, 0.12),
                        (0.999, 0.0005, 0.0005), (0.4, 0.3, 0.3)]:
            with self.subTest(chances=chances):
                self.assertEqual(sum(predictions.whole_percentages(chances)), 100)

    def test_points_lost_to_rounding_go_to_the_largest_remainders(self):
        self.assertEqual(predictions.whole_percentages((0.666, 0.167, 0.167)), [66, 17, 17])
        self.assertEqual(predictions.whole_percentages((0.507, 0.253, 0.24)), [51, 25, 24])


class EnsembleTests(SimpleTestCase):
    def setUp(self):
        self.home, self.away = team("Arsenal FC"), team("Chelsea FC")

    def predict_with(self, output):
        with mock.patch.object(predictions, "predict_match", return_value=output):
            return predictions.predict(self.home, self.away)

    def test_final_chances_average_the_probability_and_poisson_models(self):
        result = self.predict_with(model_output((0.70, 0.18, 0.12), (0.60, 0.22, 0.18)))
        self.assertEqual([o.percent for o in result.outcomes], [65, 20, 15])
        self.assertEqual([o.label for o in result.outcomes], ["Arsenal win", "Draw", "Chelsea win"])

    def test_headline_names_the_favourite_in_plain_words(self):
        self.assertEqual(self.predict_with(model_output((0.6, 0.2, 0.2), (0.6, 0.2, 0.2))).headline,
                         "Arsenal are favourites")
        self.assertEqual(self.predict_with(model_output((0.2, 0.2, 0.6), (0.2, 0.2, 0.6))).headline,
                         "Chelsea are favourites")
        self.assertEqual(self.predict_with(model_output((0.3, 0.4, 0.3), (0.3, 0.4, 0.3))).headline,
                         "A draw is the most likely result")
        self.assertEqual(self.predict_with(model_output((0.38, 0.27, 0.35), (0.38, 0.27, 0.35))).headline,
                         "Too close to call")

    def test_explanation_counts_out_of_100_matches(self):
        result = self.predict_with(model_output((0.5, 0.3, 0.2), (0.5, 0.3, 0.2)))
        self.assertIn("100 times, Arsenal would win about 50, 30 would end in a draw "
                      "and Chelsea would win about 20", result.explanation)

    def test_version_comes_from_the_newest_trained_model(self):
        created = {predictions.PROBABILITY_PARAMS_PATH: "2026-12-09 13:55",
                   predictions.POISSON_PARAMS_PATH: "2026-12-10 08:05"}

        def read_text(path, encoding):
            return json.dumps({"created": created[path]})

        with mock.patch("pathlib.Path.read_text", autospec=True, side_effect=read_text):
            self.assertEqual(predictions.model_version(), "v2026.12.10-0805")


class TrainedModelTests(SimpleTestCase):
    """Runs the saved models end to end."""

    def test_real_prediction_has_three_chances_summing_to_100(self):
        result = predictions.predict(team("Arsenal FC"), team("Chelsea FC"))
        self.assertEqual([o.key for o in result.outcomes], ["home_win", "draw", "away_win"])
        self.assertEqual(sum(o.percent for o in result.outcomes), 100)
        self.assertRegex(result.version, r"^v\d{4}\.\d{2}\.\d{2}-\d{4}$")


class PredictApiTests(TestCase):
    def test_api_returns_both_model_probabilities(self):
        response = self.client.post(
            reverse("predict"),
            {"home_team": "Arsenal FC", "away_team": "Chelsea FC"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.json()["data"]["probabilities"]), set(predictions.ENSEMBLE))
