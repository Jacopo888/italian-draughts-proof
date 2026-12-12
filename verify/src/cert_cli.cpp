// Command-line subcommands of the certificate checker.
//
//   dama_verify cert --richiesta <NON_PERDE|PERDE> <W|B> <radice>
//                    [--grafo <file>] [--db <kingsrow2|finta> <percorso>]
//                    [--pacchetto <cartella>] [--registro <file>] [--aperti]
//                    [--memoria <MiB>] [--fusione] <certificato>       (CERTIFICATI.md 7.3)
//   dama_verify converti <ingresso> <uscita>   text <-> binary, direction from the input
//   dama_verify impronta <file>                content hash (5.1) of a certificate or table
//   dama_verify impronta-regole                rules hash embedded in this executable
//
// Output of `cert` (7.3): `VALIDO`, then `PREMESSA` lines (sorted, unique),
// `AVVISO` and `INFO` lines; or one line
// `NON_VALIDO <codice> <certificato> <nodo> [<dettaglio>]`.
// Exit codes: 0 valid, 1 not valid, 2 usage / unreadable file /
// E_GRAFO_MALFORMATO, 3 E_INTERNO.
// Not implemented (4.6, 5.6 point 3): --registro, --aperti, --fusione.
// They fail with "non implementato" and exit code 2.
// --db kingsrow2 <dir> opens the Kingsrow database with egdb_raw/ (kingsrow2.hpp).
#include "dama_verify/cert.hpp"
#include "dama_verify/kingsrow2.hpp"

#include <algorithm>
#include <filesystem>
#include <fstream>
#include <ostream>

#include "dama_verify/rules_hash.hpp"  // generated at build time from docs/REGOLE.md

namespace dv::cert {

Digest rules_hash() {
    Digest d{};
    parse_hex_digest(kRulesHashHex, d);
    return d;
}

namespace {

void print_violation(std::ostream& out, const Violation& v) {
    out << "NON_VALIDO " << v.code << ' ' << (v.cert.empty() ? "-" : v.cert) << ' ' << (v.node.empty() ? "-" : v.node);
    if (!v.detail.empty()) out << ' ' << v.detail;
    out << '\n';
}

std::uint64_t parse_mib(const std::string& s) {
    if (s.empty() || s.size() > 9 || s.find_first_not_of("0123456789") != std::string::npos) {
        usage_error("--memoria: atteso un intero di MiB");
    }
    const std::uint64_t v = std::stoull(s);
    if (v == 0) usage_error("--memoria: almeno 1 MiB");
    return v << 20;
}

void write_file(const std::string& path, const std::string& bytes) {
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out) usage_error("impossibile scrivere " + path);
    out.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    if (!out) usage_error("errore di scrittura di " + path);
}

bool file_is_binary(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) usage_error("impossibile aprire " + path);
    std::string first(8, '\0');
    in.read(first.data(), 8);
    first.resize(static_cast<std::size_t>(in.gcount()));
    return is_binary_bytes(first);
}

int run_cert(const std::vector<std::string>& args, std::ostream& out) {
    std::string kind_text, goal_text, root_text, graph, db_kind, db_path, package, certificate;
    bool have_request = false;
    std::uint64_t cache_bytes = std::uint64_t{256} << 20;
    for (std::size_t i = 0; i < args.size(); ++i) {
        const std::string& a = args[i];
        auto value = [&](std::size_t count) {
            if (i + count >= args.size()) usage_error(a + ": argomenti mancanti");
        };
        if (a == "--richiesta") {
            value(3);
            kind_text = args[i + 1];
            goal_text = args[i + 2];
            root_text = args[i + 3];
            have_request = true;
            i += 3;
        } else if (a == "--grafo") {
            value(1);
            graph = args[++i];
        } else if (a == "--db") {
            value(2);
            db_kind = args[i + 1];
            db_path = args[i + 2];
            i += 2;
        } else if (a == "--pacchetto") {
            value(1);
            package = args[++i];
        } else if (a == "--memoria") {
            value(1);
            cache_bytes = parse_mib(args[++i]);
        } else if (a == "--registro" || a == "--aperti" || a == "--fusione") {
            usage_error(a + ": non implementato (modalita' prevista da CERTIFICATI.md 4.6 / 5.6, non ancora realizzata)");
        } else if (!a.empty() && a[0] == '-') {
            usage_error("opzione sconosciuta: " + a);
        } else {
            if (!certificate.empty()) usage_error("un solo certificato principale");
            certificate = a;
        }
    }
    if (!have_request) usage_error("manca --richiesta <NON_PERDE|PERDE> <W|B> <radice>");
    if (certificate.empty()) usage_error("manca il certificato");

    Request req;
    if (kind_text == "NON_PERDE") req.kind = Kind::NonPerde;
    else if (kind_text == "PERDE") req.kind = Kind::Perde;
    else usage_error("tipo richiesto non valido: " + kind_text);
    if (goal_text == "W") req.goal = Player::W;
    else if (goal_text == "B") req.goal = Player::B;
    else usage_error("obiettivo richiesto non valido: " + goal_text);

    // The instance: first of all the graph is read (7.1).
    std::unique_ptr<Instance> inst;
    if (!graph.empty()) {
        if (!db_kind.empty()) usage_error("--db non si usa con --grafo (il database del grafo sono le righe db)");
        try {
            inst = load_graph(graph);
        } catch (const Violation& v) {
            Violation w = v;
            w.cert = "-";
            print_violation(out, w);
            return 2;
        }
    } else {
        std::unique_ptr<RawReader> db;
        if (db_kind == "finta") {
            db = load_fake_table(db_path);
        } else if (db_kind == "kingsrow2") {
            db = open_kingsrow2(db_path);  // egdb_raw/ via cert_kingsrow2.cpp
        } else if (!db_kind.empty()) {
            usage_error("tipo di database sconosciuto: " + db_kind);
        }
        inst = make_dama_instance(std::move(db));
    }

    // 9.4: the requested root is read like any FEN of INTERFACCIA_CLI.md and
    // put in canonical form; the declared root (text) must equal that form.
    if (inst->is_dama()) {
        Position p;
        if (parse_fen(root_text, p)) root_text = to_fen(p);
    }
    req.root_text = root_text;
    if (!inst->parse_node(root_text, req.root)) usage_error("radice richiesta non valida (id dichiarato o FEN): " + root_text);

    std::vector<std::string> files;
    if (!package.empty()) {
        std::error_code ec;
        if (!std::filesystem::is_directory(package, ec)) usage_error("--pacchetto: cartella non trovata: " + package);
        for (const auto& entry : std::filesystem::directory_iterator(package, ec)) {
            if (entry.is_regular_file()) files.push_back(entry.path().string());
        }
        if (ec) usage_error("--pacchetto: lettura della cartella non riuscita");
        std::sort(files.begin(), files.end());
    }

    const Outcome o = check(*inst, req, certificate, files, cache_bytes);
    if (!o.valid) {
        print_violation(out, o.violation);
        return o.violation.code == "E_INTERNO" ? 3 : 1;
    }
    out << "VALIDO\n";
    for (const std::string& l : o.premises) out << l << '\n';
    for (const std::string& l : o.warnings) out << l << '\n';
    for (const std::string& l : o.infos) out << l << '\n';
    return 0;
}

}  // namespace

int cert_command(const std::vector<std::string>& args, std::ostream& out, std::ostream& err) {
    try {
        return run_cert(args, out);
    } catch (const UsageError& e) {
        err << "errore: " << e.message << '\n';
        return 2;
    } catch (const Violation& v) {  // should not happen: check() catches them
        print_violation(out, v);
        return 3;
    } catch (const std::exception& e) {
        out << "NON_VALIDO E_INTERNO - - " << e.what() << '\n';
        return 3;
    }
}

// converti <ingresso> <uscita>: a binary input becomes text, a text input
// (dama instance) becomes binary. The input is read with the same strict
// readers as the checker, so only well-formed files are converted.
int convert_command(const std::vector<std::string>& args, std::ostream& out, std::ostream& err) {
    try {
        if (args.size() != 2) usage_error("uso: dama_verify converti <ingresso> <uscita>");
        std::unique_ptr<Instance> dama = make_dama_instance(nullptr);
        BlockCache cache(std::uint64_t{64} << 20);
        std::string result;
        try {
            if (file_is_binary(args[0])) {
                std::unique_ptr<Certificate> c = open_binary_certificate(args[0], cache);
                result = write_text(read_content(*c, *dama), *dama);
            } else {
                const std::string bytes = read_file(args[0]);
                std::unique_ptr<Certificate> probe = make_text_certificate(args[0], bytes);
                probe->read_header(*dama);
                if (!probe->header().dama) usage_error("il formato binario esiste solo per l'istanza dama (5.5)");
                std::unique_ptr<Certificate> c = make_text_certificate(args[0], bytes);
                result = write_binary(read_content(*c, *dama));
            }
        } catch (const Violation& v) {
            usage_error("certificato non convertibile: " + v.code + " " + v.node + " " + v.detail);
        }
        write_file(args[1], result);
        out << to_hex(file_content_hash(args[1])) << '\n';
        return 0;
    } catch (const UsageError& e) {
        err << "errore: " << e.message << '\n';
        return 2;
    }
}

// impronta <file>: the content hash of 5.1. For a binary file the final field
// is printed after checking it against the bytes that precede it.
int hash_command(const std::vector<std::string>& args, std::ostream& out, std::ostream& err) {
    try {
        if (args.size() != 1) usage_error("uso: dama_verify impronta <file>");
        const Digest d = file_content_hash(args[0]);
        if (file_is_binary(args[0])) {
            std::ifstream in(args[0], std::ios::binary | std::ios::ate);
            const auto size = static_cast<std::uint64_t>(in.tellg());
            in.seekg(0);
            if (size < 40) usage_error("file binario troncato");
            Sha256 h;
            std::vector<char> buf(1 << 20);
            std::uint64_t left = size - 32;  // every byte before the final field
            while (left > 0 && in) {
                const std::size_t n = static_cast<std::size_t>(std::min<std::uint64_t>(left, buf.size()));
                in.read(buf.data(), static_cast<std::streamsize>(n));
                h.update(buf.data(), static_cast<std::size_t>(in.gcount()));
                left -= static_cast<std::uint64_t>(in.gcount());
            }
            if (left != 0 || h.finish() != d) usage_error("il campo finale non corrisponde ai byte del file");
        }
        out << to_hex(d) << '\n';
        return 0;
    } catch (const UsageError& e) {
        err << "errore: " << e.message << '\n';
        return 2;
    }
}

int rules_hash_command(const std::vector<std::string>& args, std::ostream& out, std::ostream& err) {
    if (!args.empty()) {
        err << "uso: dama_verify impronta-regole\n";
        return 2;
    }
    out << to_hex(rules_hash()) << '\n';
    return 0;
}

}  // namespace dv::cert
