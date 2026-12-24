"""Transparent, rule-based crop observation assessment.

The model is an indicative decision-support heuristic, not a calibrated yield model.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any


CROP_PROFILES: dict[str, dict[str, Any]] = {
    "Wheat": {"baseline_yield_t_ha": 4.0, "moisture": (30.0, 55.0), "ph": (5.5, 7.5), "temperature": (12.0, 25.0), "rainfall_7d": (8.0, 35.0)},
    "Rice": {"baseline_yield_t_ha": 4.5, "moisture": (55.0, 85.0), "ph": (5.5, 7.0), "temperature": (20.0, 32.0), "rainfall_7d": (20.0, 70.0)},
    "Maize": {"baseline_yield_t_ha": 5.5, "moisture": (35.0, 60.0), "ph": (5.5, 7.5), "temperature": (18.0, 30.0), "rainfall_7d": (12.0, 45.0)},
    "Cotton": {"baseline_yield_t_ha": 2.5, "moisture": (30.0, 55.0), "ph": (5.8, 8.0), "temperature": (22.0, 35.0), "rainfall_7d": (8.0, 40.0)},
    "Soybean": {"baseline_yield_t_ha": 2.2, "moisture": (35.0, 60.0), "ph": (5.8, 7.2), "temperature": (18.0, 30.0), "rainfall_7d": (12.0, 45.0)},
    "Sugarcane": {"baseline_yield_t_ha": 75.0, "moisture": (45.0, 75.0), "ph": (6.0, 7.5), "temperature": (20.0, 32.0), "rainfall_7d": (18.0, 60.0)},
    "Pulses": {"baseline_yield_t_ha": 1.2, "moisture": (25.0, 45.0), "ph": (6.0, 7.5), "temperature": (18.0, 30.0), "rainfall_7d": (6.0, 28.0)},
}
GROWTH_STAGES = ("Establishment", "Vegetative", "Flowering", "Grain filling", "Maturity")


class ValidationError(ValueError):
    """Raised when an observation is outside the supported input contract."""


@dataclass(frozen=True, slots=True)
class FieldObservation:
    name: str
    location: str
    crop: str
    growth_stage: str
    area_ha: float
    ndvi: float
    soil_moisture_pct: float
    soil_ph: float
    temperature_c: float
    rainfall_7d_mm: float
    days_after_sowing: int

    @classmethod
    def from_payload(cls, payload: Any) -> "FieldObservation":
        if not isinstance(payload, dict):
            raise ValidationError("Request body must be a JSON object.")
        allowed = {"name", "location", "crop", "growth_stage", "area_ha", "ndvi", "soil_moisture_pct", "soil_ph", "temperature_c", "rainfall_7d_mm", "days_after_sowing"}
        unknown = sorted(set(payload) - allowed)
        if unknown:
            raise ValidationError(f"Unknown field(s): {', '.join(unknown)}.")

        def text_value(key: str, maximum: int) -> str:
            value = payload.get(key)
            if not isinstance(value, str):
                raise ValidationError(f"{key} must be text.")
            value = value.strip()
            if not value or len(value) > maximum:
                raise ValidationError(f"{key} must contain between 1 and {maximum} characters.")
            if any(ord(char) < 32 and char not in "\t" for char in value):
                raise ValidationError(f"{key} contains unsupported control characters.")
            return value

        def number_value(key: str, low: float, high: float) -> float:
            value = payload.get(key)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValidationError(f"{key} must be a number.")
            result = float(value)
            if not math.isfinite(result) or result < low or result > high:
                raise ValidationError(f"{key} must be between {low:g} and {high:g}.")
            return result

        crop = text_value("crop", 40)
        if crop not in CROP_PROFILES:
            raise ValidationError(f"crop must be one of: {', '.join(CROP_PROFILES)}.")
        growth_stage = text_value("growth_stage", 40)
        if growth_stage not in GROWTH_STAGES:
            raise ValidationError(f"growth_stage must be one of: {', '.join(GROWTH_STAGES)}.")
        days_raw = payload.get("days_after_sowing")
        if isinstance(days_raw, bool) or not isinstance(days_raw, int) or not 0 <= days_raw <= 500:
            raise ValidationError("days_after_sowing must be an integer from 0 to 500.")

        return cls(
            name=text_value("name", 120),
            location=text_value("location", 180),
            crop=crop,
            growth_stage=growth_stage,
            area_ha=number_value("area_ha", 0.01, 100_000),
            ndvi=number_value("ndvi", 0.0, 1.0),
            soil_moisture_pct=number_value("soil_moisture_pct", 0.0, 100.0),
            soil_ph=number_value("soil_ph", 3.0, 10.0),
            temperature_c=number_value("temperature_c", -20.0, 65.0),
            rainfall_7d_mm=number_value("rainfall_7d_mm", 0.0, 1_000.0),
            days_after_sowing=days_raw,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "location": self.location,
            "crop": self.crop,
            "growth_stage": self.growth_stage,
            "area_ha": self.area_ha,
            "ndvi": self.ndvi,
            "soil_moisture_pct": self.soil_moisture_pct,
            "soil_ph": self.soil_ph,
            "temperature_c": self.temperature_c,
            "rainfall_7d_mm": self.rainfall_7d_mm,
            "days_after_sowing": self.days_after_sowing,
        }


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def _range_score(value: float, preferred: tuple[float, float], tolerance: float) -> float:
    low, high = preferred
    if low <= value <= high:
        return 100.0
    distance = low - value if value < low else value - high
    return _clamp(100.0 * (1.0 - distance / tolerance))


def analyse_observation(observation: FieldObservation) -> dict[str, Any]:
    """Return a reproducible, explainable assessment from the supplied readings."""
    profile = CROP_PROFILES[observation.crop]
    scores = {
        "vegetation": _clamp((observation.ndvi - 0.10) / 0.75 * 100.0),
        "soil_moisture": _range_score(observation.soil_moisture_pct, profile["moisture"], 24.0),
        "soil_ph": _range_score(observation.soil_ph, profile["ph"], 2.0),
        "temperature": _range_score(observation.temperature_c, profile["temperature"], 14.0),
        "rainfall": _range_score(observation.rainfall_7d_mm, profile["rainfall_7d"], 35.0),
    }
    health = round(
        scores["vegetation"] * 0.35
        + scores["soil_moisture"] * 0.25
        + scores["soil_ph"] * 0.15
        + scores["temperature"] * 0.15
        + scores["rainfall"] * 0.10,
        1,
    )

    stresses: list[dict[str, str]] = []
    recommendations: list[str] = []
    if observation.ndvi < 0.35:
        stresses.append({"key": "vegetation", "severity": "high", "label": "Low vegetation signal"})
        recommendations.append("Inspect the crop canopy and verify the vegetation reading with a recent field observation.")
    elif observation.ndvi < 0.50:
        stresses.append({"key": "vegetation", "severity": "moderate", "label": "Vegetation signal needs attention"})
    if scores["soil_moisture"] < 60:
        severity = "high" if scores["soil_moisture"] < 35 else "moderate"
        label = "Soil moisture outside the crop guide range"
        stresses.append({"key": "soil_moisture", "severity": severity, "label": label})
        recommendations.append("Check soil moisture at representative root-zone depths before changing irrigation.")
    if scores["soil_ph"] < 60:
        stresses.append({"key": "soil_ph", "severity": "moderate", "label": "Soil pH outside the crop guide range"})
        recommendations.append("Confirm pH with a calibrated soil test and consult local agronomy guidance before amendment.")
    if scores["temperature"] < 60:
        stresses.append({"key": "temperature", "severity": "moderate", "label": "Temperature outside the crop guide range"})
        recommendations.append("Review the local forecast and inspect the field for heat or cold stress symptoms.")
    if scores["rainfall"] < 50:
        stresses.append({"key": "rainfall", "severity": "moderate", "label": "Recent rainfall is outside the crop guide range"})
        recommendations.append("Compare rainfall with soil moisture and the field drainage condition; rainfall alone is not an irrigation trigger.")
    if not recommendations:
        recommendations.append("Continue routine scouting and refresh the readings as the crop moves through its growth stage.")

    risk = "stable" if health >= 80 else "watch" if health >= 60 else "elevated"
    yield_factor = 0.55 + 0.45 * (health / 100.0)
    estimated_yield_t_ha = round(profile["baseline_yield_t_ha"] * yield_factor, 2)
    estimated_total_tonnes = round(estimated_yield_t_ha * observation.area_ha, 2)
    return {
        "health_score": health,
        "risk_level": risk,
        "component_scores": {key: round(value, 1) for key, value in scores.items()},
        "stress_indicators": stresses,
        "recommendations": recommendations,
        "estimated_yield_t_ha": estimated_yield_t_ha,
        "estimated_total_yield_tonnes": estimated_total_tonnes,
        "yield_baseline_t_ha": profile["baseline_yield_t_ha"],
        "model_type": "transparent_rule_based_heuristic",
        "model_notice": "Indicative planning estimate only; not a calibrated harvest forecast or agronomic prescription.",
    }
