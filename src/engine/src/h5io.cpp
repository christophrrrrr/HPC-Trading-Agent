#include "hpcta/h5io.hpp"

#include <hdf5.h>

#include <stdexcept>
#include <vector>

namespace hpcta {
namespace {

void check(herr_t status, const char* what) {
  if (status < 0) throw std::runtime_error(std::string("HDF5 error: ") + what);
}

hid_t checked(hid_t id, const std::string& what) {
  if (id < 0) throw std::runtime_error("HDF5 error: " + what);
  return id;
}

template <class T>
std::vector<T> read(hid_t file, const char* path, hid_t memtype, std::vector<hsize_t>& dims) {
  hid_t ds = checked(H5Dopen2(file, path, H5P_DEFAULT), std::string("open ") + path);
  hid_t sp = H5Dget_space(ds);
  const int rank = H5Sget_simple_extent_ndims(sp);
  dims.assign(rank, 0);
  H5Sget_simple_extent_dims(sp, dims.data(), nullptr);
  hsize_t n = 1;
  for (auto d : dims) n *= d;
  std::vector<T> out(n);
  check(H5Dread(ds, memtype, H5S_ALL, H5S_ALL, H5P_DEFAULT, out.data()), path);
  H5Sclose(sp);
  H5Dclose(ds);
  return out;
}

double read_double_attr(hid_t obj, const char* name, double fallback) {
  if (H5Aexists(obj, name) <= 0) return fallback;
  hid_t at = H5Aopen(obj, name, H5P_DEFAULT);
  double v = fallback;
  check(H5Aread(at, H5T_NATIVE_DOUBLE, &v), name);
  H5Aclose(at);
  return v;
}

hid_t lcpl_intermediate() {
  hid_t p = H5Pcreate(H5P_LINK_CREATE);
  H5Pset_create_intermediate_group(p, 1);
  return p;
}

template <class T>
void write(hid_t file, const char* path, hid_t type, const std::vector<hsize_t>& dims, const T* data) {
  hid_t sp = H5Screate_simple(static_cast<int>(dims.size()), dims.data(), nullptr);
  hid_t lcpl = lcpl_intermediate();
  hid_t ds = checked(H5Dcreate2(file, path, type, sp, lcpl, H5P_DEFAULT, H5P_DEFAULT),
                     std::string("create ") + path);
  check(H5Dwrite(ds, type, H5S_ALL, H5S_ALL, H5P_DEFAULT, data), path);
  H5Dclose(ds);
  H5Pclose(lcpl);
  H5Sclose(sp);
}

void write_string_attr(hid_t obj, const char* name, const std::string& value) {
  hid_t type = H5Tcopy(H5T_C_S1);
  H5Tset_size(type, value.size() + 1);
  H5Tset_strpad(type, H5T_STR_NULLTERM);
  hid_t sp = H5Screate(H5S_SCALAR);
  hid_t at = H5Acreate2(obj, name, type, sp, H5P_DEFAULT, H5P_DEFAULT);
  check(H5Awrite(at, type, value.c_str()), name);
  H5Aclose(at);
  H5Sclose(sp);
  H5Tclose(type);
}

void write_int_attr(hid_t obj, const char* name, int64_t value) {
  hid_t sp = H5Screate(H5S_SCALAR);
  hid_t at = H5Acreate2(obj, name, H5T_NATIVE_INT64, sp, H5P_DEFAULT, H5P_DEFAULT);
  check(H5Awrite(at, H5T_NATIVE_INT64, &value), name);
  H5Aclose(at);
  H5Sclose(sp);
}

}  // namespace

Panel load_panel(const std::string& path) {
  hid_t f = checked(H5Fopen(path.c_str(), H5F_ACC_RDONLY, H5P_DEFAULT), "open " + path);
  Panel p;
  std::vector<hsize_t> d;
  p.close = read<double>(f, "/prices/close", H5T_NATIVE_DOUBLE, d);
  p.T = static_cast<int64_t>(d.at(0));
  p.A = static_cast<int64_t>(d.at(1));
  p.open = read<double>(f, "/prices/open", H5T_NATIVE_DOUBLE, d);
  p.mask = read<uint8_t>(f, "/universe/mask", H5T_NATIVE_UINT8, d);
  p.first = read<int64_t>(f, "/assets/first", H5T_NATIVE_INT64, d);
  p.last = read<int64_t>(f, "/assets/last", H5T_NATIVE_INT64, d);
  p.periods_per_year = read_double_attr(f, "periods_per_year", 252.0);
  H5Fclose(f);
  return p;
}

VariantTable load_variants(const std::string& path) {
  hid_t f = checked(H5Fopen(path.c_str(), H5F_ACC_RDONLY, H5P_DEFAULT), "open " + path);
  VariantTable vt;
  std::vector<hsize_t> d;
  vt.family = read<int32_t>(f, "/variants/family", H5T_NATIVE_INT32, d);
  vt.params = read<double>(f, "/variants/params", H5T_NATIVE_DOUBLE, d);
  if (d.size() != 2 || d[1] != 4) throw std::runtime_error("variants/params must be [V, 4]");
  vt.mode = read<int32_t>(f, "/variants/mode", H5T_NATIVE_INT32, d);
  H5Fclose(f);
  return vt;
}

void save_results(const std::string& path, const Results& r, const VariantTable& vt,
                  const std::string& metadata_json) {
  hid_t f = checked(H5Fcreate(path.c_str(), H5F_ACC_TRUNC, H5P_DEFAULT, H5P_DEFAULT), "create " + path);
  const hsize_t V = r.V, T = r.T, A = r.A, S = r.S;
  write_int_attr(f, "schema_version", 1);
  write_string_attr(f, "run_metadata", metadata_json);
  write(f, "/portfolio/returns", H5T_NATIVE_DOUBLE, {V, T}, r.portfolio.data());
  write(f, "/blocks/sum", H5T_NATIVE_DOUBLE, {V, A, S}, r.bsum.data());
  write(f, "/blocks/sumsq", H5T_NATIVE_DOUBLE, {V, A, S}, r.bsq.data());
  write(f, "/blocks/count", H5T_NATIVE_INT64, {A, S}, r.bcount.data());
  write(f, "/blocks/edges", H5T_NATIVE_INT64, {S + 1}, r.edges.data());
  write(f, "/variants/family", H5T_NATIVE_INT32, {V}, vt.family.data());
  write(f, "/variants/params", H5T_NATIVE_DOUBLE, {V, 4}, vt.params.data());
  write(f, "/variants/mode", H5T_NATIVE_INT32, {V}, vt.mode.data());
  H5Fclose(f);
}

}  // namespace hpcta
