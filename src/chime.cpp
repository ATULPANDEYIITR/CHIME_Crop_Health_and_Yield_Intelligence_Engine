#include "chime.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <string>

namespace {
double clamp_score(double value) {
    return std::max(0.0, std::min(100.0, value));
}

double range_score(double value, double low, double high, double tolerance) {
    if (low <= value && value <= high) return 100.0;
    const double distance = value < low ? low - value : value - high;
    return clamp_score(100.0 * (1.0 - distance / tolerance));
}

void require_range(double value, double low, double high, const char* label) {
    if (!std::isfinite(value) || value < low || value > high) {
        throw std::invalid_argument(std::string(label) + " is outside its supported range");
    }
}
}  // namespace

namespace chime {
double health_score(double ndvi, double soil_moisture_pct, double soil_ph,
                    double temperature_c, double rainfall_7d_mm) {
    require_range(ndvi, 0.0, 1.0, "NDVI");
    require_range(soil_moisture_pct, 0.0, 100.0, "soil moisture");
    require_range(soil_ph, 3.0, 10.0, "soil pH");
    require_range(temperature_c, -20.0, 65.0, "temperature");
    require_range(rainfall_7d_mm, 0.0, 1000.0, "rainfall");

    const double vegetation = clamp_score((ndvi - 0.10) / 0.75 * 100.0);
    const double moisture = range_score(soil_moisture_pct, 30.0, 60.0, 24.0);
    const double ph = range_score(soil_ph, 5.5, 7.5, 2.0);
    const double temperature = range_score(temperature_c, 18.0, 30.0, 14.0);
    const double rainfall = range_score(rainfall_7d_mm, 10.0, 45.0, 35.0);
    return std::round((vegetation * 0.35 + moisture * 0.25 + ph * 0.15 +
                       temperature * 0.15 + rainfall * 0.10) * 10.0) / 10.0;
}
}  // namespace chime
