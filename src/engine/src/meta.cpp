#include "hpcta/meta.hpp"

#include <unistd.h>

#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <iomanip>

#include "hpcta/buildinfo.hpp"

extern char** environ;

namespace hpcta {

Json& Json::num(const std::string& k, double v) {
  if (!std::isfinite(v)) return raw(k, "null");
  std::ostringstream os;
  os << std::setprecision(17) << v;
  return raw(k, os.str());
}

std::string Json::quote(const std::string& s) {
  std::ostringstream os;
  os << '"';
  for (unsigned char c : s) {
    switch (c) {
      case '"': os << "\\\""; break;
      case '\\': os << "\\\\"; break;
      case '\n': os << "\\n"; break;
      case '\t': os << "\\t"; break;
      default:
        if (c < 0x20) os << "\\u" << std::hex << std::setw(4) << std::setfill('0') << int(c) << std::dec;
        else os << c;
    }
  }
  os << '"';
  return os.str();
}

std::string Json::dump() const {
  std::string out = "{";
  for (size_t i = 0; i < items_.size(); ++i) {
    if (i) out += ", ";
    out += quote(items_[i].first) + ": " + items_[i].second;
  }
  return out + "}";
}

std::string now_utc() {
  std::time_t t = std::time(nullptr);
  char buf[32];
  std::strftime(buf, sizeof buf, "%Y-%m-%dT%H:%M:%S+00:00", std::gmtime(&t));
  return buf;
}

namespace {
std::string shell(const std::string& cmd) {
  std::array<char, 256> buf{};
  std::string out;
  if (FILE* p = popen(cmd.c_str(), "r")) {
    while (fgets(buf.data(), buf.size(), p)) out += buf.data();
    pclose(p);
  }
  while (!out.empty() && (out.back() == '\n' || out.back() == ' ')) out.pop_back();
  return out;
}
}  // namespace

Json common_metadata(const std::string& implementation, int argc, char** argv) {
  const char* root = std::getenv("HPCTA_ROOT");
  const std::string git = std::string("git -C '") + (root ? root : ".") + "' ";
  char host[256] = {0};
  gethostname(host, sizeof host - 1);
  std::string cmd;
  for (int i = 0; i < argc; ++i) cmd += (i ? " " : "") + std::string(argv[i]);

  Json env;
  for (char** e = environ; *e; ++e) {
    std::string kv(*e);
    auto eq = kv.find('=');
    std::string k = kv.substr(0, eq);
    if (k.rfind("SLURM_", 0) == 0 || k.rfind("OMP_", 0) == 0 || k.rfind("OMPI_MCA_", 0) == 0 || k == "LOADEDMODULES")
      env.str(k, kv.substr(eq + 1));
  }
  Json m;
  m.str("implementation", implementation)
      .str("git_sha", shell(git + "rev-parse HEAD 2>/dev/null"))
      .boolean("git_dirty", !shell(git + "status --porcelain --untracked-files=no 2>/dev/null").empty())
      .str("hostname", host)
      .str("command", cmd)
      .str("version", build::version)
      .str("compiler", build::compiler)
      .str("build_type", build::build_type)
      .str("cxx_flags", build::cxx_flags)
      .str("hdf5", build::hdf5_version)
      .object("env", env)
      .str("started", now_utc());
  return m;
}

}  // namespace hpcta
