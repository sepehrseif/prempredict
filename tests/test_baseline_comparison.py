import unittest

import pandas as pd

from model.baseline_comparison import (
    align_predictions_with_odds,
    evaluate_probabilities,
    odds_to_probabilities,
)

class ProbabilityEvaluationTests(unittest.TestCase):
    """Check probability scores and reject invalid evaluation data."""

    def test_perfect_predictions_have_zero_scores(self):
        """Give zero error when every actual result has probability one."""
        actual = pd.Series(["H", "D", "A"])

        # Each row predicts the actual result with complete certainty.
        probabilities = pd.DataFrame({
            "H": [1.0, 0.0, 0.0],
            "D": [0.0, 1.0, 0.0],
            "A": [0.0, 0.0, 1.0],
        })

        scores = evaluate_probabilities(actual, probabilities)

        self.assertEqual(scores["matches"], 3)
        for metric in ("log_loss", "brier", "rps"):
            self.assertAlmostEqual(scores[metric], 0.0)

    def test_imperfect_prediction_has_expected_scores(self):
        """Check all three scores against hand-calculated values."""
        actual = pd.Series(["H"])

        # For a home win, these probabilities produce known errors.
        probabilities = pd.DataFrame({
            "H": [0.5],
            "D": [0.25],
            "A": [0.25],
        })

        scores = evaluate_probabilities(actual, probabilities)

        self.assertAlmostEqual(scores["log_loss"], 0.69314718056)
        self.assertAlmostEqual(scores["brier"], 0.375)
        self.assertAlmostEqual(scores["rps"], 0.15625)

    def test_different_indexes_are_rejected(self):
        """Stop when results and probabilities have different row indexes."""
        actual = pd.Series(["H"], index=[0])

        # This row has a different index from the actual result.
        probabilities = pd.DataFrame({
            "H": [0.5],
            "D": [0.25],
            "A": [0.25],
        }, index=[1])

        with self.assertRaisesRegex(ValueError, "different indexes"):
            evaluate_probabilities(actual, probabilities)

    def test_incorrect_probability_total_is_rejected(self):
        """Reject probabilities that do not add up to approximately one."""
        actual = pd.Series(["H"])

        # These probabilities total 1.5, which is invalid.
        probabilities = pd.DataFrame({
            "H": [0.5],
            "D": [0.5],
            "A": [0.5],
        })

        with self.assertRaisesRegex(ValueError, "sum to one"):
            evaluate_probabilities(actual, probabilities)

    def test_rounded_probabilities_are_normalized(self):
        """Allow the small rounding error found in saved predictions."""
        actual = pd.Series(["H"])

        # Saved probabilities can total 0.9999 after rounding.
        probabilities = pd.DataFrame({
            "H": [0.3333],
            "D": [0.3333],
            "A": [0.3333],
        })

        scores = evaluate_probabilities(actual, probabilities)

        # After normalization, each outcome has probability one third.
        self.assertAlmostEqual(scores["log_loss"], 1.09861228867)
        self.assertAlmostEqual(scores["brier"], 2 / 3)
        self.assertAlmostEqual(scores["rps"], 5 / 18)



class MatchAlignmentTests(unittest.TestCase):
    """Check that predictions are matched to the correct betting odds."""

    def setUp(self):
        """Create fresh example data before each test."""
        # Example predictions use the model's full team names.
        self.predictions = pd.DataFrame({
            "Season": ["2023-2024", "2023-2024"],
            "Date": ["2023-08-12", "2023-08-13"],
            "HomeTeam": ["Arsenal FC", "Chelsea FC"],
            "AwayTeam": ["Nottingham Forest", "Liverpool FC"],
            "FTR": ["H", "D"],
        })

        # Odds use short team names and a different date format.
        # The alignment function must handle these differences.
        self.odds = pd.DataFrame({
            "Season": ["2023-2024", "2023-2024"],
            "Date": ["12/08/2023", "13/08/2023"],
            "HomeTeam": ["Arsenal", "Chelsea"],
            "AwayTeam": ["Nott'm Forest", "Liverpool"],
            "FTR": ["H", "D"],
            "B365H": [1.18, 2.50],
            "B365D": [7.00, 3.40],
            "B365A": [15.00, 2.80],
        })

    def test_shuffled_odds_match_the_correct_predictions(self):
        """Match games correctly even when the odds are in another order."""
        # Reverse the odds rows to prevent matching by row position.
        shuffled_odds = self.odds.iloc[::-1]

        matched = align_predictions_with_odds(
            self.predictions, shuffled_odds
        )

        # Both predictions must receive their own game's odds.
        self.assertEqual(len(matched), 2)
        self.assertEqual(matched["B365H"].tolist(), [1.18, 2.50])

    def test_missing_match_is_rejected(self):
        """Reject predictions without a matching odds record."""
        # Remove the second game's odds.
        incomplete_odds = self.odds.iloc[:1]

        # Expect an error instead of silently dropping the prediction.
        with self.assertRaisesRegex(ValueError, "no matching odds record"):
            align_predictions_with_odds(
                self.predictions, incomplete_odds
            )

    def test_duplicate_match_is_rejected(self):
        """Reject repeated matches in the odds table."""
        # Add a second copy of the first match.
        duplicate_odds = pd.concat(
            [self.odds, self.odds.iloc[:1]],
            ignore_index=True,
        )

        # Duplicate records must not count a match more than once.
        with self.assertRaisesRegex(ValueError, "duplicate matches"):
            align_predictions_with_odds(
                self.predictions, duplicate_odds
            )

    def test_conflicting_result_is_rejected(self):
        """Reject records that disagree about the actual result."""
        # Change the first result from a home win to an away win.
        conflicting_odds = self.odds.copy()
        conflicting_odds.loc[0, "FTR"] = "A"

        # Matching games must have the same actual result.
        with self.assertRaisesRegex(ValueError, "disagree on match results"):
            align_predictions_with_odds(
                self.predictions, conflicting_odds
            )


class OddsProbabilityTests(unittest.TestCase):
    """Check that betting odds become valid outcome probabilities."""

    def test_odds_are_inverted_and_normalized(self):
        """Check the conversion against a simple hand-calculated example."""
        # Inverse odds are 0.5, 0.25 and 0.25, already summing to one.
        odds = pd.DataFrame({
            "B365H": [2.0],
            "B365D": [4.0],
            "B365A": [4.0],
        })

        probabilities = odds_to_probabilities(odds)

        # Keep the same home, draw and away order as the models.
        self.assertEqual(probabilities.columns.tolist(), ["H", "D", "A"])
        self.assertEqual(
            probabilities.iloc[0].tolist(),
            [0.5, 0.25, 0.25],
        )

    def test_bookmaker_margin_is_normalized(self):
        """Make probabilities sum to one when inverse odds exceed one."""
        # Equal odds must produce equal probabilities after normalization.
        odds = pd.DataFrame({
            "B365H": [2.0],
            "B365D": [2.0],
            "B365A": [2.0],
        })

        probabilities = odds_to_probabilities(odds)

        for value in probabilities.iloc[0]:
            self.assertAlmostEqual(value, 1 / 3)

        self.assertAlmostEqual(probabilities.iloc[0].sum(), 1.0)

    def test_invalid_odds_are_rejected(self):
        """Reject missing, nonnumeric, infinite or impossible odds."""
        invalid_values = [
            None, "invalid", 0, 1, -2,
            float("inf"), float("-inf"),
        ]

        # Test each invalid value in every outcome column.
        for column in ("B365H", "B365D", "B365A"):
            for value in invalid_values:
                with self.subTest(column=column, value=value):
                    odds = pd.DataFrame({
                        "B365H": [value if column == "B365H" else 2.0],
                        "B365D": [value if column == "B365D" else 3.0],
                        "B365A": [value if column == "B365A" else 4.0],
                    })

                    with self.assertRaisesRegex(
                        ValueError, "finite numbers greater than one"
                    ):
                        odds_to_probabilities(odds)

    def test_missing_odds_column_is_rejected(self):
        """Require odds for all three possible outcomes."""
        # Deliberately omit the away-win odds.
        odds = pd.DataFrame({
            "B365H": [2.0],
            "B365D": [3.0],
        })

        with self.assertRaisesRegex(ValueError, "missing columns"):
            odds_to_probabilities(odds)


