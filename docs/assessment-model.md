# Assessment model and interpretation

## Purpose

CHIME converts a small set of field observations into a consistent monitoring signal that can help prioritize scouting. It is a transparent rule-based heuristic. It is **not** a machine-learning model, a validated crop-yield forecast, a disease diagnosis, or a replacement for local agronomic advice.

## Inputs

| Input | Supported range | Meaning |
|---|---:|---|
| NDVI | 0.00–1.00 | Supplied vegetation index reading |
| Soil moisture | 0–100% | Supplied soil moisture reading |
| Soil pH | 3.0–10.0 | Supplied soil acidity / alkalinity reading |
| Temperature | -20–65 °C | Supplied field or local temperature |
| Rainfall, last 7 days | 0–1,000 mm | Supplied recent rainfall |
| Crop and growth stage | Supported registry | Context selected by the operator |
| Area | 0.01–100,000 ha | Area used for total-yield arithmetic |
| Days after sowing | 0–500 | Field context; retained with the record |

Inputs must be measured or otherwise sourced by the operator. CHIME does not connect to satellites, sensors, weather feeds, or farm-management systems in this release.

## Health index

Five component scores are normalized to a 0–100 range. A range score is 100 inside the crop reference band and declines linearly outside that band until the configured tolerance is reached.

| Component | Weight |
|---|---:|
| Vegetation / NDVI | 35% |
| Soil moisture | 25% |
| Soil pH | 15% |
| Temperature | 15% |
| Seven-day rainfall | 10% |

The weighted score is rounded to one decimal place. Bands are stable (80–100), watch (60–79.9), and elevated (below 60). Stress indicators are separately triggered by component-specific thresholds, so the operator can see which input needs review.

## Indicative yield arithmetic

Each crop has an illustrative baseline yield in metric tonnes per hectare. The displayed factor is:

`0.55 + 0.45 × (health score / 100)`

Estimated yield per hectare equals the crop baseline multiplied by this factor. Estimated total tonnes equals estimated tonnes per hectare multiplied by the entered field area. Crop baselines and reference bands are starter assumptions, not local extension-service benchmarks. They have not been calibrated against farm outcomes, geography, cultivar, season, irrigation regime, or soil type.

## Operational guidance

- Treat the output as a triage signal and inspect the field before taking action.
- Use calibrated, representative readings and record the observation date in your own field notes.
- Confirm unexpected values and sensor drift before changing irrigation or soil-management practices.
- Replace illustrative crop baselines and reference ranges with locally validated values before using CHIME for operational yield planning.
- Do not use the score alone for financial, insurance, procurement, pesticide, fertilizer, or harvest decisions.

A future validated release would require representative multi-season field data, independent holdout evaluation, crop- and region-specific calibration, uncertainty intervals, and monitoring for seasonal and geographic drift.
