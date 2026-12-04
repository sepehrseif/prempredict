from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt

# --------------------------------------------------
# Folder settings
# --------------------------------------------------
# This script is expected to be saved in the "data" folder,
# next to the "Seasonal rating" folder.
project_folder = Path(__file__).resolve().parent
ratings_folder = project_folder / "Seasonal rating"
output_folder = project_folder / "rating_graphs"
output_folder.mkdir(exist_ok=True)

START_YEAR = 2006
END_YEAR = 2026

rating_columns = ["Overall", "Attack", "Midfield", "Defence"]

# --------------------------------------------------
# Outlier detection using the IQR method
# --------------------------------------------------
def find_iqr_outliers(df, columns):
    outliers = []

    for column in columns:
        values = pd.to_numeric(df[column], errors="coerce").dropna()

        if values.empty:
            continue

        q1 = values.quantile(0.25)
        q3 = values.quantile(0.75)
        iqr = q3 - q1

        lower_bound = q1 - 1.5 * iqr
        upper_bound = q3 + 1.5 * iqr

        flagged = df[
            pd.to_numeric(df[column], errors="coerce").lt(lower_bound)
            | pd.to_numeric(df[column], errors="coerce").gt(upper_bound)
        ]

        for _, row in flagged.iterrows():
            outliers.append({
                "Team": row["Team"],
                "Rating": column,
                "Value": row[column],
                "Lower bound": round(lower_bound, 2),
                "Upper bound": round(upper_bound, 2),
            })

    return outliers


# --------------------------------------------------
# Process all seasons
# --------------------------------------------------
all_outliers = []
processed_seasons = []

for year in range(START_YEAR, END_YEAR + 1):
    season = f"{year}-{year + 1}"
    excel_path = ratings_folder / f"{season}.xlsx"

    print(f"\nProcessing season: {season}")

    if not excel_path.exists():
        print(f"Excel file not found: {excel_path}")
        continue

    try:
        ratings = pd.read_excel(excel_path)
    except Exception as error:
        print(f"Could not read {excel_path.name}: {error}")
        continue

    # Clean column names in case the Excel file has extra spaces
    ratings.columns = ratings.columns.astype(str).str.strip()

    required_columns = ["Team"] + rating_columns
    missing_columns = [
        column for column in required_columns
        if column not in ratings.columns
    ]

    if missing_columns:
        print(f"Missing columns in {season}: {missing_columns}")
        print(f"Available columns: {ratings.columns.tolist()}")
        continue

    ratings = ratings[required_columns].copy()
    ratings["Team"] = ratings["Team"].astype(str).str.strip()

    for column in rating_columns:
        ratings[column] = pd.to_numeric(ratings[column], errors="coerce")

    # Remove rows without a team name or any rating
    ratings = ratings.dropna(subset=["Team"])
    ratings = ratings[ratings["Team"] != ""]
    ratings = ratings.dropna(subset=rating_columns, how="all")

    if ratings.empty:
        print(f"No valid rating data in {season}")
        continue

    # Sort teams alphabetically for easier comparison
    ratings = ratings.sort_values("Team")

    # --------------------------------------------------
    # Create one graph for this season
    # --------------------------------------------------
    fig, ax = plt.subplots(figsize=(max(14, len(ratings) * 0.65), 7))

    for column in rating_columns:
        ax.plot(
            ratings["Team"],
            ratings[column],
            marker="o",
            linewidth=1.8,
            markersize=5,
            label=column
        )

    ax.set_title(f"Team Ratings — {season}", fontsize=16)
    ax.set_xlabel("Team", fontsize=11)
    ax.set_ylabel("Rating", fontsize=11)
    ax.set_ylim(0, 100)
    ax.grid(True, axis="y", linestyle="--", alpha=0.5)
    ax.legend(title="Rating category")
    plt.xticks(rotation=60, ha="right")
    plt.tight_layout()

    graph_path = output_folder / f"{season}_ratings.jpg"
    fig.savefig(graph_path, dpi=200, bbox_inches="tight")
    plt.close(fig)

    print(f"Graph saved: {graph_path}")
    print(f"Teams plotted: {len(ratings)}")

    # --------------------------------------------------
    # Detect and collect potential outliers
    # --------------------------------------------------
    season_outliers = find_iqr_outliers(ratings, rating_columns)

    for item in season_outliers:
        item["Season"] = season
        all_outliers.append(item)

    if season_outliers:
        print(f"Potential outliers found: {len(season_outliers)}")
        for item in season_outliers:
            print(
                f"  {item['Team']} - {item['Rating']}: {item['Value']} "
                f"(IQR range: {item['Lower bound']} to {item['Upper bound']})"
            )
    else:
        print("No IQR outliers found.")

    processed_seasons.append(season)


# --------------------------------------------------
# Save outlier report
# --------------------------------------------------
if all_outliers:
    outlier_df = pd.DataFrame(all_outliers)
    outlier_path = output_folder / "potential_rating_outliers.csv"
    outlier_df.to_csv(outlier_path, index=False)
    print(f"\nOutlier report saved: {outlier_path}")
else:
    print("\nNo potential IQR outliers were found in the processed seasons.")

print("\nFinished.")
print(f"Seasons processed: {len(processed_seasons)}")
print(f"Graphs folder: {output_folder}")
