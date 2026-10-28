#pragma once
// Run metadata as JSON (ENGINE.md §10). A tiny writer is enough: objects and arrays of objects.

#include <map>
#include <sstream>
#include <string>
#include <vector>

namespace hpcta {

class Json {
 public:
  Json& str(const std::string& k, const std::string& v) { return raw(k, quote(v)); }
  Json& num(const std::string& k, double v);
  Json& integer(const std::string& k, long long v) { return raw(k, std::to_string(v)); }
  Json& boolean(const std::string& k, bool v) { return raw(k, v ? "true" : "false"); }
  Json& object(const std::string& k, const Json& v) { return raw(k, v.dump()); }
  Json& array(const std::string& k, const std::vector<Json>& v) {
    std::string s = "[";
    for (size_t i = 0; i < v.size(); ++i) s += (i ? ", " : "") + v[i].dump();
    return raw(k, s + "]");
  }
  Json& raw(const std::string& k, const std::string& json_value) {
    items_.emplace_back(k, json_value);
    return *this;
  }
  std::string dump() const;
  static std::string quote(const std::string& s);

 private:
  std::vector<std::pair<std::string, std::string>> items_;
};

// Fields every implementation records: git, host, command line, environment, build info.
Json common_metadata(const std::string& implementation, int argc, char** argv);
std::string now_utc();

}  // namespace hpcta
