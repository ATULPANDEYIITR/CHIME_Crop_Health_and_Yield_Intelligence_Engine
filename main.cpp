#include "chime.hpp"

#include <exception>
#include <iomanip>
#include <iostream>
#include <string>

namespace {
double parse_number(const char* raw, const char* label) {
    std::size_t consumed = 0;
    const std::string value(raw);
    double parsed = 0.0;
    try {
        parsed = std::stod(value, &consumed);
    } catch (const std::exception&) {
        throw std::invalid_argument(std::string("Invalid number for ") + label);
    }
    if (consumed != value.size()) {
        throw std::invalid_argument(std::string("Invalid number for ") + label);
    }
    return parsed;
}
}  // namespace

int main(int argc, char* argv[]) {
    if (argc != 6) {
        std::cerr << "Usage: chime-cpp <NDVI 0..1> <soil-moisture-percent 0..100> "
                     "<soil-pH 3..10> <temperature-C -20..65> <rainfall-7d-mm 0..1000>\n";
        return 2;
    }
    try {
        const double score = chime::health_score(
            parse_number(argv[1], "NDVI"), parse_number(argv[2], "soil moisture"),
            parse_number(argv[3], "soil pH"), parse_number(argv[4], "temperature"),
            parse_number(argv[5], "rainfall"));
        std::cout << std::fixed << std::setprecision(1)
                  << "indicative_health_score=" << score << "\n";
        std::cout << "model=transparent_rule_based_diagnostic\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "CHIME input error: " << error.what() << "\n";
        return 2;
    }
}
