// Unit tests of the certificate checker that need no files: SHA-256 against
// the published FIPS 180-2 / NIST example vectors, keys of 5.5.2, the text
// line splitter, the graph reader, the fake table and the predicate foglia(q)
// of 3.3. The corpus of CERTIFICATI.md 8 is run by tests/cert_corpus.cpp.
#include "dama_verify/cert.hpp"

#include <ostream>

namespace dv::cert {

namespace {

class Check {
public:
    explicit Check(std::ostream& log) : log_(log) {}
    void operator()(bool ok, const std::string& what) {
        if (!ok) {
            ++failures_;
            log_ << "FAIL (cert): " << what << '\n';
        }
    }
    int failures() const { return failures_; }

private:
    std::ostream& log_;
    int failures_ = 0;
};

void test_sha256(Check& check) {
    struct Vector {
        std::string message;
        const char* digest;
    };
    const Vector vectors[] = {
        {"", "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"},
        {"abc", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"},
        {"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq",
         "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1"},
        {"abcdefghbcdefghicdefghijdefghijkefghijklfghijklmghijklmnhijklmnoijklmnopjklmnopqklmnopqrlmnopqrsmnopqrstnopqrstu",
         "cf5b16a778af8380036ce59e7b0492370b249b11e8f07a51afac45037afee9d1"},
        {std::string(1000000, 'a'), "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0"},
    };
    for (const Vector& v : vectors) {
        check(to_hex(sha256(v.message)) == v.digest, "sha256 vector of length " + std::to_string(v.message.size()));
    }
    // Incremental updates with awkward chunk sizes give the same digest.
    const std::string& big = vectors[4].message;
    for (std::size_t chunk : {1u, 3u, 55u, 56u, 63u, 64u, 65u, 1000u}) {
        Sha256 h;
        for (std::size_t i = 0; i < big.size(); i += chunk) h.update(std::string_view(big).substr(i, chunk));
        check(to_hex(h.finish()) == vectors[4].digest, "sha256 incremental, chunk " + std::to_string(chunk));
    }
    // Message lengths around the padding boundary (55, 56, 64 bytes) agree
    // between one-shot and byte-by-byte hashing.
    for (std::size_t n = 50; n <= 130; ++n) {
        const std::string m(n, 'x');
        Sha256 h;
        for (char ch : m) h.update(&ch, 1);
        check(h.finish() == sha256(m), "sha256 padding, length " + std::to_string(n));
    }
    Digest d{};
    check(parse_hex_digest(vectors[1].digest, d) && to_hex(d) == vectors[1].digest, "hex round trip");
    check(!parse_hex_digest("BA7816BF8F01CFEA414140DE5DAE2223B00361A396177A9CB410FF61F20015AD", d), "uppercase hex refused");
    check(!parse_hex_digest("abc", d), "short hex refused");
    check(normalize_crlf("a\r\nb\rc\n\r\n") == "a\nb\rc\n\n", "CR LF normalisation");
}

void test_keys(Check& check) {
    Position p;
    parse_fen("B:W30:BK22,K27", p);
    const NodeKey k = encode_key(p);
    // tratto 1; white 2^29; black 2^21 | 2^26; kings the same.
    const std::string expected("\x01\x20\x00\x00\x00\x04\x20\x00\x00\x04\x20\x00\x00", 13);
    check(k == expected, "key of B:W30:BK22,K27");
    Position q;
    check(decode_key(k, q) && q == p, "key round trip");
    NodeKey bad = k;
    bad[0] = 2;
    check(!decode_key(bad, q), "tratto 2 refused");
    bad = k;
    bad[1] = 0x00;
    bad[4] = 0x01;  // white man on square 1
    bad[9] = 0x04;
    bad[10] = 0x20;
    bad[12] = 0x00;
    check(!decode_key(bad, q), "white man on 1 refused");
    bad = k;
    bad[5] = 0x20;  // black overlaps white on 30
    check(!decode_key(bad, q), "overlapping colours refused");
    bad = k;
    bad[12] = 0x01;  // king on square 1 without a piece
    check(!decode_key(bad, q), "king without piece refused");
    check(!decode_key(std::string(12, '\0'), q), "short key refused");
    check(decode_key(std::string(13, '\0'), q), "W:W:B is a valid key");
    // Key order = numeric order of (tratto, white, black, kings).
    Position a, b;
    parse_fen("B:W26:BK22", a);
    parse_fen("B:W27:BK22", b);
    check(key_less(encode_key(a), encode_key(b)), "key order 26 < 27");
}

void test_text_lines(Check& check) {
    const auto lines = split_text_lines("A b\t c # comment\r\n\n  # only comment\nX\rY\nlast");
    check(lines.size() == 3, "split: three logical lines");
    if (lines.size() == 3) {
        check(lines[0].tokens == std::vector<std::string>{"A", "b", "c"} && lines[0].number == 1, "split: tokens");
        check(!lines[1].error.empty() && lines[1].number == 4, "split: bare CR is an error");
        check(lines[2].tokens == std::vector<std::string>{"last"}, "split: last line without LF");
    }
    check(is_id("a") && is_id("g01c1") && is_id("x_9"), "ids accepted");
    check(!is_id("") && !is_id("1a") && !is_id("A") && !is_id("a-b") && !is_id(std::string(33, 'a')), "ids refused");
}

std::string graph_error(const std::string& text) {
    try {
        parse_graph(text);
    } catch (const Violation& v) {
        return v.code;
    }
    return "";
}

void test_graph(Check& check) {
    const std::string ok = "GRAFO 1\nnodo a W -> a b\nnodo b B ->\ndb b V cert\nfine\n";
    check(graph_error(ok).empty(), "graph accepted");
    const std::unique_ptr<Instance> g = parse_graph(ok);
    std::vector<NodeKey> s;
    g->successors("a", s);
    check(s == std::vector<NodeKey>{"a", "b"}, "graph successors in line order");
    check(g->side("b") == Player::B, "graph side");
    const LeafAnswer l = g->leaf("b");
    check(l.leaf && l.value == Value::V && l.certified, "graph db line");
    check(!g->leaf("a").leaf, "graph node without db is NON_FOGLIA");
    for (const std::string& bad : {
             std::string("GRAFO 2\nfine\n"),
             std::string("GRAFO 1\nnodo a W -> b\nfine\n"),            // undeclared successor
             std::string("GRAFO 1\nnodo a W -> a a\nfine\n"),          // repeated successor
             std::string("GRAFO 1\nnodo a W ->\nnodo a B ->\nfine\n"),  // node twice
             std::string("GRAFO 1\nnodo a X ->\nfine\n"),
             std::string("GRAFO 1\nnodo a W\nfine\n"),
             std::string("GRAFO 1\nnodo a W ->\ndb a P\ndb a S\nfine\n"),
             std::string("GRAFO 1\nnodo a W ->\ndb a fuori cert\nfine\n"),
             std::string("GRAFO 1\nnodo a W ->\n"),                    // no fine
             std::string("GRAFO 1\nnodo a W ->\nfine\nnodo b W ->\n"),
             std::string("GRAFO 1\nnodo A W ->\nfine\n"),
         }) {
        check(graph_error(bad) == "E_GRAFO_MALFORMATO", "graph refused: " + bad);
    }
}

void test_dama_leaf(Check& check) {
    const std::string table = "TABELLA-FINTA 1\ncopertura 1\nW:WK14:B13 V cert\nB:WK14:B10 P\nB:W30:BK22,K27 V\nfine\n";
    std::unique_ptr<Instance> d = make_dama_instance(parse_fake_table(table));
    check(d->loaded_db().kind == DbKind::Finta && d->loaded_db().hash == sha256(table), "fake table identity");
    NodeKey k;
    check(d->parse_node("W:WK14:B13", k), "canonical FEN accepted");
    check(!d->parse_node("W:W30:BK27,K26", k), "non canonical FEN refused");
    check(!d->parse_node("[FEN \"W:WK14:B13\"]", k), "wrapped FEN refused");
    check(!d->parse_node("W:W1:B13", k), "invalid FEN refused");
    d->parse_node("W:WK14:B13", k);
    LeafAnswer a = d->leaf(k);
    check(a.leaf && a.value == Value::V && a.certified, "R3 position is a certified leaf of T1");
    d->parse_node("B:WK14:B10", k);
    a = d->leaf(k);
    check(!a.leaf && a.reason == "l'altro giocatore avrebbe una presa", "R4 position: the other side would capture");
    d->parse_node("B:W30:BK22,K27", k);
    a = d->leaf(k);
    check(!a.leaf && a.reason == "materiale o tratto non coperto", "R5 position: material not covered");
    std::vector<NodeKey> s;
    d->parse_node("W:W30:BK22", k);
    d->successors(k, s);
    check(s.size() == 2 && d->show(s[0]) == "B:W26:BK22" && d->show(s[1]) == "B:W27:BK22", "dama successors in key order");
    for (const std::string& bad : {std::string("TABELLA-FINTA 1\ncopertura 1\nW:W14:B13 X\nfine\n"),
                                   std::string("TABELLA-FINTA 1\ncopertura 1\nW:W14:B13 V\nW:W14:B13 P\nfine\n"),
                                   std::string("TABELLA-FINTA 1\ncopertura 01\nfine\n"),
                                   std::string("TABELLA-FINTA 1\ncopertura 1\nW:W14,13:B5 V\nfine\n")}) {
        bool refused = false;
        try {
            parse_fake_table(bad);
        } catch (const UsageError&) {
            refused = true;
        }
        check(refused, "fake table refused: " + bad);
    }
}

}  // namespace

int run_cert_selftest(std::ostream& log) {
    Check check(log);
    test_sha256(check);
    test_keys(check);
    test_text_lines(check);
    test_graph(check);
    test_dama_leaf(check);
    log << "cert selftest: " << (check.failures() == 0 ? "OK" : "FAILED") << '\n';
    return check.failures();
}

}  // namespace dv::cert
