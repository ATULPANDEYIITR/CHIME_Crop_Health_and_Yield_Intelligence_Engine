#include "chime.hpp"

#include <cmath>
#include <iostream>
#include <stdexcept>

int main() {
    const double baseline = chime::health_score(0.70, 45.0, 6.5, 24.0, 25.0);
    if (std::abs(baseline - 93.0) > 0.1) {
        std::cerr << "Unexpected baseline score: " << baseline << "\n";
        return 1;
    }
    bool rejected = false;
    try {
        (void)chime::health_score(1.2, 45.0, 6.5, 24.0, 25.0);
    } catch (const std::invalid_argument&) {
        rejected = true;
    }
    if (!rejected) {
        std::cerr << "Out-of-range NDVI was not rejected\n";
        return 1;
    }
    std::cout << "C++ domain tests passed\n";
    return 0;
}
