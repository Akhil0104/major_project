from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ForecastPoint, ForecastRun, WasteDailyObservation

MINIMUM_OBSERVATION_DAYS = 14
QUANTITY_SCALE = Decimal("0.0001")


def build_preparation_suggestions(
    session: Session,
    restaurant_id: UUID,
    forecast_run: ForecastRun,
) -> list[dict[str, object]]:
    forecast_points = session.scalars(
        select(ForecastPoint).where(ForecastPoint.forecast_run_id == forecast_run.id)
    ).all()
    observations = session.scalars(
        select(WasteDailyObservation).where(
            WasteDailyObservation.restaurant_id == restaurant_id,
            WasteDailyObservation.business_date >= forecast_run.history_start,
            WasteDailyObservation.business_date <= forecast_run.history_end,
        )
    ).all()
    observation_by_item: dict[str, list[WasteDailyObservation]] = defaultdict(list)
    for observation in observations:
        observation_by_item[observation.item_name.casefold()].append(observation)

    suggestions: list[dict[str, object]] = []
    for point in forecast_points:
        item_observations = observation_by_item.get(point.item_name.casefold(), [])
        observation_days = len({record.business_date for record in item_observations})
        prepared = sum(
            (record.prepared_quantity for record in item_observations),
            Decimal("0"),
        )
        discarded = sum(
            (record.discarded_quantity for record in item_observations),
            Decimal("0"),
        )
        if observation_days < MINIMUM_OBSERVATION_DAYS or prepared <= 0:
            suggestions.append(
                {
                    "item_name": point.item_name,
                    "forecast_date": point.forecast_date,
                    "status": "insufficient_data",
                    "expected_demand": None,
                    "historical_waste_rate": None,
                    "suggested_preparation_quantity": None,
                    "expected_discard_quantity": None,
                    "observation_days": observation_days,
                    "explanation": (
                        f"At least {MINIMUM_OBSERVATION_DAYS} daily preparation observations with "
                        "positive prepared quantity are required."
                    ),
                }
            )
            continue

        waste_rate = (discarded / prepared).quantize(
            QUANTITY_SCALE, rounding=ROUND_HALF_UP
        )
        demand = point.expected_quantity
        if waste_rate >= 1:
            suggestions.append(
                {
                    "item_name": point.item_name,
                    "forecast_date": point.forecast_date,
                    "status": "insufficient_data",
                    "expected_demand": demand,
                    "historical_waste_rate": waste_rate,
                    "suggested_preparation_quantity": None,
                    "expected_discard_quantity": None,
                    "observation_days": observation_days,
                    "explanation": (
                        "No preparation recommendation is possible at a 100% observed waste rate."
                    ),
                }
            )
            continue

        preparation = (demand / (Decimal("1") - waste_rate)).quantize(
            QUANTITY_SCALE, rounding=ROUND_HALF_UP
        )
        expected_discard = (preparation * waste_rate).quantize(
            QUANTITY_SCALE, rounding=ROUND_HALF_UP
        )
        suggestions.append(
            {
                "item_name": point.item_name,
                "forecast_date": point.forecast_date,
                "status": "ready",
                "expected_demand": demand,
                "historical_waste_rate": waste_rate,
                "suggested_preparation_quantity": preparation,
                "expected_discard_quantity": expected_discard,
                "observation_days": observation_days,
                "explanation": (
                    "Preparation quantity adjusts forecast demand using this item's historical "
                    "discarded-to-prepared ratio."
                ),
            }
        )
    return suggestions
