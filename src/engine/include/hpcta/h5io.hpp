#pragma once
// HDF5 I/O for the canonical dataset / variant / results schema (ENGINE.md §2, §3, §6).

#include <string>

#include "hpcta/types.hpp"

namespace hpcta {

Panel load_panel(const std::string& path);
VariantTable load_variants(const std::string& path);
void save_results(const std::string& path, const Results& r, const VariantTable& vt,
                  const std::string& metadata_json);

}  // namespace hpcta
