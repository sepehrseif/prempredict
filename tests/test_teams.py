from django.test import SimpleTestCase

from prempredict.teams import CRESTS_DIR, CURRENT_SEASON, crest_path, load_teams, team_style


class TeamListTests(SimpleTestCase):
    def test_current_season_lists_the_twenty_rated_teams(self):
        teams = load_teams(CURRENT_SEASON)
        names = [team.name for team in teams]
        self.assertEqual(len(teams), 20)
        self.assertEqual(len(set(names)), 20)
        # Names must match the rating file exactly so the model can use them.
        self.assertIn("Arsenal FC", names)
        self.assertIn("Brighton & Hove Albion", names)

    def test_teams_are_sorted_by_short_name_and_carry_ratings(self):
        teams = load_teams(CURRENT_SEASON)
        self.assertEqual([t.short_name for t in teams], sorted(t.short_name for t in teams))
        arsenal = next(team for team in teams if team.name == "Arsenal FC")
        self.assertEqual((arsenal.code, arsenal.overall), ("ARS", 84.5))

    def test_every_current_team_has_its_own_style_and_code(self):
        codes = [team.code for team in load_teams(CURRENT_SEASON)]
        self.assertEqual(len(set(codes)), len(codes))

    def test_unknown_team_gets_a_fallback_style(self):
        self.assertEqual(team_style("Plymouth Argyle")[:2], ("Plymouth Argyle", "PLY"))
        self.assertEqual(team_style("West Bromwich Albion")[:2], ("West Bromwich Albion", "WBA"))

    def test_every_current_team_has_a_crest_image(self):
        for team in load_teams(CURRENT_SEASON):
            with self.subTest(team=team.name):
                self.assertIsNotNone(team.crest)
                self.assertTrue((CRESTS_DIR / team.crest.rsplit("/", 1)[1]).exists())

    def test_team_without_a_crest_image_keeps_the_drawn_badge(self):
        self.assertIsNone(crest_path("Plymouth Argyle"))
