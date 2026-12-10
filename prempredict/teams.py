"""Premier League teams for the match prediction screen.

The team list comes from the season rating file the prediction model reads,
so the screen only offers teams the model can predict.
"""
from dataclasses import dataclass
from functools import lru_cache

import pandas as pd
from django.conf import settings

CURRENT_SEASON = "2026-2027"
RATINGS_DIR = settings.BASE_DIR / "data" / "seasonal rating"

# Short name, three-letter code, crest colours and crest pattern for each team.
# Keys are the exact team names in the rating files.
TEAM_STYLES = {
    "AFC Bournemouth": ("Bournemouth", "BOU", "#da291c", "#111111", "stripes"),
    "Arsenal FC": ("Arsenal", "ARS", "#ef0107", "#ffffff", "sash"),
    "Aston Villa": ("Aston Villa", "AVL", "#670e36", "#95bfe5", "halves"),
    "Brentford": ("Brentford", "BRE", "#e30613", "#ffffff", "stripes"),
    "Brighton & Hove Albion": ("Brighton", "BHA", "#0057b8", "#ffffff", "stripes"),
    "Chelsea FC": ("Chelsea", "CHE", "#034694", "#ffffff", "solid"),
    "Coventry City": ("Coventry", "COV", "#59cbe8", "#ffffff", "sash"),
    "Crystal Palace": ("Crystal Palace", "CRY", "#1b458f", "#c4122e", "halves"),
    "Everton FC": ("Everton", "EVE", "#003399", "#ffffff", "solid"),
    "Fulham FC": ("Fulham", "FUL", "#f2f2f2", "#111111", "solid"),
    "Hull City": ("Hull City", "HUL", "#f5a12d", "#111111", "stripes"),
    "Ipswich Town": ("Ipswich", "IPS", "#3a64a3", "#ffffff", "solid"),
    "Leeds United": ("Leeds", "LEE", "#f2f2f2", "#1d428a", "sash"),
    "Liverpool FC": ("Liverpool", "LIV", "#c8102e", "#00b2a9", "solid"),
    "Manchester City": ("Man City", "MCI", "#6cabdd", "#1c2c5b", "solid"),
    "Manchester United": ("Man United", "MUN", "#da291c", "#fbe122", "solid"),
    "Newcastle United": ("Newcastle", "NEW", "#241f20", "#ffffff", "stripes"),
    "Nottingham Forest": ("Nott'm Forest", "NFO", "#dd0000", "#ffffff", "sash"),
    "Sunderland AFC": ("Sunderland", "SUN", "#eb172b", "#ffffff", "stripes"),
    "Tottenham Hotspur": ("Tottenham", "TOT", "#f2f2f2", "#132257", "halves"),
}
# Crest images in static/prempredict/crests/<file>.png. A team without one gets a drawn badge.
CREST_FILES = {
    "AFC Bournemouth": "bournemouth", "Arsenal FC": "arsenal", "Aston Villa": "aston-villa",
    "Brentford": "brentford", "Brighton & Hove Albion": "brighton", "Chelsea FC": "chelsea",
    "Coventry City": "coventry", "Crystal Palace": "crystal-palace", "Everton FC": "everton",
    "Fulham FC": "fulham", "Hull City": "hull", "Ipswich Town": "ipswich", "Leeds United": "leeds",
    "Liverpool FC": "liverpool", "Manchester City": "man-city", "Manchester United": "man-united",
    "Newcastle United": "newcastle", "Nottingham Forest": "nottingham-forest",
    "Sunderland AFC": "sunderland", "Tottenham Hotspur": "tottenham",
}
CRESTS_DIR = settings.BASE_DIR / "static" / "prempredict" / "crests"

# Used for a team that joins the league before it has a style above.
FALLBACK_COLOURS = ("#3b4a45", "#c4f66a", "solid")

# Rating bars span this range so the small gaps between teams stay visible.
BAR_FLOOR, BAR_CEILING = 65, 90


@dataclass(frozen=True)
class Team:
    name: str
    short_name: str
    code: str
    primary: str
    secondary: str
    pattern: str
    overall: float
    attack: float
    midfield: float
    defence: float
    crest: str | None = None  # static path of the crest image

    @property
    def stats(self):
        """Label, full name, rating and bar length (0-1) for the team card."""
        return [
            (label, title, value, bar_length(value))
            for label, title, value in [
                ("ATT", "Attack", self.attack),
                ("MID", "Midfield", self.midfield),
                ("DEF", "Defence", self.defence),
            ]
        ]

    def as_card(self):
        return {"name": self.name, "short_name": self.short_name, "overall": self.overall,
                "colour": self.primary,
                "stats": [[value, length] for _, _, value, length in self.stats]}


def bar_length(value):
    return round(min(max((value - BAR_FLOOR) / (BAR_CEILING - BAR_FLOOR), 0.04), 1), 3)


def crest_path(name):
    file = CREST_FILES.get(name)
    if file and (CRESTS_DIR / f"{file}.png").exists():
        return f"prempredict/crests/{file}.png"
    return None


def team_style(name):
    if name in TEAM_STYLES:
        return TEAM_STYLES[name]
    code = "".join(word[0] for word in name.split() if word[0].isalpha())[:3].upper()
    if len(code) < 3:
        code = name.replace(" ", "")[:3].upper()
    return (name, code, *FALLBACK_COLOURS)


@lru_cache
def load_teams(season=CURRENT_SEASON):
    """Teams of one season, sorted by short name, with their ratings."""
    ratings = pd.read_excel(RATINGS_DIR / f"{season}.xlsx")
    teams = [
        Team(row.Team, *team_style(row.Team),
             overall=float(row.Overall), attack=float(row.Attack),
             midfield=float(row.Midfield), defence=float(row.Defence),
             crest=crest_path(row.Team))
        for row in ratings.itertuples(index=False)
    ]
    return tuple(sorted(teams, key=lambda team: team.short_name))
