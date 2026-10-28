// Checks the C++ RNG against the golden values produced by the Python implementation.
// hash4 and uniform must match bit-for-bit; normal within 1e-14 (libm may differ by an ulp).

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <sstream>
#include <string>

#include "hpcta/rng.hpp"

int main(int argc, char** argv) {
  if (argc < 2) {
    std::fprintf(stderr, "usage: hpcta_rng_test rng_golden.txt\n");
    return 2;
  }
  std::ifstream in(argv[1]);
  std::string line;
  int rows = 0, fails = 0;
  while (std::getline(in, line)) {
    if (line.empty() || line[0] == '#') continue;
    std::istringstream ss(line);
    unsigned long long seed, stream, asset, t, h;
    std::string u_hex, n_hex;
    ss >> seed >> stream >> asset >> t >> h >> u_hex >> n_hex;
    const double u_ref = std::strtod(u_hex.c_str(), nullptr), n_ref = std::strtod(n_hex.c_str(), nullptr);
    const bool ok = hpcta::rng::hash4(seed, stream, asset, t) == h &&
                    hpcta::rng::uniform(seed, stream, asset, t) == u_ref &&
                    std::fabs(hpcta::rng::normal(seed, stream, asset, t) - n_ref) <= 1e-14 * std::fabs(n_ref);
    ++rows;
    if (!ok) {
      ++fails;
      std::fprintf(stderr, "mismatch: %s\n", line.c_str());
    }
  }
  std::printf("rng golden: %d rows, %d failures\n", rows, fails);
  return (rows > 0 && fails == 0) ? 0 : 1;
}
