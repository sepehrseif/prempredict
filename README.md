# group07



## Getting started

To make it easy for you to get started with GitLab, here's a list of recommended next steps.

Already a pro? Just edit this README.md and make it your own. Want to make it easy? [Use the template at the bottom](#editing-this-readme)!

## Add your files

* [Create](https://docs.gitlab.com/user/project/repository/web_editor/#create-a-file) or [upload](https://docs.gitlab.com/user/project/repository/web_editor/#upload-a-file) files
* [Add files using the command line](https://docs.gitlab.com/topics/git/add_files/#add-files-to-a-git-repository) or push an existing Git repository with the following command:

```
cd existing_repo
git remote add origin https://git.chalmers.se/courses/dit826/2026/group07.git
git branch -M main
git push -uf origin main
```

## Integrate with your tools

* [Set up project integrations](https://git.chalmers.se/courses/dit826/2026/group07/-/settings/integrations)

## Collaborate with your team

* [Invite team members and collaborators](https://docs.gitlab.com/user/project/members/)
* [Create a new merge request](https://docs.gitlab.com/user/project/merge_requests/creating_merge_requests/)
* [Automatically close issues from merge requests](https://docs.gitlab.com/user/project/issues/managing_issues/#closing-issues-automatically)
* [Enable merge request approvals](https://docs.gitlab.com/user/project/merge_requests/approvals/)
* [Set auto-merge](https://docs.gitlab.com/user/project/merge_requests/auto_merge/)

## Test and Deploy

Use the built-in continuous integration in GitLab.

* [Get started with GitLab CI/CD](https://docs.gitlab.com/ci/quick_start/)
* [Analyze your code for known vulnerabilities with Static Application Security Testing (SAST)](https://docs.gitlab.com/user/application_security/sast/)
* [Deploy to Kubernetes, Amazon EC2, or Amazon ECS using Auto Deploy](https://docs.gitlab.com/topics/autodevops/requirements/)
* [Use pull-based deployments for improved Kubernetes management](https://docs.gitlab.com/user/clusters/agent/)
* [Set up protected environments](https://docs.gitlab.com/ci/environments/protected_environments/)

***

# Editing this README

When you're ready to make this README your own, just edit this file and use the handy template below (or feel free to structure it however you want - this is just a starting point!). Thanks to [makeareadme.com](https://www.makeareadme.com/) for this template.

## Suggestions for a good README

Every project is different, so consider which of these sections apply to yours. The sections used in the template are suggestions for most open source projects. Also keep in mind that while a README can be too long and detailed, too long is better than too short. If you think your README is too long, consider utilizing another form of documentation rather than cutting out information.

## Name
PremPredict


## Historical match database

We store match results and team ratings in SQLite. The database is
generated from our source files, so it does not need to be committed to Git.

### Data files

- `data/Seasons information/` — Premier League match CSVs.
- `data/seasonal rating/` — Excel files containing team ratings.
- `data/combine_data.py` — matches team names and combines results with ratings.
- `data/schema.sql` — defines the database columns and rules.

The combined data covers 2006-2007 to 2026-2027 and currently contains
7,700 matches. The 2026-2027 season is incomplete. Earlier seasons are
not included because we do not have their team ratings.

## Data validation and cleaning

Before the match data is stored in the database, it goes through a data validation and cleaning process. The purpose is to improve data quality, maintain consistency between seasons, and reduce errors that could affect the prediction model.

### 1. Loading and checking the source files

The project uses two data sources:

- `data/Seasons information/` – CSV files containing Premier League match information and results.
- `data/Seasonal rating/` – Excel files containing team ratings for each season.

Each match CSV file is paired with an Excel rating file for the same season. The files are checked to make sure that the required source files are available before processing.

The dataset covers the 2006–2007 to 2026–2027 seasons. The 2026–2027 season is incomplete because it is still in progress.

### 2. Selecting relevant columns

The original match CSV files contain additional columns, including betting odds. Odds are excluded from model training inputs but are used separately for baseline evaluation.

Only the relevant columns are selected:

- Match information: `Div`, `Date`, `Time`, `HomeTeam`, `AwayTeam`, and `Referee`.
- Match results: `FTHG`, `FTAG`, `FTR`, `HTHG`, `HTAG`, and `HTR`.
- Match statistics: `HS`, `AS`, `HST`, `AST`, `HF`, `AF`, `HC`, `AC`, `HY`, `AY`, `HR`, and `AR`.
- Expected goals: `HxG` and `AxG`, when available.

Betting-related columns are excluded from the combined training dataset. The baseline comparison reads them directly from the original seasonal CSV files.

Some older seasons may not contain all columns. Missing optional columns are handled during the combining process rather than causing the entire season to fail.

### 3. Removing invalid and empty rows

The match data is checked for rows that do not contain valid team information.

Rows without a home team or away team are removed because they do not represent usable matches.

This also handles extra empty rows sometimes found at the end of CSV files. For example, a file may contain 381 rows when read by pandas, even though only 380 rows represent actual matches.

The number of valid matches is checked after removing these rows.

### 4. Cleaning team names

Team names must be consistent between the match CSV files and the rating Excel files.

However, the same team may appear under different names in different data sources. For example:

- `Manchester City` and `Man City`
- `Manchester United` and `Man United`
- `Liverpool FC` and `Liverpool`
- `Nottingham Forest` and `Nott'm Forest`

A team-name mapping is used to standardise these differences.

This is important because the match data and rating data are combined using team names. Without consistent names, the system may fail to find the correct team rating or may produce missing rating values.

### 5. Converting data types

Columns are converted to appropriate data types before they are stored.

- Dates are converted into a consistent date format (`YYYY-MM-DD`).
- Goals and match statistics are converted to numeric values.
- Team ratings are converted to numeric values.
- Missing or invalid numeric values are handled as missing values rather than being treated as valid numbers.

This makes it easier to perform calculations, comparisons, and statistical analysis.

### 6. Combining match data with team ratings

After cleaning the source files, the match data is combined with the corresponding team ratings for the same season.

For each match, the ratings of the home and away teams are added:

- Overall rating
- Attack rating
- Midfield rating
- Defence rating

The differences between the home and away ratings are also calculated:

- `Diff_Overall`
- `Diff_Attack`
- `Diff_Midfield`
- `Diff_Defence`

These features describe the difference in team strength before the match.

The season is also stored as a separate column to make it possible to analyse matches across different seasons.

### 7. Checking missing values and data consistency

After combining the data, the resulting dataset is checked for missing values and inconsistent information.

Particular attention is given to:

- Missing home or away team names.
- Missing team ratings.
- Missing dates.
- Invalid numeric values.
- Inconsistent team names.
- Missing optional statistics in older seasons.

Missing optional statistics are not automatically treated as errors because some historical source files do not provide all the same information.

The number of matches in each season is also checked. A complete Premier League season normally contains 380 matches, while an ongoing season contains fewer matches.

### 8. Outlier detection

Outlier detection is used to identify unusually high or low values in match statistics.

The project examines variables such as:

- Home and away goals (`FTHG`, `FTAG`).
- Total goals (`TotalGoals`).
- Shots (`HS`, `AS`).
- Shots on target (`HST`, `AST`).
- Fouls (`HF`, `AF`).
- Corners (`HC`, `AC`).
- Yellow cards (`HY`, `AY`).
- Red cards (`HR`, `AR`).

The Interquartile Range (IQR) method can be used to identify potential outliers:

- Q1 represents the 25th percentile.
- Q3 represents the 75th percentile.
- IQR = Q3 − Q1.
- Lower limit = Q1 − 1.5 × IQR.
- Upper limit = Q3 + 1.5 × IQR.

Values outside these limits are flagged as potential outliers.

The analysis is performed separately for each season because match statistics can vary over time.

Outliers are not automatically removed. An unusual result, such as a team scoring many goals, can be a valid football result. The flagged values should therefore be inspected before deciding whether they represent errors.

### 9. Avoiding data leakage

An important consideration is avoiding data leakage when preparing features for the prediction model.

Some columns describe events that happen during or after a match, such as:

- Full-time goals.
- Half-time goals.
- Shots and shots on target.
- Fouls and corners.
- Yellow and red cards.

These columns can be useful for analysing historical matches, but they must not be used as input features when predicting a match before it starts.

The prediction model should use information that would have been available before kick-off, such as team ratings and other historical information.


### Build the database

From the project folder, activate the environment and install dependencies:

```sh
conda activate prempredict
python -m pip install -r requirements.txt
```

Then run:

```sh
python data/rebuild_database.py
```

This runs the combining script, then imports the combined CSV into
`data/matches.sqlite3`.

A successful run ends with:

```text
Imported 7700 matches into matches.sqlite3
```

Running the command again rebuilds the database instead of adding
duplicate matches. It replaces the previous database contents, so do not
use this generated database to keep manually entered data.

### Data checks
The pipeline stops if a source file is missing or a match has a missing
or blank team name. The error identifies the failed check and file;
team-name errors also include the CSV row number.

One empty trailing record was removed from the 2014-2015 source CSV.
All 380 matches were preserved.

Run all tests, including the pipeline test, from the project root:

python manage.py test


The importer checks the CSV columns, converts dates to `YYYY-MM-DD`,
and converts goals, statistics, and ratings to numbers.

The database rejects duplicate matches, negative goals or statistics,
and result codes other than `H`, `D`, or `A`.

The importer checks all rows before replacing the saved database.

### Files in Git

Keep the source files, scripts, and schema in Git. The generated database
is excluded through `.gitignore`.

If the source files become too large for Git, remove them from tracking
and add download links and setup instructions here.


## Optional shared cloud database

Django uses local SQLite by default. To share accounts between team members,
configure a PostgreSQL database using a private `.env` file.
The football database at `data/matches.sqlite3` stays separate.

### Configure the connection

Copy the configuration template once.

macOS or Linux:

```sh
cp .env.example .env
```

Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Edit `.env` and fill in the values supplied by the database owner:

- `DB_HOST`: database hostname only, without a URL prefix or path.
- `DB_NAME`: database name.
- `DB_USER`: database username.
- `DB_PASSWORD`: database password, enclosed in quotes.
- `DB_PORT`: normally `5432`.

Keep `.env` private. Never commit it or share screenshots containing credentials.
Obtain connection details from the team through a private channel.

Leave `DB_HOST` empty to use local SQLite.
Existing SQLite accounts are not automatically copied to PostgreSQL.

### Run locally on macOS or Windows

From an activated project environment:

```sh
python -m pip install -r requirements.txt
python manage.py runserver
```

Django reads `.env` automatically. PostgreSQL connections require encryption.

### Run with Docker

With Docker Desktop running:

```sh
docker compose up --build
```

The development Compose setup mounts the project folder, so Django can read
the local `.env` at runtime. The file is excluded from Docker image builds.

Open http://localhost:8000 and follow the registration and verification steps.
Development verification links appear in the server output.

### Check the selected database

```sh
python manage.py shell -c "from django.conf import settings; print(settings.DATABASES['default']['ENGINE'])"
```

Cloud configuration should show `django.db.backends.postgresql`.
Without cloud configuration, it should show `django.db.backends.sqlite3`.

This command checks the selected backend, not whether the connection succeeds.

## Run PremPredict with Docker (recommended)

Docker runs the app in a container, so it behaves the same on every machine. You don't need Python or Conda installed.

### Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Windows, macOS or Linux)
- Docker Desktop must be **running** before you use any `docker` command.

### Start the app

From the project root (the folder containing `docker-compose.yml`):

```sh
docker compose build web
docker compose run --rm web python manage.py migrate
docker compose up
```

The first build takes a few minutes; later starts are much faster. When the terminal shows `Starting development server at http://0.0.0.0:8000/`, open <http://localhost:8000>. You should be redirected to the login page.

To create a local administrator while the app is running, open a second terminal in the project root and run:

```sh
docker compose exec web python manage.py createsuperuser --email ""
```

Compose mounts the project folder at `/app`. Without cloud configuration,
accounts and sessions are stored in the local `db.sqlite3` file.
With cloud configuration, they are stored in the shared PostgreSQL database.
Neither database is removed by `docker compose down`.

### While developing

- Code and template changes are picked up automatically. Refresh the browser, no restart needed.
- If `requirements.txt` changes (for example after pulling from `main`), run `docker compose up --build` again so the new packages are installed.

### Stop the app

Press `Ctrl+C` in the terminal, then remove the container:

```sh
docker compose down
```

### Troubleshooting

| Problem | Fix |
|---|---|
| `failed to connect to the docker API` | Docker Desktop is not running. Start it and wait until it says "Engine running". |
| `port is already allocated` | Something else is using port 8000. Stop it, or check `docker ps` for an old container and stop that. |
| Django reports a missing auth or session table | Run `docker compose run --rm web python manage.py migrate` from the project root. |

## Run PremPredict locally

If you need to create the Conda environment, run `conda env create -f environment.yml` once. From the project root:

```sh
conda activate prempredict
python manage.py migrate
python manage.py createsuperuser --email ""  # Optional local administrator
python manage.py runserver
```

If you created the environment before, update it to the pinned versions in `requirements.txt` with `conda env update -f environment.yml --prune`.

### Register, verify your email, and log in

1. Open <http://127.0.0.1:8000/register/> and create an account.
2. On the login page, select **Verify your email** in the "Account created" message.
   The same link is also printed in the terminal running the development server.
3. Click **Verify email**.
4. Open <http://127.0.0.1:8000/login/> and sign in with your username and password.

Unverified accounts cannot log in. During local development, emails are
printed to the terminal instead of being delivered to an inbox.
When using Docker, check the `docker compose up` output for the link.

Select **Log out** in the header to end your session.
Verified staff accounts land on the admin dashboard.

Creating a superuser does not automatically create a verified EmailAddress
record. Signing in through the application requires a verified email record
matching the user's email, including for staff and superuser accounts.

The standard Django `createsuperuser` command prompts for an optional email address. Press Enter to leave it blank, or use `--email ""` as shown above to skip the prompt.

Django migrations create account and session tables in the configured
database: local SQLite by default, or PostgreSQL when cloud settings are
provided. Registration and login are separate from `data/matches.sqlite3`.
The account tests live in `tests/test_accounts.py`.

Run the configuration tests without creating a test database:

```sh
python manage.py test tests.test_database_settings -v 2
```

### Pick a match

After logging in, fans land on **Pick your match** at <http://127.0.0.1:8000/prediction/>.
Spin the crest ring on each side to choose the home and away team: drag it, scroll it,
click a crest, or use the arrow keys (type a letter to jump to a team). The team picked
on one side is marked "taken" on the other, and the server also rejects the same team
twice. Without JavaScript the rings fall back to plain dropdowns.

The teams come from `data/seasonal rating/2026-2027.xlsx`, the same file the prediction
model reads, so the names match the model exactly.

### See the prediction

After choosing teams, fans confirm that the prediction is for football analysis only and agree
to avoid using it for betting. Cancel returns to the selected teams. Fans can tick
**Do not show this betting reminder again** when accepting to save that preference to their account.

After confirmation (or a saved opt-out), **Get prediction** runs the trained models in `data/` for the chosen match and shows the chance
of a home win, a draw and an away win. Each chance is the average of the probability model
(`probability_model.joblib`) and the Poisson goal model (`poisson_model.joblib`), rounded to
whole percentages that always add up to 100%. Above the numbers a short headline says who is
favourite (or "Too close to call" when the top two are less than 5 points apart), and below
them a sentence reads the chances as "out of 100 matches like this one".

Recent form shows each team's last five completed matches from `data/matches.sqlite3`,
or as many as are available. Read the badges from oldest to newest. W, D and L mean
win, draw and loss for the named team, whether they played at home or away.
If form is unavailable, the rest of the prediction still appears.

With `docker compose up`, the `match-results` service checks the current season's
Premier League CSV at startup and every six hours. It imports the bundled match
archive on first use, then adds completed matches and applies score corrections
to `data/matches.sqlite3`. Both services share this database. Feed failures leave
the last successful data available, and the worker retries after 15 minutes.
[Football-Data results source](https://football-data.co.uk/englandm.php)

When running Django directly, start the worker in a second terminal with
`python manage.py refresh_match_results --watch`. For one immediate check, run
`python manage.py refresh_match_results`. Each new prediction saves the latest
included match date for each club and the last successful feed check time.
The result flags checks that were overdue when the prediction was made.

The result names the model version that produced it, taken from the `created` time in
`probability_model_params.json` and `poisson_model_params.json` (the newer of the two), so
retraining the models changes the version shown. If the models cannot be loaded, the page
still shows the chosen match with a note that the prediction is unavailable, and the error is
logged on the server.

Below the chances, the Poisson goal model adds more detail:

- **Predicted score**: the most likely exact score within the favourite result, so it
  agrees with the headline. For a close match the most likely score overall can be a
  draw (often 1–1) while the home team is still favourite; the predicted score then shows
  the most likely home win score instead, with its chance.
- **Most likely scores**: the three most likely exact scores overall, each marked with the
  colour of the result it gives, so the overall favourite score is never hidden.
- **Expected goals**: the average number of goals the model expects each team to score.

`prempredict/predictions.py` is the bridge between the web app and `model/`: both the page and
the JSON endpoint `POST /api/predict/` go through it.

### Prediction history

Every prediction a signed-in fan gets on **Pick your match** is saved to their account.
After **Get prediction** the page redirects to the saved result (`/prediction/?saved=<id>`),
which is read back from the database, so reloading it never saves the prediction twice.
**History** in the header (<http://127.0.0.1:8000/history/>) lists the fan's own predictions,
newest first and 20 per page: the match, the predicted score, the three chances, the expected
goals, the date and time (Swedish time) and the model version that made it.

Predictions live in the `history` app, in one table, `history.Prediction`. Each row is a copy
of what the fan saw, so retraining the models never changes past predictions:

| Field | Meaning |
|---|---|
| `user` | The fan who asked (`user.predictions` gives all of a user's predictions) |
| `created_at` | When it was made, stored in UTC |
| `home`, `away`, `season` | Team names as in the rating files, and the season |
| `home_win`, `draw`, `away_win` | Chances in whole percent, adding up to 100 |
| `home_goals`, `away_goals`, `score_chance` | Predicted score and its chance in percent |
| `home_xg`, `away_xg` | Expected goals |
| `likely_scores` | The three most likely scores, as `[home goals, away goals, chance]` |
| `recent_form` | Each team's form when the prediction was made. Older predictions show “Recent form unavailable”. |
| `version` | Model version that made the prediction |

Admins do not make predictions: `/prediction/` and `/history/` send staff users to the
dashboard. The table holds every fan's predictions, so the admin side can read all of them:

- every prediction: `Prediction.objects.select_related("user")`
- one fan's predictions: `Prediction.objects.filter(user=user)` or `user.predictions.all()`

The field names match the demo data in `prempredict/dashboard_demo.py`, so the dashboard can use
these rows in place of the demo list. `Prediction.record(user, prediction, season)` saves one
prediction.

## Description
Let people know what your project can do specifically. Provide context and add a link to any reference visitors might be unfamiliar with. A list of Features or a Background subsection can also be added here. If there are alternatives to your project, this is a good place to list differentiating factors.

## Badges
On some READMEs, you may see small images that convey metadata, such as whether or not all the tests are passing for the project. You can use Shields to add some to your README. Many services also have instructions for adding a badge.

## Visuals
Depending on what you are making, it can be a good idea to include screenshots or even a video (you'll frequently see GIFs rather than actual videos). Tools like ttygif can help, but check out Asciinema for a more sophisticated method.

## Installation
Within a particular ecosystem, there may be a common way of installing things, such as using Yarn, NuGet, or Homebrew. However, consider the possibility that whoever is reading your README is a novice and would like more guidance. Listing specific steps helps remove ambiguity and gets people to using your project as quickly as possible. If it only runs in a specific context like a particular programming language version or operating system or has dependencies that have to be installed manually, also add a Requirements subsection.

## Usage
Use examples liberally, and show the expected output if you can. It's helpful to have inline the smallest example of usage that you can demonstrate, while providing links to more sophisticated examples if they are too long to reasonably include in the README.

## Support
Tell people where they can go to for help. It can be any combination of an issue tracker, a chat room, an email address, etc.

## Roadmap
If you have ideas for releases in the future, it is a good idea to list them in the README.

## Contributing
State if you are open to contributions and what your requirements are for accepting them.

For people who want to make changes to your project, it's helpful to have some documentation on how to get started. Perhaps there is a script that they should run or some environment variables that they need to set. Make these steps explicit. These instructions could also be useful to your future self.

You can also document commands to lint the code or run tests. These steps help to ensure high code quality and reduce the likelihood that the changes inadvertently break something. Having instructions for running tests is especially helpful if it requires external setup, such as starting a Selenium server for testing in a browser.


## Compare models against baselines

Issue #6 evaluates whether our predictions improve on simple historical frequencies and betting-odds probabilities.

Run from the project root with the project environment activated:

```bash
python -m model.baseline_comparison
```

The command compares five methods on the same completed test matches:

- **Class prior:** home/draw/away frequencies from training and validation seasons only.
- **Bet365 odds:** probabilities calculated from `B365H`, `B365D` and `B365A`.
- **Probability model:** saved held-out probability predictions.
- **Poisson model:** saved held-out outcome probabilities derived from predicted goals.
- **Website ensemble:** an equal-weight average of the two models.

For each outcome, betting odds are converted using:

```text
implied probability = 1 / decimal odds
normalized probability = implied probability / sum of all three implied probabilities
```

Matches are aligned by season, date and normalized team names. Actual results must agree between sources. Missing matches, duplicate records or invalid odds stop the comparison rather than silently excluding games.

The test set contains seasons after 2022–2023. Evaluation uses saved test predictions, not the final models refitted on all available data. Saved probabilities are rounded, so the ensemble evaluation approximates the website's combination before display rounding.

### Results

Current results cover 1,280 matches from 2023–2024 through the incomplete 2026–2027 season.

| Method | Log loss | Brier | RPS |
|---|---:|---:|---:|
| Class prior | 1.075722 | 0.651379 | 0.231730 |
| Bet365 odds | 0.974464 | 0.580201 | 0.197114 |
| Probability model | 0.985767 | 0.588846 | 0.200853 |
| Poisson model | 0.983173 | 0.586702 | 0.200339 |
| Website ensemble (50/50) | 0.984037 | 0.587519 | 0.200511 |

Lower scores are better for all three metrics. Brier is the mean sum of squared errors across the three outcomes. RPS uses the H/D/A order and divides the cumulative squared error by two.

All model methods beat class prior, but Bet365 odds perform better on all three metrics in this evaluation. These results measure prediction quality; they do not establish betting profitability or guarantee future performance.

The command saves results beside the model files:

- `data/baseline_comparison.csv`
- `data/baseline_comparison_report.txt`

Rerun the comparison after regenerating test predictions. Update this results table if the outputs change.

### Tests

```bash
python -m unittest tests.test_baseline_comparison -v
```

Tests cover match alignment, probability conversion, metric calculations, ensemble evaluation and report saving. They do not connect to the shared database.

## Authors and acknowledgment
- Shohil Balaji
- Miguel Rotunno
- Omar Moussa
- Abulfazl Muhammadi
- Sepehr Seif

## License
For open source projects, say how it is licensed.

## Project status
If you have run out of energy or time for your project, put a note at the top of the README saying that development has slowed down or stopped completely. Someone may choose to fork your project or volunteer to step in as a maintainer or owner, allowing your project to keep going. You can also make an explicit request for maintainers.
