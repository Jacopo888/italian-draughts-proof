#include "common.hpp"

#include "egdb_raw/format.hpp"
#ifdef SOLVER_HASH_ZOBRIST
#include "dama/solver.hpp"
#endif

#include <cstdio>
#include <fcntl.h>
#include <fstream>
#include <sstream>
#include <unistd.h>

namespace solver {

#ifdef SOLVER_HASH_ZOBRIST
std::uint64_t zobrist_key_hash(const Key& k) {
    dama::Position p;
    p.white = k.white;
    p.black = k.black;
    p.kings = k.kings;
    p.side = k.side;
    return dama::solver_context(p).hash;
}
#endif

std::array<std::uint8_t, 13> Key::bytes() const {
    std::array<std::uint8_t, 13> b{};
    b[0] = side;
    auto put = [&](int off, std::uint32_t v) {
        b[off] = std::uint8_t(v >> 24);
        b[off + 1] = std::uint8_t(v >> 16);
        b[off + 2] = std::uint8_t(v >> 8);
        b[off + 3] = std::uint8_t(v);
    };
    put(1, white);
    put(5, black);
    put(9, kings);
    return b;
}

Key Key::from_bytes(const std::uint8_t* p) {
    auto get = [&](int off) {
        return (std::uint32_t(p[off]) << 24) | (std::uint32_t(p[off + 1]) << 16) |
               (std::uint32_t(p[off + 2]) << 8) | std::uint32_t(p[off + 3]);
    };
    Key k;
    k.side = p[0];
    k.white = get(1);
    k.black = get(5);
    k.kings = get(9);
    return k;
}

const char* reason_name(Reason r) {
    switch (r) {
        case Reason::Nessuno: return "-";
        case Reason::PresaAlTratto: return "presa_al_tratto";
        case Reason::PresaAvversaria: return "presa_avversaria";
        case Reason::SenzaPezzi: return "senza_pezzi";
        case Reason::Ablazione: return "ablazione";
        case Reason::NonCoperta: return "non_coperta";
        case Reason::Sconosciuto: return "sconosciuto";
        case Reason::Altro: return "altro";
        case Reason::Count: break;
    }
    return "?";
}

std::string class_text(const Classification& c) {
    switch (c.kind) {
        case ClassKind::SenzaMosse: return "SENZA_MOSSE";
        case ClassKind::Foglia: return std::string("FOGLIA ") + val_char(c.value) + (c.cert ? " cert" : " -");
        case ClassKind::NonFoglia: return std::string("NON_FOGLIA ") + reason_name(c.reason);
    }
    return "?";
}

std::string to_hex(const std::uint8_t* p, std::size_t n) {
    static const char* d = "0123456789abcdef";
    std::string s(2 * n, '0');
    for (std::size_t i = 0; i < n; ++i) {
        s[2 * i] = d[p[i] >> 4];
        s[2 * i + 1] = d[p[i] & 15];
    }
    return s;
}

bool from_hex(std::string_view s, std::uint8_t* out, std::size_t n) {
    if (s.size() != 2 * n) return false;
    auto v = [](char c) -> int {
        if (c >= '0' && c <= '9') return c - '0';
        if (c >= 'a' && c <= 'f') return c - 'a' + 10;
        return -1;
    };
    for (std::size_t i = 0; i < n; ++i) {
        int a = v(s[2 * i]), b = v(s[2 * i + 1]);
        if (a < 0 || b < 0) return false;
        out[i] = std::uint8_t(a * 16 + b);
    }
    return true;
}

std::array<std::uint8_t, 32> sha256(std::string_view bytes) {
    egdb_raw::format::Sha256 h;
    h.update(bytes.data(), bytes.size());
    return h.finish();
}

std::string sha256_hex(std::string_view bytes) { return to_hex(sha256(bytes)); }

std::string normalize_crlf(std::string_view raw) {
    std::string norm;
    norm.reserve(raw.size());
    for (std::size_t i = 0; i < raw.size(); ++i) {
        if (raw[i] == '\r' && i + 1 < raw.size() && raw[i + 1] == '\n') continue;
        norm.push_back(raw[i]);
    }
    return norm;
}

std::string read_file(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) throw std::runtime_error("impossibile leggere " + path);
    std::ostringstream ss;
    ss << in.rdbuf();
    return ss.str();
}

namespace {
std::uint64_t g_fsync_micros = 0;
}
std::uint64_t fsync_micros() { return g_fsync_micros; }

void write_file_atomic(const std::string& path, std::string_view content) {
    const std::string tmp = path + ".tmp";
    int fd = ::open(tmp.c_str(), O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0) throw std::runtime_error("impossibile scrivere " + tmp);
    std::size_t done = 0;
    while (done < content.size()) {
        ssize_t w = ::write(fd, content.data() + done, content.size() - done);
        if (w <= 0) {
            ::close(fd);
            throw std::runtime_error("errore di scrittura su " + tmp);
        }
        done += std::size_t(w);
    }
    const auto t0 = std::chrono::steady_clock::now();
    ::fsync(fd);
    g_fsync_micros += std::uint64_t(
        std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now() - t0).count());
    ::close(fd);
    if (std::rename(tmp.c_str(), path.c_str()) != 0) throw std::runtime_error("rinomina fallita: " + path);
}

std::vector<TextLine> split_lines(std::string_view text) {
    std::vector<TextLine> out;
    std::size_t pos = 0;
    int number = 0;
    while (pos < text.size()) {
        ++number;
        std::size_t end = text.find('\n', pos);
        bool lf = end != std::string_view::npos;
        if (!lf) end = text.size();
        std::string_view raw = text.substr(pos, end - pos);
        pos = end + 1;
        if (lf && !raw.empty() && raw.back() == '\r') raw.remove_suffix(1);
        std::size_t cut = raw.find('#');
        if (cut != std::string_view::npos) raw = raw.substr(0, cut);
        TextLine l;
        l.number = number;
        std::string cur;
        for (char c : raw) {
            if (c == ' ' || c == '\t') {
                if (!cur.empty()) l.tok.push_back(cur), cur.clear();
            } else {
                cur.push_back(c);
            }
        }
        if (!cur.empty()) l.tok.push_back(cur);
        if (!l.tok.empty()) out.push_back(std::move(l));
    }
    return out;
}

}  // namespace solver
