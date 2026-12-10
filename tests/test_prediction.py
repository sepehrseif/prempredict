from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from prempredict.predictions import PredictionSetupError, model_version
from prempredict.teams import CURRENT_SEASON, load_teams


class MatchSelectionTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user("fan"))
        self.teams = load_teams(CURRENT_SEASON)

    def pick(self, home, away):
        return self.client.post(reverse("prediction"), {"home_team": home, "away_team": away}, follow=True)

    def test_both_dropdowns_list_every_current_team(self):
        response = self.client.get(reverse("prediction"))
        for field in ["home_team", "away_team"]:
            with self.subTest(field=field):
                options = response.context["form"].fields[field].choices
                self.assertEqual([value for value, _ in options], [team.name for team in self.teams])
        self.assertContains(response, '<option value="Brighton &amp; Hove Albion"', count=2)

    def test_dropdowns_start_on_two_different_teams(self):
        form = self.client.get(reverse("prediction")).context["form"]
        self.assertNotEqual(form["home_team"].value(), form["away_team"].value())

    def test_same_team_cannot_be_picked_twice(self):
        response = self.pick("Arsenal FC", "Arsenal FC")
        self.assertContains(response, "Pick two different teams.")
        self.assertIsNone(response.context["matchup"])

    def test_team_outside_the_current_season_is_rejected(self):
        response = self.pick("Arsenal FC", "Real Madrid")
        self.assertIn("away_team", response.context["form"].errors)
        self.assertIsNone(response.context["matchup"])

    def test_valid_pick_shows_the_matchup(self):
        response = self.pick("Arsenal FC", "Chelsea FC")
        home, away = response.context["matchup"]
        self.assertEqual((home.name, away.name), ("Arsenal FC", "Chelsea FC"))
        self.assertContains(response, "Arsenal FC vs Chelsea FC")

    def test_valid_pick_shows_three_chances_summing_to_100(self):
        response = self.pick("Arsenal FC", "Chelsea FC")
        outcomes = response.context["prediction"].outcomes
        self.assertEqual(sum(outcome.percent for outcome in outcomes), 100)
        for outcome, label in zip(outcomes, ["Arsenal win", "Draw", "Chelsea win"]):
            with self.subTest(label=label):
                self.assertEqual(outcome.label, label)
                self.assertContains(
                    response, f'data-percent="{outcome.percent}">{outcome.percent}%</span>')
                self.assertContains(response, f'<span class="outcome-label">{label}</span>')
        self.assertContains(response, "If this match were played 100 times")

    def test_prediction_names_the_model_version_that_served_it(self):
        response = self.pick("Arsenal FC", "Chelsea FC")
        self.assertContains(response, f'<span class="version-tag">{model_version()}</span>')

    def test_unavailable_model_keeps_the_matchup_and_says_so(self):
        with mock.patch("prempredict.views.predict", side_effect=PredictionSetupError("missing model")), \
                self.assertLogs("prempredict.views", "ERROR"):
            response = self.pick("Arsenal FC", "Chelsea FC")
        self.assertIsNone(response.context["prediction"])
        self.assertContains(response, "Arsenal FC vs Chelsea FC")
        self.assertContains(response, "The prediction is not available right now.")

    def test_each_side_has_a_crest_ring_backed_by_its_dropdown(self):
        response = self.client.get(reverse("prediction"))
        self.assertContains(response, 'class="ring-item"', count=2 * len(self.teams))
        self.assertContains(response, "team-ring.js")
        # The ring reads each team's card data from this script.
        self.assertContains(response, 'id="team-cards"')
        self.assertEqual(len(response.context["team_cards"]), len(self.teams))
