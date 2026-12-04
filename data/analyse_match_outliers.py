
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt

# Folder settings
project_folder = Path(__file__).resolve().parent
matches_folder = project_folder / "Seasons information"
output_folder = project_folder / "match_outlier_graphs"
output_folder.mkdir(exist_ok=True)

START_YEAR = 2006
END_YEAR = 2026

# Statistics to analyse
groups = {
    "Goals": ["FTHG", "FTAG", "TotalGoals"],
    "Shots": ["HS", "AS"],
    "Shots on target": ["HST", "AST"],
    "Fouls": ["HF", "AF"],
    "Corners": ["HC", "AC"],
    "Yellow cards": ["HY", "AY"],
    "Red cards": ["HR", "AR"]
}

iqr_columns = [
    "FTHG", "FTAG", "TotalGoals",
    "HS", "AS", "HST", "AST",
    "HF", "AF", "HC", "AC", "HY", "AY"
]

all_outliers = []

for year in range(START_YEAR, END_YEAR + 1):

    season = f"{year}-{year + 1}"
    csv_path = matches_folder / f"{season}.csv"

    print(f"\nProcessing {season}")

    if not csv_path.exists():
        print("File not found. Skipping.")
        continue

    matches = pd.read_csv(csv_path)
    matches.columns = matches.columns.astype(str).str.strip()

    matches = matches.dropna(
        subset=["HomeTeam", "AwayTeam"]
    ).copy()

    # Convert statistics to numeric
    for col in set(iqr_columns + ["HR", "AR"]):
        if col in matches.columns:
            matches[col] = pd.to_numeric(
                matches[col], errors="coerce"
            )

    # Calculate total goals
    if "FTHG" in matches.columns and "FTAG" in matches.columns:
        matches["TotalGoals"] = matches["FTHG"] + matches["FTAG"]

    # Create graph
    fig, axes = plt.subplots(4, 2, figsize=(15, 17))
    axes = axes.flatten()

    for ax, (group, columns) in zip(axes, groups.items()):

        available = [
            col for col in columns
            if col in matches.columns
            and matches[col].notna().any()
        ]

        if not available:
            ax.set_title(f"{group} - No data")
            ax.axis("off")
            continue

        data = [matches[col].dropna() for col in available]

        ax.boxplot(data, tick_labels=available, showmeans=True)
        ax.set_title(group)
        ax.set_ylabel("Value")
        ax.grid(axis="y", linestyle="--", alpha=0.4)

    # Total goals histogram
    ax = axes[-1]

    if "TotalGoals" in matches.columns:
        ax.hist(
            matches["TotalGoals"].dropna(),
            bins=range(0, 12),
            edgecolor="black"
        )
        ax.set_title("Total goals per match")
        ax.set_xlabel("Goals")
        ax.set_ylabel("Number of matches")
        ax.grid(axis="y", alpha=0.4)

    fig.suptitle(f"Match Statistics - {season}", fontsize=16)
    fig.tight_layout()

    graph_path = output_folder / f"{season}_statistics.jpg"

    fig.savefig(
        graph_path,
        dpi=150,
        bbox_inches="tight",
        pil_kwargs={"quality": 85, "optimize": True}
    )

    plt.close(fig)

    # IQR outlier detection
    for col in iqr_columns:

        if col not in matches.columns:
            continue

        values = matches[col].dropna()

        if len(values) < 4:
            continue

        q1 = values.quantile(0.25)
        q3 = values.quantile(0.75)
        iqr = q3 - q1

        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr

        flagged = matches[
            matches[col].notna()
            & (
                (matches[col] < lower)
                | (matches[col] > upper)
            )
        ]

        for _, row in flagged.iterrows():
            all_outliers.append({
                "Season": season,
                "Date": row.get("Date", ""),
                "HomeTeam": row["HomeTeam"],
                "AwayTeam": row["AwayTeam"],
                "Statistic": col,
                "Value": row[col],
                "Lower bound": round(lower, 2),
                "Upper bound": round(upper, 2)
            })

    print(f"Matches: {len(matches)}")
    print(f"Graph saved: {graph_path}")

# Save outlier report
if all_outliers:
    report = pd.DataFrame(all_outliers)

    report.to_csv(
        output_folder / "potential_match_outliers.csv",
        index=False
    )

    print("\nOutlier report saved.")

print("\nAll seasons completed.")
