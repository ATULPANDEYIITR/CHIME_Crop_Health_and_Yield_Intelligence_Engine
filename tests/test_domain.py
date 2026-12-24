import math
import unittest

from chime.domain import FieldObservation, ValidationError, analyse_observation


VALID = {
    "name": "North Block",
    "location": "Lucknow, Uttar Pradesh",
    "crop": "Wheat",
    "growth_stage": "Vegetative",
    "area_ha": 2.5,
    "ndvi": 0.72,
    "soil_moisture_pct": 42,
    "soil_ph": 6.5,
    "temperature_c": 24,
    "rainfall_7d_mm": 24,
    "days_after_sowing": 45,
}


class FieldObservationTests(unittest.TestCase):
    def test_valid_observation_is_normalized(self):
        observation = FieldObservation.from_payload({**VALID, "name": "  North Block  "})
        self.assertEqual(observation.name, "North Block")
        self.assertEqual(observation.crop, "Wheat")
        self.assertEqual(observation.to_dict()["area_ha"], 2.5)

    def test_unknown_crop_is_rejected(self):
        with self.assertRaisesRegex(ValidationError, "crop must be one of"):
            FieldObservation.from_payload({**VALID, "crop": "Unknown"})

    def test_boolean_is_not_accepted_as_a_number(self):
        with self.assertRaisesRegex(ValidationError, "ndvi must be a number"):
            FieldObservation.from_payload({**VALID, "ndvi": True})

    def test_nan_and_out_of_range_values_are_rejected(self):
        for value in (math.nan, math.inf, -0.1, 1.1):
            with self.subTest(value=value):
                with self.assertRaises(ValidationError):
                    FieldObservation.from_payload({**VALID, "ndvi": value})

    def test_unknown_keys_are_rejected(self):
        with self.assertRaisesRegex(ValidationError, "Unknown field"):
            FieldObservation.from_payload({**VALID, "admin": True})

    def test_missing_and_invalid_integer_fields_are_rejected(self):
        with self.assertRaises(ValidationError):
            FieldObservation.from_payload({key: value for key, value in VALID.items() if key != "days_after_sowing"})
        with self.assertRaisesRegex(ValidationError, "must be an integer"):
            FieldObservation.from_payload({**VALID, "days_after_sowing": 4.5})

    def test_analysis_is_bounded_and_explainable(self):
        result = analyse_observation(FieldObservation.from_payload(VALID))
        self.assertGreaterEqual(result["health_score"], 0)
        self.assertLessEqual(result["health_score"], 100)
        self.assertIn(result["risk_level"], {"stable", "watch", "elevated"})
        self.assertEqual(result["model_type"], "transparent_rule_based_heuristic")
        self.assertGreater(result["estimated_total_yield_tonnes"], 0)
        self.assertTrue(result["recommendations"])

    def test_low_readings_raise_stress_signals(self):
        poor = {**VALID, "ndvi": 0.1, "soil_moisture_pct": 5, "soil_ph": 4.0, "temperature_c": 50, "rainfall_7d_mm": 0}
        result = analyse_observation(FieldObservation.from_payload(poor))
        self.assertEqual(result["risk_level"], "elevated")
        self.assertGreaterEqual(len(result["stress_indicators"]), 3)


if __name__ == "__main__":
    unittest.main()
