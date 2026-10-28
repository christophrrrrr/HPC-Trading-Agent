#pragma once
// Counter-based RNG, bit-identical to src/hpcta/rng.py (ENGINE.md §11).

#include <cmath>
#include <cstdint>
#include <numbers>

namespace hpcta::rng {

inline constexpr uint64_t G = 0x9E3779B97F4A7C15ull;
inline constexpr uint64_t NORMAL_BASE = 1000;

inline constexpr uint64_t mix(uint64_t z) {
  z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
  z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
  return z ^ (z >> 31);
}

inline constexpr uint64_t hash4(uint64_t seed, uint64_t stream, uint64_t asset, uint64_t t) {
  uint64_t k = mix(seed + G * (stream + 1));
  k = mix(k + G * (asset + 1));
  return mix(k + G * (t + 1));
}

inline double uniform(uint64_t seed, uint64_t stream, uint64_t asset, uint64_t t) {
  return static_cast<double>(hash4(seed, stream, asset, t) >> 11) * 0x1.0p-53;
}

inline double uniform_open0(uint64_t seed, uint64_t stream, uint64_t asset, uint64_t t) {
  return (static_cast<double>(hash4(seed, stream, asset, t) >> 11) + 1.0) * 0x1.0p-53;
}

inline double normal(uint64_t seed, uint64_t stream, uint64_t asset, uint64_t t) {
  const double u1 = uniform_open0(seed, NORMAL_BASE + 2 * stream, asset, t);
  const double u2 = uniform(seed, NORMAL_BASE + 2 * stream + 1, asset, t);
  return std::sqrt(-2.0 * std::log(u1)) * std::cos(2.0 * std::numbers::pi * u2);
}

}  // namespace hpcta::rng
