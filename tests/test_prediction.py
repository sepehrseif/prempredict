from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from history.models import Prediction
from prempredict.predictions import PredictionSetupError, model_version
from prempredict.teams import CURRENT_SEASON, load_teams


class MatchSelectionTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user("fan"))
        self.teams = load_teams(CURRENT_SEASON)

    def pick(self, home, away):
        return self.client.post(reverse("prediction"), {"home_team": home, "away_team": away,
                                                        "action": "confirm", "accept_terms": "yes"}, follow=True)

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

    def test_reopening_uses_saved_form_after_new_results_arrive(self):
        form = {
            "teams": {
                "Arsenal FC": {"results": ["W", "D"], "latest_match": "2026-12-06"},
                "Chelsea FC": {"results": ["L"], "latest_match": "2026-12-05"},
            },
            "checked_at": "2026-12-07T09:30:00+00:00",
            "overdue": True,
        }
        with mock.patch("prempredict.predictions.load_recent_form", return_value=form) as lookup:
            response = self.pick("Arsenal FC", "Chelsea FC")
            saved_url, _ = response.redirect_chain[0]
            lookup.return_value = {"Arsenal FC": ["L"], "Chelsea FC": ["W"]}
            reopened = self.client.get(saved_url)
            lookup.assert_called_once_with("Arsenal FC", "Chelsea FC", CURRENT_SEASON)

        self.assertEqual(Prediction.objects.get().recent_form, form)
        for page in (response, reopened):
            self.assertContains(page, "oldest → newest")
            self.assertContains(page, "Results last checked 7 Dec 2026, 10:30 CET")
            self.assertContains(page, "scheduled check was overdue")
            self.assertContains(page, '<div class="form-row"><dt>Arsenal</dt><dd>'
                                '<span class="form-badge form-W">W</span>'
                                '<span class="form-badge form-D">D</span></dd>'
                                '<dd class="form-date">Latest match 6 Dec 2026</dd></div>', html=True)
            self.assertContains(page, '<div class="form-row"><dt>Chelsea</dt><dd>'
                                '<span class="form-badge form-L">L</span></dd>'
                                '<dd class="form-date">Latest match 5 Dec 2026</dd></div>', html=True)

    def test_prediction_with_unavailable_form_still_shows_its_result(self):
        with mock.patch("prempredict.predictions.load_recent_form", return_value={}):
            response = self.pick("Arsenal FC", "Chelsea FC")
        self.assertContains(response, "Recent form unavailable", count=2)
        self.assertContains(response, "Predicted score")

    def test_older_saved_prediction_shows_unavailable_form(self):
        saved = Prediction.objects.create(
            user=User.objects.get(username="fan"), home="Arsenal FC", away="Chelsea FC",
            season=CURRENT_SEASON, home_win=50, draw=30, away_win=20,
            home_goals=1, away_goals=0, home_xg=1.5, away_xg=1, version="v1",
        )
        response = self.client.get(reverse("prediction"), {"saved": saved.pk})
        self.assertContains(response, "Recent form unavailable", count=2)
        self.assertContains(response, '<span class="version-tag">v1</span>')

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


class BettingNoticeTests(TestCase):
    teams = {"home_team": "Chelsea FC", "away_team": "Arsenal FC"}

    def setUp(self):
        self.fan = User.objects.create_user("notice-fan")
        self.client.force_login(self.fan)

    def submit(self, **fields):
        return self.client.post(reverse("prediction"), {**self.teams, **fields}, follow=True)

    @mock.patch("prempredict.views.predict")
    def test_direct_post_skip_alone_and_cancel_never_run_prediction(self, predict):
        first = self.submit()
        self.assertContains(first, 'name="accept_terms" value="yes" required')
        self.assertContains(first, 'name="skip_reminder" value="yes">')
        self.assertContains(first, "Chelsea FC vs Arsenal FC")
        denied = self.submit(action="confirm", skip_reminder="yes")
        self.assertContains(denied, "Please accept the terms")
        cancelled = self.submit(action="cancel", accept_terms="yes", skip_reminder="yes")
        self.assertNotContains(cancelled, 'name="accept_terms"')
        for field, value in self.teams.items():
            self.assertEqual(cancelled.context["form"][field].value(), value)
        self.assertContains(self.submit(), 'name="accept_terms"')
        predict.assert_not_called()
        self.assertFalse(self.fan.predictions.exists())

    def test_acceptance_saves_once_and_reminds_again(self):
        result = self.submit(action="confirm", accept_terms="yes")
        self.assertContains(result, "Predicted score")
        self.assertNotContains(self.client.get(result.redirect_chain[-1][0]), 'name="accept_terms"')
        self.assertContains(self.submit(), 'name="accept_terms"')
        self.assertEqual(self.fan.predictions.count(), 1)

    def test_accepted_opt_out_persists_per_fan(self):
        self.submit(action="confirm", accept_terms="yes", skip_reminder="yes")
        self.client.logout()
        self.client.force_login(self.fan)
        self.assertContains(self.submit(), "Predicted score")
        self.client.force_login(User.objects.create_user("another-fan"))
        self.assertContains(self.submit(), 'name="accept_terms"')
