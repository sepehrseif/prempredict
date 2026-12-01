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




def import_matches():
    # Build in memory first to protect the saved database from invalid input.
    with sqlite3.connect(":memory:") as connection:
        connection.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))

        # Get the schema columns, excluding the generated ID.
        columns = [
            column[1]
            for column in connection.execute("PRAGMA table_info(matches)")
            if column[1] != "id"
        ]

        # Quote names because AS is an SQL keyword.
        column_names = ", ".join(f'"{column}"' for column in columns)
        placeholders = ", ".join("?" for _ in columns)
        insert_sql = (
            f"INSERT INTO matches ({column_names}) "
            f"VALUES ({placeholders})"
        )

        with CSV_PATH.open(encoding="utf-8-sig", newline="") as csv_file:
            reader = csv.DictReader(csv_file)

            if reader.fieldnames != columns:
                raise ValueError("CSV columns do not match the database schema")

            count = 0
            for line_number, row in enumerate(reader, start=2):
                try:
                    if None in row or any(
                        value is None for value in row.values()
                    ):
                        raise ValueError("Incorrect number of CSV fields")

                    match = convert_match(row)
                    values = [match[column] for column in columns]
                    connection.execute(insert_sql, values)

                except (ValueError, TypeError, sqlite3.IntegrityError) as error:
                    raise ValueError(
                        f"CSV line {line_number}: {error}"
                    ) from error

                count += 1

        if count == 0:
            raise ValueError("CSV contains no matches")

        connection.commit()

        # Save the database only after every row passes.
        with sqlite3.connect(DATABASE_PATH) as destination:
            connection.backup(destination)

    print(f"Imported {count} matches into {DATABASE_PATH.name}")


# Run only when this script is executed directly.
if __name__ == "__main__":
    import_matches()

