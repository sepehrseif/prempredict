"""Chance of winning the league, finishing top 4 and being relegated.

Idea: the Poisson model gives, for every remaining fixture, the probability of every
scoreline (0-0, 1-0, 1-1, ...). We play the rest of the season thousands of times by
drawing a scoreline for every fixture, add the points / goals to the current table,
rank the teams and count how often each team finishes 1st, top 4 and bottom 3.

Put these two files in the data folder:
    data/premier-league-fixtures.xlsx       (all 380 fixtures, Score filled in once played)
    data/premier-league-standings-2026.csv  (only used to check the table, see below)

Examples:
    python simulate_season.py
    python simulate_season.py --sims 50000 --season 2026-2027

The current table is built from the PLAYED results in the fixtures file, so it is always
as up to date as that file. The standings CSV is only compared with it (a warning is
printed if it is older, e.g. fewer games played).
"""
import argparse
import re
import sys

import joblib
import numpy as np
import pandas as pd

RELEGATION_SPOTS = 3
TOP_N = 4


def _project():
    """Import the project modules (works as a package and when run directly)."""
    try:
        from . import features, poisson_tools
    except ImportError:
        import features
        import poisson_tools
    return features, poisson_tools


# ---------------------------------------------------------------- reading the files
def read_fixtures(path):
    """Fixture list with columns Date, Home, Away, HomeGoals, AwayGoals, Played."""
    raw = pd.read_excel(path, header=None, dtype=str)
    header = raw.index[raw.iloc[:, 0].str.strip().eq("Date")]
    if len(header) == 0:
        raise ValueError(f"No header row (a row starting with 'Date') found in {path}")
    start = header[0]
    df = raw.iloc[start + 1:].copy()
    df.columns = [str(c).strip() for c in raw.iloc[start]]
    missing = [c for c in ("Home", "Away", "Score") if c not in df.columns]
    if missing:
        raise ValueError(f"Columns missing in {path}: {missing}")
    df = df.dropna(subset=["Home", "Away"])  # drops the empty / footer rows
    score = df["Score"].astype("string").str.extract(r"^\s*(\d+)\s*[-\u2013:]\s*(\d+)\s*$")
    df["HomeGoals"] = pd.to_numeric(score[0])
    df["AwayGoals"] = pd.to_numeric(score[1])
    df["Played"] = df["HomeGoals"].notna()
    return df[["Date", "Home", "Away", "HomeGoals", "AwayGoals", "Played"]].reset_index(drop=True)


def current_table(fixtures, teams):
    """Points, goals and games played from the played fixtures (names already resolved)."""
    table = pd.DataFrame(0, index=sorted(teams), columns=["gp", "pts", "gf", "ga"])
    for r in fixtures[fixtures["Played"]].itertuples():
        hg, ag = int(r.HomeGoals), int(r.AwayGoals)
        for team, gf, ga in ((r.Home, hg, ag), (r.Away, ag, hg)):
            table.loc[team, "gp"] += 1
            table.loc[team, "pts"] += 3 if gf > ga else 1 if gf == ga else 0
            table.loc[team, "gf"] += gf
            table.loc[team, "ga"] += ga
    table["gd"] = table["gf"] - table["ga"]
    return table


def check_standings(path, table, resolve):
    """Compare the standings CSV with the table built from the fixtures."""
    messages = []
    try:
        standings = pd.read_csv(path)
        standings["team_name"] = standings["name"].map(resolve)
        standings = standings.set_index("team_name")
    except (FileNotFoundError, ValueError, KeyError) as error:
        return [f"Standings file not checked ({error})"]
    for team in table.index:
        if team not in standings.index:
            continue
        if standings.loc[team, "gp"] != table.loc[team, "gp"] or standings.loc[team, "pts"] != table.loc[team, "pts"]:
            messages.append(
                f"{team}: standings file {int(standings.loc[team, 'gp'])} games / {int(standings.loc[team, 'pts'])} pts, "
                f"fixtures file {int(table.loc[team, 'gp'])} games / {int(table.loc[team, 'pts'])} pts"
            )
    if messages:
        messages.insert(0, "The standings file differs from the played results in the fixtures file "
                           "(it is probably older). The fixtures file is used.")
    return messages


# ---------------------------------------------------------------- predictions
def predict_grids(fixtures, season, resolve_home_away):
    """Poisson scoreline table for every remaining fixture: array (n, G, G)."""
    features, poisson_tools = _project()
    if not poisson_tools.POISSON_MODEL_PATH.exists():
        raise FileNotFoundError(f"Missing {poisson_tools.POISSON_MODEL_PATH.name} - run train_poisson_model.py first")
    model = joblib.load(poisson_tools.POISSON_MODEL_PATH)

    ratings = features.load_season_ratings(season)
    data, final_elo = features.build_features(features.DATA_PATH, verbose=False)
    elo, form = features.team_state(data, final_elo, season)
    rows = [features.fixture_features(h, a, ratings, elo, form) for h, a in resolve_home_away]
    X = pd.concat(rows, ignore_index=True)
    return model.predict_grid(X), data


# ---------------------------------------------------------------- simulation
def simulate(table, remaining, grids, sims=10000, seed=0):
    """Play the remaining fixtures `sims` times; return one row per team."""
    teams = list(table.index)
    n, F, G = len(teams), len(remaining), grids.shape[1]
    position = {t: i for i, t in enumerate(teams)}
    home = remaining["Home"].map(position).to_numpy()
    away = remaining["Away"].map(position).to_numpy()
    rng = np.random.default_rng(seed)

    # draw one scoreline per fixture and simulation from its probability table
    cdf = np.cumsum(grids.reshape(F, -1), axis=1)
    cdf /= cdf[:, -1:]
    u = rng.random((sims, F))
    cell = np.empty((sims, F), dtype=np.int64)
    for f in range(F):
        cell[:, f] = np.minimum(np.searchsorted(cdf[f], u[:, f]), G * G - 1)
    hg, ag = cell // G, cell % G

    to_home, to_away = np.eye(n)[home], np.eye(n)[away]  # fixture -> team
    home_pts = 3 * (hg > ag) + (hg == ag)
    away_pts = 3 * (ag > hg) + (hg == ag)
    pts = table["pts"].to_numpy() + home_pts @ to_home + away_pts @ to_away
    gf = table["gf"].to_numpy() + hg @ to_home + ag @ to_away
    ga = table["ga"].to_numpy() + ag @ to_home + hg @ to_away

    # league order: points, goal difference, goals scored, (random if still level)
    key = pts * 1e6 + (gf - ga + 1000) * 1e3 + gf + rng.random((sims, n)) * 0.5
    rank = (-key).argsort(axis=1).argsort(axis=1) + 1  # 1 = champion

    result = pd.DataFrame({
        "Played": table["gp"].to_numpy(),
        "Pts": table["pts"].to_numpy(),
        "Exp_Pts": pts.mean(axis=0).round(1),
        "Avg_Pos": rank.mean(axis=0).round(1),
        "Title": (rank == 1).mean(axis=0),
        f"Top{TOP_N}": (rank <= TOP_N).mean(axis=0),
        "Relegated": (rank > n - RELEGATION_SPOTS).mean(axis=0),
    }, index=teams)
    result.index.name = "Team"
    return result.sort_values(["Title", "Exp_Pts"], ascending=False)


# ---------------------------------------------------------------- run_season_simulation
def run_season_simulation(
    season=None,
    sims=10000,
    seed=0,
    fixtures_path=None,
    standings_path=None,
):
    """
    Run a season simulation and return the complete league table.

    This function is used by the Django API.
    It does not print anything to the terminal.
    """
    features, _ = _project()

    season = season or features.DEFAULT_SEASON

    fixtures_path = (
        fixtures_path
        or features.DATA_FOLDER / "premier-league-fixtures.xlsx"
    )

    standings_path = (
        standings_path
        or features.DATA_FOLDER / "premier-league-standings-2026.csv"
    )

    ratings = features.load_season_ratings(season)

    def resolve(name):
        return features.resolve_team(name, ratings.index, season)

    # Read and resolve fixtures.
    fixtures = read_fixtures(fixtures_path)

    fixtures["Home"] = fixtures["Home"].map(resolve)
    fixtures["Away"] = fixtures["Away"].map(resolve)

    teams = set(fixtures["Home"]) | set(fixtures["Away"])

    # Build the current table from played fixtures.
    table = current_table(fixtures, teams)

    remaining = fixtures[
        ~fixtures["Played"]
    ].reset_index(drop=True)

    if remaining.empty:
        raise ValueError("No remaining fixtures: the season is finished.")

    # Check the standings CSV.
    warnings = check_standings(
        standings_path,
        table,
        resolve,
    )

    # Predict scoreline probabilities for remaining fixtures.
    grids, data = predict_grids(
        remaining,
        season,
        list(zip(remaining["Home"], remaining["Away"])),
    )

    in_data = int((data["Season"] == season).sum())
    played = int(fixtures["Played"].sum())

    if in_data != played:
        warnings.append(
            f"The match data file has {in_data} matches of {season} "
            f"but the fixtures file has {played} played. "
            "Elo and form come from the data file - update it "
            "for the best predictions."
        )

    # Simulate the remaining season.
    result = simulate(
        table,
        remaining,
        grids,
        sims=sims,
        seed=seed,
    )

    metadata = {
        "season": season,
        "simulations": sims,
        "played_fixtures": played,
        "remaining_fixtures": len(remaining),
        "warnings": warnings,
    }

    return result, metadata

# ---------------------------------------------------------------- main
def main():
    features, _ = _project()
    parser = argparse.ArgumentParser(description="Simulate the rest of the season")
    parser.add_argument("--season", default=features.DEFAULT_SEASON)
    parser.add_argument("--sims", type=int, default=10000, help="number of simulated seasons")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--fixtures", default=str(features.DATA_FOLDER / "premier-league-fixtures.xlsx"))
    parser.add_argument("--standings", default=str(features.DATA_FOLDER / "premier-league-standings-2026.csv"))
    args = parser.parse_args()

    try:
        ratings = features.load_season_ratings(args.season)
        resolve = lambda name: features.resolve_team(name, ratings.index, args.season)  # noqa: E731

        fixtures = read_fixtures(args.fixtures)
        fixtures["Home"] = fixtures["Home"].map(resolve)
        fixtures["Away"] = fixtures["Away"].map(resolve)
        teams = set(fixtures["Home"]) | set(fixtures["Away"])
        table = current_table(fixtures, teams)
        remaining = fixtures[~fixtures["Played"]].reset_index(drop=True)
        if remaining.empty:
            sys.exit("No remaining fixtures: the season is finished.")

        for message in check_standings(args.standings, table, resolve):
            print(f"Note: {message}")

        grids, data = predict_grids(remaining, args.season, list(zip(remaining["Home"], remaining["Away"])))
        in_data = int((data["Season"] == args.season).sum())
        played = int(fixtures["Played"].sum())
        if in_data != played:
            print(f"Note: the match data file has {in_data} matches of {args.season} but the fixtures file has "
                  f"{played} played. Elo and form come from the data file - update it for the best predictions.")
    except (ValueError, FileNotFoundError) as error:
        sys.exit(f"Error: {error}")

    result = simulate(table, remaining, grids, args.sims, args.seed)
    out_path = features.DATA_FOLDER / "season_simulation.csv"
    result.to_csv(out_path)

    print(f"\n{args.season}: {len(remaining)} fixtures left, {args.sims:,} simulated seasons\n")
    shown = result.copy()
    for col in ("Title", f"Top{TOP_N}", "Relegated"):
        shown[col] = (shown[col] * 100).map("{:.1f}%".format)
    print(shown.to_string())
    print(f"\nSaved to {out_path}")


if __name__ == "__main__":
    main()
