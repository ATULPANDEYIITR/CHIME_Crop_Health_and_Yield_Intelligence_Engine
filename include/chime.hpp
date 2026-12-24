#ifndef CHIME_HPP
#define CHIME_HPP

namespace chime {
// A compact, transparent vegetation-and-field-conditions score for CLI diagnostics.
// This C++ score is not a replacement for the richer Python crop-specific assessment.
double health_score(double ndvi, double soil_moisture_pct, double soil_ph,
                    double temperature_c, double rainfall_7d_mm);
}

#endif
