from pathlib import Path

import pandas as pd

project_folder = Path(__file__).resolve().parent
data_folder = project_folder / "data"

# Load both files
matches = pd.read_csv(data_folder / "initial_matches.csv")
ratings = pd.read_excel(data_folder / "2023-2024.xlsx")

# The two files spell team names differently, so map the rating names
# to the names used in the match file
team_name_map = {
    "Manchester City": "Man City",
    "Liverpool FC": "Liverpool",
    "Arsenal FC": "Arsenal",
    "Manchester United": "Man United",
    "Tottenham Hotspur": "Tottenham",
    "Chelsea FC": "Chelsea",
    "Newcastle United": "Newcastle",
    "Aston Villa": "Aston Villa",
    "West Ham United": "West Ham",
    "Brighton & Hove Albion": "Brighton",
    "Wolverhampton Wanderers": "Wolves",
    "Fulham FC": "Fulham",
    "Brentford": "Brentford",
    "Nottingham Forest": "Nott'm Forest",
    "Everton FC": "Everton",
    "Crystal Palace": "Crystal Palace",
    "AFC Bournemouth": "Bournemouth",
    "Burnley": "Burnley",
    "Sheffield United": "Sheffield United",
    "Luton Town": "Luton",
}
ratings["Team"] = ratings["Team"].map(team_name_map)

# Stop early if any team could not be matched
if ratings["Team"].isna().any():
    raise ValueError("Some rating team names are missing from team_name_map")

rating_columns = ["Overall", "Attack", "Midfield", "Defence"]

# Add the ratings twice: once for the home team, once for the away team
home_ratings = ratings.rename(
    columns={"Team": "HomeTeam", **{c: f"Home_{c}" for c in rating_columns}}
)
away_ratings = ratings.rename(
    columns={"Team": "AwayTeam", **{c: f"Away_{c}" for c in rating_columns}}
)

combined = matches.merge(home_ratings, on="HomeTeam", how="left", validate="m:1")
combined = combined.merge(away_ratings, on="AwayTeam", how="left", validate="m:1")

# Check that every match got ratings for both teams
missing = combined.isna().sum().sum()
if missing > 0:
    raise ValueError(f"{missing} missing values after merging")

# Difference features: positive means the home team is stronger
for c in rating_columns:
    combined[f"Diff_{c}"] = combined[f"Home_{c}"] - combined[f"Away_{c}"]

output_path = data_folder / "matches_with_ratings.csv"
combined.to_csv(output_path, index=False)

print(f"Saved {len(combined)} matches to {output_path}")
print(combined.head())
