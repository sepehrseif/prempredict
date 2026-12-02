"""Static fixtures for the dashboard preview."""

VERSIONS = [
    {"id": "v2.2", "start": "Aug 2018", "end": "Oct 2026", "trees": 400,
     "depth": 7, "accuracy": "59.4%", "loss": "0.91", "status": "Candidate"},
    {"id": "v2.1", "start": "Aug 2018", "end": "May 2026", "trees": 300,
     "depth": 6, "accuracy": "58.1%", "loss": "0.94", "status": "Active"},
    {"id": "v2.0", "start": "Aug 2018", "end": "May 2025", "trees": 200,
     "depth": 6, "accuracy": "56.7%", "loss": "0.98", "status": "Previous"},
]

PREDICTIONS = [
    {
        "date": "2026-11-28", "home": "Arsenal", "away": "Brighton", "version": "v2.1",
        "home_win": 54, "draw": 25, "away_win": 21, "home_xg": "1.82", "away_xg": "1.07",
    },
    {
        "date": "2026-11-21", "home": "Everton", "away": "Fulham", "version": "v2.1",
        "home_win": 36, "draw": 31, "away_win": 33, "home_xg": "1.27", "away_xg": "1.20",
    },
    {
        "date": "2026-04-18", "home": "Chelsea", "away": "Liverpool", "version": "v2.0",
        "home_win": 30, "draw": 26, "away_win": 44, "home_xg": "1.35", "away_xg": "1.66",
    },
]
