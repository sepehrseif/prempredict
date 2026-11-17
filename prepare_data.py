from pathlib import Path

import pandas as pd

# Set the input and output file paths
project_folder = Path(__file__).resolve().parent
source = project_folder / "data" / "raw" / "2023-2024.csv"
destination = project_folder / "data" / "initial_matches.csv"

# Load the dataset
original = pd.read_csv(source)

# Keep the columns we need
columns = ["Date", "HomeTeam", "AwayTeam", "FTR"]
matches = original[columns].copy()

# Remove extra spaces
for column in columns:
    matches[column] = matches[column].str.strip()

# Check for missing values
if matches.isna().any().any() or matches.eq("").any().any():
    raise ValueError("Missing values found.")

# Convert the date column
matches["Date"] = pd.to_datetime(
    matches["Date"],
    format="%d/%m/%Y",
    errors="raise",
)

# Only H, D and A are valid results
if not matches["FTR"].isin(["H", "D", "A"]).all():
    raise ValueError("Invalid result found. Expected H, D, or A.")

# Check if any match appears twice
if matches.duplicated(["Date", "HomeTeam", "AwayTeam"]).any():
    raise ValueError("Duplicate matches found.")

# Put the oldest matches first
matches = matches.sort_values("Date", kind="stable")

# Save the data in a new CSV
matches.to_csv(
    destination,
    index=False,
    date_format="%Y-%m-%d",
)

print(f"Original matches: {len(original)}")
print(f"Prepared matches: {len(matches)}")
print("Data checks passed.")
print("Saved: data/initial_matches.csv")