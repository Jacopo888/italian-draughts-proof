#include "stats.hpp"

#include <fstream>
#include <sstream>

namespace solver {

std::string Stats::text(bool with_times) const {
    std::ostringstream o;
    o << "STATISTICHE-RISOLUTORE 1\n";
#define SOLVER_OUT(n)                                                    \
    if (with_times || std::string_view(#n).substr(0, 6) != "tempo_") \
        o << #n << ' ' << n << '\n';
    SOLVER_COUNTERS(SOLVER_OUT)
#undef SOLVER_OUT
    o << "certificato_impronta " << certificato_impronta << '\n';
    std::string body = o.str();
    return body + "impronta " + sha256_hex(body) + "\n";
}

void Stats::component(u64 size) {
    ++archivio_componenti;
    if (size > archivio_componente_max) archivio_componente_max = size;
    if (size <= 1) ++archivio_componenti_1;
    else if (size <= 2) ++archivio_componenti_2;
    else if (size <= 4) ++archivio_componenti_3_4;
    else if (size <= 8) ++archivio_componenti_5_8;
    else if (size <= 16) ++archivio_componenti_9_16;
    else if (size <= 32) ++archivio_componenti_17_32;
    else if (size <= 64) ++archivio_componenti_33_64;
    else if (size <= 128) ++archivio_componenti_65_128;
    else if (size <= 256) ++archivio_componenti_129_256;
    else if (size <= 512) ++archivio_componenti_257_512;
    else if (size <= 1024) ++archivio_componenti_513_1024;
    else ++archivio_componenti_oltre_1024;
}

u64 peak_rss_bytes() {
    std::ifstream in("/proc/self/status");
    std::string line;
    while (std::getline(in, line)) {
        if (line.rfind("VmHWM:", 0) == 0) {
            std::istringstream ss(line.substr(6));
            u64 kb = 0;
            ss >> kb;
            return kb * 1024;
        }
    }
    return 0;
}

}  // namespace solver
