#pragma once

#include <ostream>

namespace dama {

// Runs every internal test. Writes a report to `log` and returns the
// number of failed checks (0 = all passed).
int run_selftest(std::ostream& log);

}  // namespace dama
