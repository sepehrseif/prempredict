import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd


PROJECT_DIR = Path(__file__).resolve().parent.parent


class DataPipelineTests(unittest.TestCase):
    def test_missing_team_stops_pipeline(self):
        # Use temporary files so the real datasets stay unchanged.
        with tempfile.TemporaryDirectory() as folder:
            data_dir = Path(folder)

            for name in (
                "combine_data.py",
                "team_names.py",
                "import_matches.py",
                "rebuild_database.py",
                "schema.sql",
            ):
                shutil.copy(PROJECT_DIR / "data" / name, data_dir / name)

            matches_dir = data_dir / "Seasons information"
            ratings_dir = data_dir / "seasonal rating"
            matches_dir.mkdir()
            ratings_dir.mkdir()

            # Deliberately create a match with no home team.
            pd.DataFrame([{
                "Date": "19/08/06",
                "HomeTeam": "",
                "AwayTeam": "Chelsea",
                "FTHG": 1,
                "FTAG": 0,
                "FTR": "H",
            }]).to_csv(matches_dir / "2006-2007.csv", index=False)

            pd.DataFrame([{
                "Team": "Chelsea FC",
                "Overall": 85,
                "Attack": 85,
                "Midfield": 85,
                "Defence": 85,
            }]).to_excel(ratings_dir / "2006-2007.xlsx", index=False)

            result = subprocess.run(
                [sys.executable, str(data_dir / "rebuild_database.py")],
                capture_output=True,
                text=True,
            )

            # Check failure, the error message, and absence of output.
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Team name check failed", result.stderr)
            self.assertIn("2006-2007.csv", result.stderr)
            self.assertIn("CSV row 2", result.stderr)
            self.assertIn("HomeTeam is missing or blank", result.stderr)
            self.assertFalse((data_dir / "matches.sqlite3").exists())
            self.assertFalse(
                (data_dir / "matches_with_ratings_all_seasons.csv").exists()
            )


if __name__ == "__main__":
    unittest.main()