# PremPredict

A university team project that predicts Premier League match outcomes and presents the results through a Django web application. The project combines historical football data, statistical models, machine learning and automated evaluation.

Developed by Group 07 for DIT826 at the University of Gothenburg / Chalmers. This repository is Sepehr Seif’s portfolio copy of the collaborative project. The original Git history and author attribution are preserved.

## What the application does

- Estimates home-win, draw and away-win probabilities using an equal-weight combination of a probability model and a Poisson goal model.
- Displays expected goals, likely scorelines and recent team form.
- Supports registration, email verification and personal prediction history.
- Processes historical match CSVs and seasonal team ratings into a validated SQLite database.
- Compares model predictions with historical outcome frequencies and normalized betting-odds probabilities.

## Technology

Python, Pandas, NumPy, SciPy, Scikit-learn, Django, SQLite, PostgreSQL and Docker.

The modelling code includes logistic regression, histogram gradient boosting, Poisson regression, imputation and feature scaling. These are components of the team project. Individual contributions are described below.

## My contributions — Sepehr Seif

My work focused on evaluation, data reliability and backend functionality. The repository history records these contributions under `sepehr` and `Sepehr Seif`.

- **Model evaluation.** Implemented the baseline comparison workflow, including match alignment, conversion of betting odds to normalized probabilities, class-prior baselines and comparisons with model and ensemble predictions.
- **Statistical metrics.** Integrated Log Loss, Brier Score and Ranked Probability Score into comparison tables and saved evaluation reports.
- **Automated tests.** Added 17 test methods in `tests/test_baseline_comparison.py`, covering alignment, probability conversion, metrics, ensemble evaluation and report output.
- **Data pipeline.** Contributed CSV preparation, SQLite schema and import functionality, database rebuilding and validation that rejects missing source files or invalid team names.
- **Django accounts.** Implemented email verification with expiring, single-use tokens and tests for registration and verification behaviour.
- **Database configuration.** Added optional PostgreSQL configuration through private environment variables, retaining SQLite for local development.

Relevant source files include [baseline comparison](model/baseline_comparison.py), [evaluation tests](tests/test_baseline_comparison.py), [data preparation](data/combine_data.py), [database import](data/import_matches.py) and [account functionality](accounts/).

## Recorded evaluation

The existing project report evaluates 1,280 matches from 2023–2024 through the incomplete 2026–2027 season. These are recorded repository results, rather than a new benchmark run for this portfolio copy.

| Method | Log Loss | Brier Score | Ranked Probability Score |
|---|---:|---:|---:|
| Historical class prior | 1.075722 | 0.651379 | 0.231730 |
| Bet365 odds | 0.974464 | 0.580201 | 0.197114 |
| Probability model | 0.985767 | 0.588846 | 0.200853 |
| Poisson model | 0.983173 | 0.586702 | 0.200339 |
| Equal-weight ensemble | 0.984037 | 0.587519 | 0.200511 |

Lower values indicate better performance. The models improve on historical class frequencies, while betting-odds probabilities perform better in this comparison. The evaluation uses saved predictions for test seasons after 2022–2023. It does not establish future performance or betting profitability.

## Run locally

Install the dependencies from the repository root in an isolated Python environment.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python data/rebuild_database.py
python manage.py migrate
python manage.py runserver
```

On Windows, activate the environment using `.venv\Scripts\activate`.

Open <http://127.0.0.1:8000/>. Register an account and follow the verification link printed in the development server output. Local development uses SQLite by default.

Alternatively, with Docker running, use `docker compose up --build`. See the [development guide](docs/DEVELOPMENT.md) for database configuration, registration, match updates and prediction history.

## Tests and evaluation

```bash
python manage.py test
python -m unittest tests.test_baseline_comparison -v
python -m model.baseline_comparison
```

The evaluation command requires the saved test prediction files and seasonal source data. The [development guide](docs/DEVELOPMENT.md) explains the inputs and generated reports.

## Limitations

This is an ongoing educational project. Data quality, seasonal coverage and team ratings affect predictions. The current season is incomplete. The application uses a Django development server and development email configuration. Deployment requires separate configuration and review.

## Team and attribution

- Shohil Balaji
- Miguel Rotunno
- Omar Moussa
- Abulfazl Muhammadi
- Sepehr Seif

Original course repository hosted on Chalmers GitLab. Model development, interface work and other components reflect the combined work of the team.

No open-source licence has been added to this portfolio copy. Code and dataset reuse remain subject to the applicable authors’ and data providers’ rights. Historical match results are sourced through [Football-Data](https://football-data.co.uk/englandm.php). Team ratings are sourced from [SoFIFA](https://sofifa.com/).
