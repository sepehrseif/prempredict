
import json
import logging

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from model.simulate_season import run_season_simulation

from prempredict.predictions import (
    DEFAULT_SEASON,
    InvalidPredictionInput,
    PredictionSetupError,
    predict_match,
)

logger = logging.getLogger(__name__)


@csrf_exempt
@require_POST
def predict(request):
    """
    POST /api/predict/

    Request:
    {
        "home_team": "Everton FC",
        "away_team": "Manchester City",
        "season": "2026-2027"
    }
    """

    # 1. Validate JSON content type.
    if "application/json" not in request.content_type:
        return JsonResponse(
            {
                "success": False,
                "error": "Content-Type must be application/json."
            },
            status=415,
        )

    # 2. Parse JSON.
    try:
        body = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse(
            {
                "success": False,
                "error": "Invalid JSON request body."
            },
            status=400,
        )

    if not isinstance(body, dict):
        return JsonResponse(
            {
                "success": False,
                "error": "Request body must be a JSON object."
            },
            status=400,
        )

    # 3. Validate input fields.
    home_team = body.get("home_team")
    away_team = body.get("away_team")
    season = body.get("season", DEFAULT_SEASON)

    if not isinstance(home_team, str) or not home_team.strip():
        return JsonResponse(
            {
                "success": False,
                "error": "A valid home_team is required."
            },
            status=400,
        )

    if not isinstance(away_team, str) or not away_team.strip():
        return JsonResponse(
            {
                "success": False,
                "error": "A valid away_team is required."
            },
            status=400,
        )

    if not isinstance(season, str) or not season.strip():
        return JsonResponse(
            {
                "success": False,
                "error": "A valid season is required."
            },
            status=400,
        )

    home_team = home_team.strip()
    away_team = away_team.strip()
    season = season.strip()

    if home_team.casefold() == away_team.casefold():
        return JsonResponse(
            {
                "success": False,
                "error": "Home team and away team must be different."
            },
            status=400,
        )

    # 4. Generate prediction.
    try:
        logger.info(
            "Predicting match: %s vs %s (%s)",
            home_team,
            away_team,
            season,
        )

        result = predict_match(
            home_input=home_team,
            away_input=away_team,
            season=season,
        )

        return JsonResponse(
            {
                "success": True,
                "data": result,
            },
            status=200,
        )

    except InvalidPredictionInput as error:
        return JsonResponse(
            {
                "success": False,
                "error": str(error),
            },
            status=400,
        )

    except PredictionSetupError:
        logger.exception("Prediction setup error")

        return JsonResponse(
            {
                "success": False,
                "error": "Prediction service is not configured correctly. "
                         "Check the trained models and data files.",
            },
            status=503,
        )

    except Exception:
        logger.exception("Unexpected prediction API error")

        return JsonResponse(
            {
                "success": False,
                "error": "An unexpected server error occurred.",
            },
            status=500,
        )




logger = logging.getLogger(__name__)


@csrf_exempt
@require_POST
def season_simulation(request):
    """
    POST /api/season-simulation/

    Request:
    {
        "season": "2026-2027",
        "sims": 10000,
        "seed": 0
    }

    Returns the complete league simulation table.
    """

    # 1. Validate JSON content type.
    if "application/json" not in request.content_type:
        return JsonResponse(
            {
                "success": False,
                "error": "Content-Type must be application/json."
            },
            status=415,
        )

    # 2. Parse JSON.
    try:
        body = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse(
            {
                "success": False,
                "error": "Invalid JSON request body."
            },
            status=400,
        )

    if not isinstance(body, dict):
        return JsonResponse(
            {
                "success": False,
                "error": "Request body must be a JSON object."
            },
            status=400,
        )

    # 3. Validate input fields.
    season = body.get("season", "2026-2027")
    sims = body.get("sims", 10000)
    seed = body.get("seed", 0)

    if not isinstance(season, str) or not season.strip():
        return JsonResponse(
            {
                "success": False,
                "error": "A valid season is required."
            },
            status=400,
        )

    if type(sims) is not int or not 1 <= sims <= 1000000:
        return JsonResponse(
            {
                "success": False,
                "error": "sims must be an integer between 1 and 1000000."
            },
            status=400,
        )

    if type(seed) is not int:
        return JsonResponse(
            {
                "success": False,
                "error": "seed must be an integer."
            },
            status=400,
        )

    season = season.strip()

    # 4. Run simulation.
    try:
        logger.info(
            "Running season simulation: %s (%s simulations)",
            season,
            sims,
        )

        result, metadata = run_season_simulation(
            season=season,
            sims=sims,
            seed=seed,
        )

        # Convert the complete DataFrame into JSON records.
        table = json.loads(
            result.reset_index().to_json(orient="records")
        )

        return JsonResponse(
            {
                "success": True,
                "data": {
                    "metadata": metadata,
                    "table": table,
                },
            },
            status=200,
        )

    except (ValueError, FileNotFoundError) as error:
        logger.exception("Season simulation setup error")

        return JsonResponse(
            {
                "success": False,
                "error": str(error),
            },
            status=503,
        )

    except Exception:
        logger.exception("Unexpected season simulation API error")

        return JsonResponse(
            {
                "success": False,
                "error": "An unexpected server error occurred.",
            },
            status=500,
        )
