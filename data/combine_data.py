
from pathlib import Path

import pandas as pd


# --------------------------------------------------
# 1. Folders and configuration
# --------------------------------------------------

# Folder containing combine_data.py
project_folder = Path(__file__).resolve().parent

# Folders inside the same data directory
matches_folder = project_folder / "Seasons information"
ratings_folder = project_folder / "seasonal rating"

print("Matches folder:", matches_folder)
print("Ratings folder:", ratings_folder)
print("Matches folder exists:", matches_folder.exists())
print("Ratings folder exists:", ratings_folder.exists())



START_YEAR = 2006
END_YEAR = 2026

rating_columns = ["Overall", "Attack", "Midfield", "Defence"]


# --------------------------------------------------
# 2. Team name mapping
#    Complete Excel name -> Short CSV name
# --------------------------------------------------

team_name_map = {
    "Manchester City": "Man City",
    "Manchester United": "Man United",
    "Liverpool FC": "Liverpool",
    "Arsenal FC": "Arsenal",
    "Chelsea FC": "Chelsea",
    "Tottenham Hotspur": "Tottenham",
    "Newcastle United": "Newcastle",
    "Aston Villa": "Aston Villa",
    "West Ham United": "West Ham",
    "Brighton & Hove Albion": "Brighton",
    "Wolverhampton Wanderers": "Wolves",
    "Everton FC": "Everton",
    "Crystal Palace": "Crystal Palace",
    "AFC Bournemouth": "Bournemouth",
    "Fulham FC": "Fulham",
    "Brentford": "Brentford",
    "Nottingham Forest": "Nott'm Forest",
    "Burnley": "Burnley",
    "Sheffield United": "Sheffield United",
    "Luton Town": "Luton",

    "Bolton Wanderers": "Bolton",
    "Watford": "Watford",
    "Wigan Athletic": "Wigan",
    "Portsmouth": "Portsmouth",
    "Blackburn Rovers": "Blackburn",
    "Middlesbrough FC": "Middlesbrough",
    "Reading FC": "Reading",
    "Charlton Athletic": "Charlton",
    "Derby County": "Derby",
    "Sunderland AFC": "Sunderland",
    "Birmingham City": "Birmingham",
    "West Bromwich Albion": "West Brom",
    "Hull City": "Hull",
    "Stoke City": "Stoke",
    "Blackpool FC": "Blackpool",
    "Queens Park Rangers": "QPR",
    "Queens Park Rangers FC": "QPR",
    "Swansea City": "Swansea",
    "Norwich City": "Norwich",
    "Cardiff City": "Cardiff",
    "Southampton FC": "Southampton",
    "Leicester City": "Leicester",
    "Huddersfield Town": "Huddersfield",
    "Leeds United": "Leeds",
    "Coventry City": "Coventry",
    "Ipswich Town": "Ipswich",
}


# --------------------------------------------------
# 3. Team name normalization
# --------------------------------------------------

def normalize_team_name(name):
    name = " ".join(str(name).split())
    return team_name_map.get(name, name)


# --------------------------------------------------
# 4. Process all seasons
# --------------------------------------------------

all_seasons = []
missing_files = []
columns_to_keep = [
    "Div", "Date",
    "HomeTeam", "AwayTeam",
    "FTHG", "FTAG", "FTR",
    "HTHG", "HTAG", "HTR",
    "Referee",
    "HS", "AS", "HST", "AST",
    "HF", "AF", "HC", "AC",
    "HY", "AY", "HR", "AR"
]

for year in range(START_YEAR, END_YEAR + 1):

    next_year = year + 1
    season = f"{year}-{next_year}"

    csv_path = matches_folder / f"{season}.csv"
    excel_path = ratings_folder / f"{season}.xlsx"

    print(f"\nProcessing season: {season}")

    # Stop if a season is missing its match data or ratings.
    for source_path in (csv_path, excel_path):
        if not source_path.is_file():
            raise FileNotFoundError(
                f"Source file check failed for season {season}: "
                f"missing file: {source_path}"
            )

    # Load files
    matches = pd.read_csv(csv_path)
    # Keep the match columns used by the pipeline
    available_columns = [
        col for col in columns_to_keep
        if col in matches.columns
    ]

    matches = matches[available_columns].copy()

    # Reject missing or blank team names instead of dropping rows.
    for column in ("HomeTeam", "AwayTeam"):
        names = matches[column].astype("string")
        invalid = names.isna() | names.str.strip().eq("")

        if invalid.any():
            # Add 2 for the header and zero-based DataFrame index.
            csv_row = matches.index[invalid][0] + 2

            raise ValueError(
                f"Team name check failed in {csv_path.name}, "
                f"CSV row {csv_row}: {column} is missing or blank"
            )
    ratings = pd.read_excel(excel_path)

    # Clean column names and team names
    matches.columns = matches.columns.str.strip()
    ratings.columns = ratings.columns.str.strip()

    matches["HomeTeam"] = matches["HomeTeam"].astype(str).str.strip()
    matches["AwayTeam"] = matches["AwayTeam"].astype(str).str.strip()

    ratings["Team"] = ratings["Team"].astype(str).str.strip()

    # Check required columns
    required_rating_columns = ["Team"] + rating_columns

    missing_columns = [
        col for col in required_rating_columns
        if col not in ratings.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing columns in {season}.xlsx: {missing_columns}"
        )

    # Create matching keys
    matches["_HomeTeamKey"] = matches["HomeTeam"].apply(
        normalize_team_name
    )

    matches["_AwayTeamKey"] = matches["AwayTeam"].apply(
        normalize_team_name
    )

    ratings["TeamKey"] = ratings["Team"].apply(
        normalize_team_name
    )

    # Keep original complete names from Excel
    ratings["TeamFull"] = ratings["Team"]

    # Check for duplicate team names
    if ratings["TeamKey"].duplicated().any():
        duplicates = ratings.loc[
            ratings["TeamKey"].duplicated(keep=False), "Team"
        ].tolist()

        raise ValueError(
            f"Duplicate teams in {season}.xlsx: {duplicates}"
        )

    # Prepare home team ratings
    home_ratings = ratings[
        ["TeamKey", "TeamFull"] + rating_columns
    ].rename(
        columns={
            "TeamKey": "_HomeTeamKey",
            "TeamFull": "HomeTeamFull",
            **{
                col: f"Home_{col}"
                for col in rating_columns
            }
        }
    )

    # Prepare away team ratings
    away_ratings = ratings[
        ["TeamKey", "TeamFull"] + rating_columns
    ].rename(
        columns={
            "TeamKey": "_AwayTeamKey",
            "TeamFull": "AwayTeamFull",
            **{
                col: f"Away_{col}"
                for col in rating_columns
            }
        }
    )

    # Merge home team ratings
    combined = matches.merge(
        home_ratings,
        on="_HomeTeamKey",
        how="left",
        validate="m:1"
    )

    # Merge away team ratings
    combined = combined.merge(
        away_ratings,
        on="_AwayTeamKey",
        how="left",
        validate="m:1"
    )

    # Check unmatched teams
    missing_home = combined["HomeTeamFull"].isna()
    missing_away = combined["AwayTeamFull"].isna()

    if missing_home.any() or missing_away.any():

        unmatched_home = matches.loc[
            missing_home, "HomeTeam"
        ].unique().tolist()

        unmatched_away = matches.loc[
            missing_away, "AwayTeam"
        ].unique().tolist()

        raise ValueError(
            f"\nUnmatched teams in {season}:\n"
            f"Home teams: {unmatched_home}\n"
            f"Away teams: {unmatched_away}"
        )

    # Check missing rating values
    home_rating_columns = [f"Home_{c}" for c in rating_columns]
    away_rating_columns = [f"Away_{c}" for c in rating_columns]

    check_columns = home_rating_columns + away_rating_columns

    if combined[check_columns].isna().any().any():
        raise ValueError(
            f"Missing rating values in season {season}"
        )

    # Replace short CSV names with complete Excel names
    combined["HomeTeam"] = combined["HomeTeamFull"]
    combined["AwayTeam"] = combined["AwayTeamFull"]

    # Remove temporary columns
    combined = combined.drop(
        columns=[
            "_HomeTeamKey",
            "_AwayTeamKey",
            "HomeTeamFull",
            "AwayTeamFull"
        ]
    )

    # Calculate rating differences
    for col in rating_columns:
        combined[f"Diff_{col}"] = (
            combined[f"Home_{col}"] -
            combined[f"Away_{col}"]
        )

    # Add season information
    combined["Season"] = season

    all_seasons.append(combined)

    print(f"Successfully processed {season}: {len(combined)} matches")


# --------------------------------------------------
# 5. Combine all seasons
# --------------------------------------------------

if not all_seasons:
    raise ValueError("No seasons were successfully processed.")

final_data = pd.concat(
    all_seasons,
    ignore_index=True
)
output_path = project_folder / "matches_with_ratings_all_seasons.csv"
# Save combined dataset
final_data.to_csv(output_path, index=False)


# --------------------------------------------------
# 6. Print summary
# --------------------------------------------------

print("\n" + "=" * 50)
print("DATA COMBINATION COMPLETED")
print("=" * 50)

print(f"Total seasons: {len(all_seasons)}")
print(f"Total matches: {len(final_data)}")
print(f"Total columns: {len(final_data.columns)}")

print(f"\nSaved to: {output_path}")

if missing_files:
    print("\nMissing files:")
    for file in missing_files:
        print(file)

print("\nMatches per season:")
print(final_data.groupby("Season").size())

print("\nFinal dataset preview:")
print(final_data.head())
