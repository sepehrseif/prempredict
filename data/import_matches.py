import csv
import sqlite3
from datetime import datetime
from pathlib import Path

# Locate input files and the database beside this script.
DATA_DIR = Path(__file__).resolve().parent
CSV_PATH = DATA_DIR / "matches_with_ratings_all_seasons.csv"
SCHEMA_PATH = DATA_DIR / "schema.sql"
DATABASE_PATH = DATA_DIR / "matches.sqlite3"


def convert_match(row):
    # Remove extra spaces and turn empty fields into None.
    match = {
        column: value.strip() if value and value.strip() else None
        for column, value in row.items()
    }

    # Convert source dates to YYYY-MM-DD.
    for date_format in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            match["Date"] = datetime.strptime(
                match["Date"], date_format
            ).strftime("%Y-%m-%d")
            break
        except ValueError:
            continue
    else:
        raise ValueError(f"Invalid match date: {match['Date']}")

    # Convert match statistics to whole numbers.
    integer_columns = [
        "FTHG", "FTAG", "HTHG", "HTAG",
        "HS", "AS", "HST", "AST", "HF", "AF",
        "HC", "AC", "HY", "AY", "HR", "AR",
    ]

    for column in integer_columns:
        if match[column] is not None:
            number = float(match[column])
            if not number.is_integer():
                raise ValueError(f"{column} must be a whole number")
            match[column] = int(number)

    # Convert ratings and differences to decimal numbers.
    for column in match:
        if column.startswith(("Home_", "Away_", "Diff_")):
            if match[column] is not None:
                match[column] = float(match[column])

    return match