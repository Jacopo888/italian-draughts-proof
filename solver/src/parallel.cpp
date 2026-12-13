#include "parallel.hpp"
#include "par_util.hpp"
#include "tratto.hpp"

#include <algorithm>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <limits>
#include <sstream>
#include <sys/mman.h>
#include <thread>
#include <time.h>
#ifdef SOLVER_PAR_PROFILE
#include <cstdio>
#endif

namespace solver {
namespace {
struct YieldTask {};
struct ChoiceChanged {};
struct RootRecheck {};  // the leader goes back to its root: a split line proved its move
u64 nanos(clockid_t clock) {
    timespec t{};
    if (clock_gettime(clock, &t)) throw InternalError("clock_gettime failed");
    return u64(t.tv_sec) * 1000000000 + t.tv_nsec;
}
std::uint32_t advance(std::uint32_t& revision) {
    if (revision == UINT32_MAX) throw InternalError("parallel TT revision exhausted");
    return ++revision;
}
}
thread_local ParallelTeam::Worker* ParallelTeam::current_ = nullptr;

ParallelTeam::ParallelTeam(Session& main) : main_(main), local_cfg_(main.cfg) {
    if (const char* v = std::getenv("DAMA_PORTATA_BIGLIETTI"))
        levers_.ticket_block = u64(std::max(1LL, std::atoll(v)));
    if (const char* v = std::getenv("DAMA_PORTATA_OCCUPAZIONE")) levers_.shard_occupancy = *v == '1';
    if (const char* v = std::getenv("DAMA_PORTATA_PREFETCH_ARCHIVIO")) levers_.archive_prefetch = *v == '1';
    if (const char* v = std::getenv("DAMA_PORTATA_CFG_PROPRIA")) levers_.own_config = *v == '1';
    if (const char* v = std::getenv("DAMA_SATURA_RIMPIAZZO")) levers_.keep_expanded = *v == '1';
#ifdef SOLVER_VERSIONED_RECORDS
    if (const char* v = std::getenv("DAMA_TT_BUCKET_GATE")) levers_.bucket_gate = *v == '1';
#endif
    // Each MID frame carries its own entry. No second working table or DB index.
    local_cfg_.voci_tabella = 4;
    local_cfg_.mib_successori = 0;
    for (unsigned i = 0; i < main.cfg.threads; ++i) {
        workers_.push_back(make_worker(i));
        workers_.back()->available = i != 0;
    }
    ends_ = std::make_unique<std::array<std::atomic<u64>, 2 * EndKinds>[]>(workers_.size());
    // Measurement options of docs/worklog/X_MOVE_RACE.md, on the leader's own session only.
    Session& lead = *workers_.front()->search;
    if (const char* v = std::getenv("DAMA_GARA_RADICE"); v && *v) {
        if (workers_.size() < 2) throw InternalError("DAMA_GARA_RADICE needs a team (--threads >= 2)");
        lead.root_only_ = v;
    }
    if (const char* v = std::getenv("DAMA_GARA_TRACCIA"); v && *v) {
        gara_trace_ = v;
        lead.root_watch_ = true;
    }
    if (const char* v = std::getenv("DAMA_GARA_PASSO")) gara_step_ = std::max(0.1, std::atof(v));
    if (const char* v = std::getenv("DAMA_GARA_DIVISA"); v && *v == '1' && workers_.size() >= 4) {
        if (!lead.root_only_.empty()) throw InternalError("DAMA_GARA_DIVISA and DAMA_GARA_RADICE exclude each other");
        split_.on = true;
        lead.root_watch_ = true;
        auto number = [](const char* name, u64 fallback) {
            const char* x = std::getenv(name);
            return x && *x ? u64(std::atof(x)) : fallback;
        };
        split_.signal = number("DAMA_GARA_SEGNALE", split_.signal);
        split_.review = std::max<u64>(1, number("DAMA_GARA_RIESAME", split_.review));
        split_.extra = unsigned(number("DAMA_GARA_LINEE", split_.extra));
        split_.quota = unsigned(number("DAMA_GARA_QUOTA", split_.quota));
        if (const char* x = std::getenv("DAMA_GARA_FATTORE")) split_.factor = std::atof(x);
        if (const char* x = std::getenv("DAMA_GARA_CATTIVA")) split_.bad = std::atof(x);
        if (const char* x = std::getenv("DAMA_GARA_MORBIDE")) split_.soft = *x != '0';
        if (!split_.quota) split_.quota = std::max<unsigned>(1, unsigned(workers_.size()) / 3);
        if (const char* x = std::getenv("DAMA_GARA_ELENCO"); x && *x) {
            std::ifstream in(x);
            if (!in) throw InternalError(std::string("DAMA_GARA_ELENCO: cannot read ") + x);
            for (std::string line; std::getline(in, line);) {
                while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) line.pop_back();
                if (!line.empty() && line[0] != '#') split_.order.push_back(line);
            }
        }
        // DAMA_GARA_KR=N (measurement option, with DAMA_GARA_ELENCO): the decision comes from the list from
        // the start. The leader searches only the list's first move; the next N-1 listed moves get a line each
        // at the first review (signal 0 unless DAMA_GARA_SEGNALE is given), the team shared in N equal parts;
        // lines are never cancelled for their pn. If the leader's move is refuted, its root opens to every move.
        if (const char* x = std::getenv("DAMA_GARA_KR"); x && *x) {
            // Fewer listed moves than N (an exit with few X moves): as many lines as there are moves; with a
            // single listed move the leader searches it alone, without lines.
            if (std::atoi(x) < 1 || split_.order.empty()) throw InternalError("DAMA_GARA_KR needs N >= 1 and a non-empty DAMA_GARA_ELENCO");
            const unsigned n = std::min<unsigned>(unsigned(std::atoi(x)), unsigned(split_.order.size()));
            lead.root_only_ = split_.order.front();
            split_.extra = n - 1;
            if (!std::getenv("DAMA_GARA_SEGNALE")) split_.signal = 0;
            if (!std::getenv("DAMA_GARA_QUOTA")) split_.quota = std::max<unsigned>(1, unsigned(workers_.size()) / n);
            if (!std::getenv("DAMA_GARA_CATTIVA")) split_.bad = 1e300;
        }
        if (split_.quota * split_.extra >= workers_.size()) throw InternalError("DAMA_GARA_QUOTA leaves no worker to the leader");
        // DAMA_GARA_LIVELLO2=<file>: "node <X node> <root move above it>" then the node's moves (child positions)
        // in Kingsrow's order, one per line. At each listed node whose root move is being searched, a
        // second-level line takes the second move with half of that search's share; the rest of that search keeps
        // the first move there.
        if (const char* x = std::getenv("DAMA_GARA_LIVELLO2"); x && *x) {
            std::ifstream in(x);
            if (!in) throw InternalError(std::string("DAMA_GARA_LIVELLO2: cannot read ") + x);
            for (std::string line; std::getline(in, line);) {
                while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) line.pop_back();
                if (line.empty() || line[0] == '#') continue;
                if (line.rfind("node ", 0) == 0) {
                    std::istringstream words(line.substr(5));
                    std::string node, under;
                    words >> node >> under;
                    Node2 z;
                    if (!main_.inst.parse(node, z.node) || !main_.inst.parse(under, z.under))
                        throw InternalError("DAMA_GARA_LIVELLO2: not a position: " + line);
                    nodes2_.push_back(std::move(z));
                } else if (!nodes2_.empty()) {
                    nodes2_.back().order.push_back(line);
                }
            }
            for (std::size_t i = 0; i < nodes2_.size(); ++i) {
                if (nodes2_[i].order.size() < 2) throw InternalError("DAMA_GARA_LIVELLO2: a node needs two moves");
                if (!main_.inst.parse(nodes2_[i].order[1], nodes2_[i].second_key))
                    throw InternalError("DAMA_GARA_LIVELLO2: not a position: " + nodes2_[i].order[1]);
                nodes2_index_.emplace(nodes2_[i].node, i);
            }
        }
    }
}

// Under scheduler_: workers the live lines other than `line` miss of their shares.
unsigned ParallelTeam::share_missing(unsigned line) const {
    unsigned missing = 0;
    for (std::size_t k = 0; k < lines_.size(); ++k) {
        if (k == line || !lines_[k].live || lines_[k].pending || !lines_[k].wants) continue;
        const unsigned cap = line_cap(unsigned(k));
        if (line_active_[k] < cap) missing += cap - line_active_[k];
    }
    return missing;
}

unsigned ParallelTeam::line_cap(unsigned line) const {
    unsigned base;
    if (line) base = lines_[line].quota;
    else {
        unsigned taken = 0;
        // A line reserves its share only once its search task has been given (not while pending).
        for (std::size_t k = 1; k < lines_.size(); ++k)
            taken += lines_[k].live && !lines_[k].pending && lines_[k].node2 < 0 ? lines_[k].quota : 0;
        base = unsigned(workers_.size()) - taken;
    }
    for (std::size_t k = 1; k < lines_.size(); ++k)  // second-level lines take their share from their parent's
        if (lines_[k].live && !lines_[k].pending && lines_[k].parent == int(line)) base -= std::min(base - 1, lines_[k].quota);
    return base;
}

const std::uint8_t* ParallelTeam::node_mask(const Key& n, const std::vector<Key>& F, unsigned line, std::vector<std::uint8_t>& buf) {
    const auto at = nodes2_index_.find(n);
    if (at == nodes2_index_.end()) return nullptr;
    std::lock_guard lock(root_m_);
    Node2& z = nodes2_[at->second];
    if (!z.sub_live) return nullptr;
    if (z.first < 0) {
        for (std::size_t i = 0; i < F.size(); ++i) {
            const std::string t = current_->view->text(F[i]);
            if (t == z.order[0]) z.first = int(i);
            if (t == z.order[1]) z.second = int(i);
        }
        if (z.first < 0 || z.second < 0) throw InternalError("DAMA_GARA_LIVELLO2: listed move not a move of its node");
    }
    const bool mine = line == unsigned(z.sub);
    if (!mine && z.parent_open) return nullptr;
    buf.assign(F.size(), 0);
    buf[mine ? z.second : z.first] = 1;
    return buf.data();
}

bool ParallelTeam::node_refuted(const Key& n, unsigned line) {
    const auto at = nodes2_index_.find(n);
    if (at == nodes2_index_.end()) return false;
    std::lock_guard lock(root_m_);
    Node2& z = nodes2_[at->second];
    if (z.sub_live && line == unsigned(z.sub)) return true;
    z.parent_open = true;
    return false;
}

// Every 64 expansions of a search, once per new recall: unwind to a recalled node on the path (not the innermost).
void ParallelTeam::check_recall() {
    Session& s = *current_->search;
    std::vector<Key> keys;
    {
        std::lock_guard lock(root_m_);
        keys = recalled_;
        s.recall_seen_ = recall_epoch_.load(std::memory_order_relaxed);
    }
    for (std::size_t i = 0; i + 1 < s.path_.size(); ++i)
        if (std::find(keys.begin(), keys.end(), s.path_[i]) != keys.end()) throw NodeRecall{i};
}

const std::uint8_t* ParallelTeam::root_mask(std::vector<std::uint8_t>& copy) {
    std::lock_guard lock(root_m_);
    if (root_mask_.empty() || std::all_of(root_mask_.begin(), root_mask_.end(), [](auto b) { return b != 0; }))
        return nullptr;
    copy = root_mask_;
    return copy.data();
}

// Under scheduler_: give the pending root lines their search task, one free worker each.
void ParallelTeam::serve_seeds() {
    for (std::size_t k = 1; k < lines_.size() && idle_; ++k) {
        Line& l = lines_[k];
        if (!l.pending || stop_) continue;
        if (claims_.contains(l.child)) continue;  // a task of another line is inside: later
        // A free helper, not a thread parked on a claim: a parked thread would run the search of the move
        // as a relief task, which yields at its first claim.
        auto slot = std::find_if(workers_.begin(), workers_.end(),
                                 [](const auto& w) { return w->available && w->waiting_on == UINT64_MAX; });
        if (slot == workers_.end()) return;
        auto& w = **slot;
        Task t{l.child, next_id_++, 1, 1, {{root_, l.child}}, {l.cancel}};
        t.line = unsigned(k);
        t.seed = true;
        l.seed = t.id;
        l.pending = false;
        claims_.emplace(t.key, t.id);
        ++claim_filter_[key_hash(t.key) % claim_filter_.size()];
        ++line_active_[k];
        w.inbox.emplace(std::move(t));
        w.available = false;
        --idle_;
        w.changed.notify_one();
    }
}

// Under scheduler_, when a task left a worker (end -1: abandoned in an inbox, never run).
void ParallelTeam::task_done(const Task& t, int end) {
    if (t.line >= line_active_.size()) return;
    --line_active_[t.line];
    if (!t.line) return;
    Line& l = lines_[t.line];
    if (t.id != l.seed || !l.live) return;
    if (l.node2 >= 0 && end >= 0 && end != EndYield && end != EndOther) {
        // A second-level line ends: proved (its node is proved: every search holding it goes back to it),
        // refuted or cancelled (the node's mask is lifted).
        l.live = false;
        l.ended = spent_.load(std::memory_order_relaxed);
        l.end = end == EndProved ? "proved" : end == EndDisproved ? "disproved" : end == EndCancelled ? "cancelled" : "stopped";
        std::lock_guard lock(root_m_);
        nodes2_[l.node2].sub_live = false;
        if (end == EndProved) {
            recalled_.push_back(nodes2_[l.node2].node);
            recall_epoch_.fetch_add(1, std::memory_order_relaxed);
            root_recheck_ = true;  // the node may sit right under the leader's root move
            workers_.front()->changed.notify_one();
        }
        return;
    }
    // Abandoned in an inbox, or yielded without a result while the team goes on: the search of the move
    // goes to another worker.
    if (end < 0 || ((end == EndYield || end == EndOther) && !stop_)) { l.pending = true; l.seed = 0; return; }
    l.live = false;
    l.ended = spent_.load(std::memory_order_relaxed);
    l.end = end == EndProved ? "proved" : end == EndDisproved ? "disproved" : end == EndCancelled ? "cancelled" : "stopped";
    if (end == EndProved) {
        root_recheck_ = true;
        workers_.front()->changed.notify_one();  // the leader may sleep on a claim
    }
    else {
        std::lock_guard lock(root_m_);
        if (l.move < root_mask_.size()) root_mask_[l.move] = 1;
    }
}

// Every split_.review tickets from split_.signal on (any worker, from ticket()).
void ParallelTeam::split_review(u64 spent) {
    std::vector<Key> keys;
    std::vector<std::string> texts;
    std::vector<ChildState> seen;
    std::array<LineView, max_lines> views;
    int chosen;
    {
        std::lock_guard lock(root_m_);
        keys = root_keys_;
        texts = root_texts_;
        seen = root_states_;
        chosen = root_chosen_;
        views = line_views_;
    }
    if (keys.empty() || seen.size() != keys.size()) return;
    // Fresh numbers of every root move: archive, then the table, else the leader's last view.
    std::vector<ChildState> now(keys.size());
    for (std::size_t i = 0; i < keys.size(); ++i) {
        const u64 h = key_hash(keys[i]);
        auto& part = shards_[shard(h)];
        auto lock = measured_lock(part.lock, current_->table_lock);
        CompactArchive::Record a;
        if (part.archive.get(keys[i], h, a)) { now[i].kind = a.np ? Kind::Dim : Kind::ConfCerto; continue; }
        TTLocal local;
        auto e = locked_snapshot(keys[i], h, local);
        if (e && e.state() == TTState::Aperto) { now[i].kind = Kind::Aperto; now[i].pn = e.pn(); now[i].dn = e.dn(); }
        else now[i] = seen[i];
        // A move being searched (the leader's, a line's): its entry is old, its search's numbers are live.
        for (const auto& v : views)
            if (v.set && v.move == keys[i] && now[i].kind == Kind::Aperto) { now[i].pn = v.pn; now[i].dn = v.dn; }
    }
    std::lock_guard lock(scheduler_);
    if (stop_) return;
    ++split_reviews_;
    std::vector<std::uint8_t> mask;
    {
        std::lock_guard rl(root_m_);
        if (root_mask_.size() != keys.size()) root_mask_.assign(keys.size(), 1);
        mask = root_mask_;
    }
    auto open = [&](std::size_t i) { return now[i].kind == Kind::Aperto; };
    u64 best_all = INF, best_leader = INF;
    for (std::size_t i = 0; i < now.size(); ++i) {
        if (!open(i)) continue;
        best_all = std::min<u64>(best_all, now[i].pn);
        if (mask[i]) best_leader = std::min<u64>(best_leader, now[i].pn);
    }
    unsigned live = 0;
    for (std::size_t k = 1; k < lines_.size(); ++k) {
        Line& l = lines_[k];
        if (!l.live || l.node2 >= 0) continue;
        // A line falling far behind the leader's best move returns its workers and its move.
        if (open(l.move) && best_leader < INF && double(now[l.move].pn) > split_.bad * double(best_leader)) {
            l.cancel->store(true, std::memory_order_relaxed);
            l.live = false;
            l.pending = false;
            l.ended = spent;
            l.end = "bad";
            mask[l.move] = 1;
            continue;
        }
        ++live;
    }
    // New lines: the strongest open moves the leader is not on, never one given a line before.
    std::vector<std::size_t> candidates;
    for (std::size_t i = 0; i < now.size(); ++i) {
        if (!open(i) || !mask[i] || int(i) == chosen) continue;
        bool before = false;
        for (std::size_t k = 1; k < lines_.size(); ++k) before |= lines_[k].move == i;
        if (!before && (!split_.order.empty() || double(now[i].pn) <= split_.factor * double(best_all)))
            candidates.push_back(i);
    }
    if (split_.order.empty()) {
        std::sort(candidates.begin(), candidates.end(), [&](auto a, auto b) { return now[a].pn < now[b].pn; });
    } else {
        // The external order: listed moves only, in list order.
        auto rank = [&](std::size_t i) {
            const auto at = i < texts.size() ? std::find(split_.order.begin(), split_.order.end(), texts[i]) : split_.order.end();
            return std::size_t(at - split_.order.begin());
        };
        std::erase_if(candidates, [&](auto i) { return rank(i) >= split_.order.size(); });
        std::sort(candidates.begin(), candidates.end(), [&](auto a, auto b) { return rank(a) < rank(b); });
    }
    for (std::size_t i : candidates) {
        if (live >= split_.extra) break;
        Line l;
        l.move = unsigned(i);
        l.child = keys[i];
        l.cancel = std::make_shared<std::atomic<bool>>(false);
        l.live = l.pending = true;
        l.started = spent;
        lines_.push_back(std::move(l));
        line_active_.push_back(0);
        mask[i] = 0;
        ++live;
    }
    for (auto& l : lines_)
        if (l.quota == 0 && l.node2 < 0) l.quota = split_.quota;
    // Second level: a listed node gets its line once a search holds the root move above it.
    for (std::size_t z = 0; z < nodes2_.size(); ++z) {
        bool made = false;
        for (const auto& l : lines_) made |= l.node2 == int(z);
        if (made) continue;
        int parent = -1;
        if (chosen >= 0 && std::size_t(chosen) < keys.size() && keys[chosen] == nodes2_[z].under) parent = 0;
        for (std::size_t k = 1; k < lines_.size() && parent < 0; ++k)
            if (lines_[k].live && lines_[k].node2 < 0 && lines_[k].child == nodes2_[z].under) parent = int(k);
        if (parent < 0) continue;
        Line l;
        l.move = UINT32_MAX;
        // Rooted at the node's second move, not at the node: a task of the parent line often holds the node's
        // claim (the node is a reply donated at the Y node above it).
        l.child = nodes2_[z].second_key;
        l.cancel = std::make_shared<std::atomic<bool>>(false);
        l.live = l.pending = true;
        l.started = spent;
        l.node2 = int(z);
        l.parent = parent;
        // Half of the parent's nominal share (the team in equal parts among the leader and the live root lines,
        // started or not): 28 -> 14 -> 7 with K2.
        unsigned root_lines = 1;
        for (std::size_t k = 1; k < lines_.size(); ++k) root_lines += lines_[k].live && lines_[k].node2 < 0;
        const unsigned nominal = parent == 0 ? unsigned(workers_.size()) / root_lines : lines_[parent].quota;
        l.quota = std::max(1u, nominal / 2);
        lines_.push_back(std::move(l));
        line_active_.push_back(0);
        std::lock_guard rl(root_m_);
        nodes2_[z].sub = int(lines_.size() - 1);
        nodes2_[z].sub_live = true;
    }
    {
        std::lock_guard rl(root_m_);
        root_mask_ = mask;
    }
    serve_seeds();
}


void ParallelTeam::root_numbers(const std::vector<Key>& F, const std::vector<ChildState>& S, int chosen) {
    std::lock_guard lock(root_m_);
    if (root_texts_.size() != F.size()) {
        root_texts_.clear();
        for (const auto& k : F) root_texts_.push_back(current_->view->text(k));
    }
    root_states_.assign(S.begin(), S.end());
    if (root_keys_.size() != F.size()) root_keys_ = F;
    if (chosen != root_chosen_ && root_chosen_ >= 0 && chosen >= 0) ++root_switches_;
    if (chosen >= 0) root_chosen_ = chosen;
    ++root_iterations_;
}

void ParallelTeam::line_numbers(unsigned line, const Key& move, u64 pn, u64 dn) {
    if (line >= max_lines) return;
    std::lock_guard lock(root_m_);
    line_views_[line] = LineView{move, pn, dn, true};
}

// Trace only (docs/worklog/X_MOVE_RACE.md §5c): what the team holds for position k, read under its shard's lock (then the
// bucket's, the order of split_review). 'P' proved for X (archive NON_PERDE, or a table copy / terminal good for X),
// 'R' refuted for certain (archive PERDE, or a copy / terminal lost for X), 'I' hint, 'A' open (pn, dn of the entry),
// '-' not in the table.
char ParallelTeam::watch_probe(const Key& k, u64& pn, u64& dn) {
    pn = dn = 0;
    const u64 h = key_hash(k);
    auto& part = shards_[shard(h)];
    std::lock_guard lock(part.lock);
    CompactArchive::Record a;
    if (part.archive.get(k, h, a)) return a.np ? 'P' : 'R';
    TTLocal local;
    const TTEntry e = locked_snapshot(k, h, local);
    if (!e) return '-';
    switch (e.state()) {
    case TTState::Dim: case TTState::TermBuono: return 'P';
    case TTState::Conf: case TTState::TermCattivo: return 'R';
    case TTState::Indizio: return 'I';
    case TTState::Aperto: pn = e.pn(); dn = e.dn(); return 'A';
    default: return '?';
    }
}

void ParallelTeam::gara_trace_loop(const std::string& path, Clock::time_point t0) {
    std::FILE* f = std::fopen(path.c_str(), "w");
    if (!f) return;
    struct Close { std::FILE* f; ~Close() { std::fclose(f); } } close{f};
    std::fputs("# t_s spent archive root_iterations root_switches chosen ends(7 counts,7 expansions: proved "
                "conditional disproved open cancelled yield other) then per root move kind/pn/dn\n", f);
    bool header = false;
    // Watch of the leader's root move (§5c): the move's first choice node n0 (single moves followed), its
    // children (level 1) and theirs (level 2), each followed through single moves; built by this thread from
    // its own view of the instance when the leader's move is first known or changes.
    struct Tree { Key move{}; bool set = false; Key n0{}; bool x0 = false; std::vector<Key> l1, l2; std::vector<unsigned> up; };
    Tree tree;
    bool watch_on = true;
    std::unique_ptr<Instance> view;
    std::unique_lock lk(gara_m_);
    for (;;) {
        const bool last = gara_cv_.wait_for(lk, std::chrono::duration<double>(gara_step_), [&] { return gara_done_; });
        try {
        u64 ends[2 * EndKinds] = {};
        for (std::size_t w = 0; w < workers_.size(); ++w)
            for (int k = 0; k < 2 * EndKinds; ++k) ends[k] += ends_[w][k].load(std::memory_order_relaxed);
        std::string kids, lines;
        u64 iterations, switches;
        int chosen;
        Key move{};
        bool have_move = false;
        {
            std::lock_guard rl(root_m_);
            if (root_chosen_ >= 0 && std::size_t(root_chosen_) < root_keys_.size()) {
                move = root_keys_[root_chosen_];
                have_move = true;
            }
            if (!header && !root_texts_.empty()) {
                std::fputs("children", f);
                for (const auto& t : root_texts_) std::fprintf(f, "\t%s", t.c_str());
                std::fputc('\n', f);
                header = true;
            }
            for (const auto& c : root_states_) {
                const char k = c.kind == Kind::Aperto ? 'A' : c.kind == Kind::Dim ? 'D' : c.kind == Kind::ConfCerto ? 'C' : 'I';
                char buf[64];
                std::snprintf(buf, sizeof buf, "\t%c/%llu/%llu", k, (unsigned long long)c.pn, (unsigned long long)c.dn);
                kids += buf;
            }
            iterations = root_iterations_;
            switches = root_switches_;
            chosen = root_chosen_;
            for (unsigned l = 0; l < max_lines; ++l) {
                const auto& v = line_views_[l];
                if (!v.set) continue;
                const auto at = std::find(root_keys_.begin(), root_keys_.end(), v.move);
                lines += "\t" + std::to_string(l) + "/" + std::to_string(at == root_keys_.end() ? -1 : at - root_keys_.begin()) +
                         "/" + std::to_string(v.pn) + "/" + std::to_string(v.dn);
            }
        }
        std::fprintf(f, "row\t%.1f\t%llu\t%llu\t%llu\t%llu\t%d", micros_since(t0) / 1e6,
                     (unsigned long long)spent_.load(std::memory_order_relaxed),
                     (unsigned long long)archive_size_.load(std::memory_order_relaxed),
                     (unsigned long long)iterations, (unsigned long long)switches, chosen);
        for (u64 v : ends) std::fprintf(f, "\t%llu", (unsigned long long)v);
        std::fprintf(f, "%s\n", kids.c_str());
        if (!lines.empty()) std::fprintf(f, "lines\t%.1f%s\n", micros_since(t0) / 1e6, lines.c_str());
        if (split_.on) {
            // Shares of the split: idle helpers, then per live line its tasks (running or in an inbox) and cap.
            // Helpers not expanding: free with an empty inbox (no task offered to them), parked on a claim
            // (its own task waits; it may run relief tasks). Then per line: tasks/cap and the donation counters
            // calls/given/refused/nowork/offered (cumulative).
            std::string shares;
            unsigned idle, free = 0, parked = 0;
            {
                std::lock_guard sl(scheduler_);
                idle = idle_.load(std::memory_order_relaxed);
                for (const auto& w : workers_) {
                    if (w->waiting_on != UINT64_MAX) ++parked;
                    else if (w->available && !w->inbox) ++free;
                }
                for (std::size_t k = 0; k < lines_.size(); ++k) {
                    if (!lines_[k].live) continue;
                    shares += "\t" + std::to_string(k) + "/" + std::to_string(line_active_[k]) + "/" +
                              std::to_string(line_cap(unsigned(k)));
                    if (k < max_lines) {
                        const auto& c = donation_[k];
                        shares += "/" + std::to_string(c.calls) + "/" + std::to_string(c.given) + "/" +
                                  std::to_string(c.refused) + "/" + std::to_string(c.nowork) + "/" + std::to_string(c.offered);
                    }
                }
            }
            std::fprintf(f, "shares\t%.1f\t%u\t%u\t%u%s\n", micros_since(t0) / 1e6, idle, free, parked, shares.c_str());
        }
        if (watch_on && have_move) {
            try {
                if (!tree.set || !(tree.move == move)) {
                    if (!view) view = main_.inst.worker_view();
                    std::vector<Key> F, scratch;
                    auto forced = [&](Key k, std::vector<Key>& out) {  // single moves played out
                        for (int i = 0; i < 256; ++i) {
                            view->successors(k, out);
                            if (out.size() != 1) break;
                            k = out[0];
                        }
                        return k;
                    };
                    tree = Tree{};
                    tree.move = move;
                    tree.n0 = forced(move, F);
                    tree.x0 = view->side(tree.n0) == main_.cfg.goal;
                    const std::vector<Key> first(F.begin(), F.begin() + std::min<std::size_t>(F.size(), 64));
                    for (const Key& c : first) tree.l1.push_back(forced(c, scratch));
                    for (std::size_t i = 0; i < tree.l1.size(); ++i) {
                        view->successors(tree.l1[i], F);
                        const std::vector<Key> below(F);
                        for (const Key& c : below) {
                            if (tree.l2.size() >= 4096) break;
                            tree.l2.push_back(forced(c, scratch));
                            tree.up.push_back(unsigned(i));
                        }
                    }
                    tree.set = true;
                    std::string t = "watch_nodes\t" + std::to_string(chosen) + "\t" + view->text(move) + "\t" +
                                    view->text(tree.n0) + "\t" + (tree.x0 ? "X" : "Y");
                    for (const Key& k : tree.l1) t += "\t" + view->text(k);
                    std::fprintf(f, "%s\n", t.c_str());
                }
                auto num = [](u64 v) { return v >= INF ? std::string("inf") : std::to_string(v); };
                struct Count {
                    u64 n = 0, p = 0, r = 0, i = 0, a = 0, none = 0;
                    void add(char k) {
                        ++n;
                        if (k == 'P') ++p;
                        else if (k == 'R') ++r;
                        else if (k == 'I') ++i;
                        else if (k == 'A') ++a;
                        else ++none;
                    }
                    std::string text() const {
                        return std::to_string(n) + "/" + std::to_string(p) + "/" + std::to_string(r) + "/" +
                               std::to_string(i) + "/" + std::to_string(a) + "/" + std::to_string(none);
                    }
                };
                u64 pn, dn;
                const char k0 = watch_probe(tree.n0, pn, dn);
                std::string row = "\t" + std::string(1, k0) + "/" + num(pn) + "/" + num(dn);
                const std::size_t n1 = tree.l1.size();
                std::vector<char> k1(n1);
                std::vector<u64> p1(n1), d1(n1);
                std::vector<Count> below(n1);
                Count c1, c2;
                for (std::size_t i = 0; i < n1; ++i) c1.add(k1[i] = watch_probe(tree.l1[i], p1[i], d1[i]));
                for (std::size_t j = 0; j < tree.l2.size(); ++j) {
                    const char k = watch_probe(tree.l2[j], pn, dn);
                    c2.add(k);
                    below[tree.up[j]].add(k);
                }
                // n0's numbers as its children stand in the archive and the table (children not in the table left out)
                u64 lp = tree.x0 ? INF : 0, ld = tree.x0 ? 0 : INF, sat = 0;
                for (std::size_t i = 0; i < n1; ++i) {
                    if (k1[i] != 'P' && k1[i] != 'R' && k1[i] != 'I' && k1[i] != 'A') continue;
                    const u64 cp = k1[i] == 'P' ? 0 : k1[i] == 'A' ? p1[i] : INF;
                    const u64 cd = k1[i] == 'P' ? INF : k1[i] == 'A' ? d1[i] : 0;
                    if (tree.x0) { lp = std::min(lp, cp); ld = sat_add(ld, cd, sat); }
                    else { lp = sat_add(lp, cp, sat); ld = std::min(ld, cd); }
                }
                row += "\t" + num(lp) + "/" + num(ld) + "\t" + c1.text() + "\t" + c2.text();
                for (std::size_t i = 0; i < n1; ++i)
                    row += "\t" + std::string(1, k1[i]) + "/" + num(p1[i]) + "/" + num(d1[i]) + "/" + below[i].text();
                std::fprintf(f, "watch\t%.1f\t%d%s\n", micros_since(t0) / 1e6, chosen, row.c_str());
            } catch (...) {
                watch_on = false;  // the watch only: the rest of the trace goes on
            }
        }
        } catch (...) {
            return;  // the trace ends; the team never notices
        }
        if (std::fflush(f) != 0 || std::ferror(f)) return;  // write error: the trace ends
        if (last) break;
    }
}
std::unique_ptr<ParallelTeam::Worker> ParallelTeam::make_worker(unsigned i) {
    auto w = std::make_unique<Worker>();
    w->team = this;
    w->index = i;
    w->view = main_.inst.worker_view();
    w->view->set_stats(&w->stats);
    // Every MID reads the configuration (goal, epsilon, laboratory switches) many times per expansion.
    // local_cfg_ lives in this object, on the leader's stack: lever own_config gives each worker a copy.
    if (levers_.own_config) w->own_cfg = std::make_unique<Worker::OwnConfig>(Worker::OwnConfig{local_cfg_});
    w->search = std::make_unique<Session>(w->own_cfg ? w->own_cfg->cfg : local_cfg_, *w->view, main_.lemmas, w->stats);
    w->search->t_start = main_.t_start;
    w->search->team = this;
    w->search->sample_search = true;
    return w;
}

unsigned ParallelTeam::shard(u64 h) const { return main_.tt.bucket(h) % shard_count; }

template <class Mutex>
std::unique_lock<Mutex> ParallelTeam::measured_lock(Mutex& mutex, Worker::LockMeter& meter) {
#ifdef SOLVER_PAR_PROFILE
    parprof::Scope waiting(&meter == &current_->scheduler_lock ? parprof::SchedWait : parprof::TableWait);
#endif
    if (++meter.calls % 1024) return std::unique_lock(mutex);
    ++meter.sampled;
    std::unique_lock lock(mutex, std::try_to_lock);
    if (!lock) {
        ++meter.blocked;
        const auto start = nanos(CLOCK_MONOTONIC);
        lock.lock();
        meter.wait_ns += nanos(CLOCK_MONOTONIC) - start;
    }
    return lock;
}

static ChildState unpack_entry(TTEntry e, const Key& k, TTEntry copy) {
    ChildState result;
    switch (e.state()) {
    case TTState::Dim:
    case TTState::TermBuono: result.kind = Kind::Dim; break;
    case TTState::TermCattivo: result.kind = Kind::ConfCerto; break;
    case TTState::Indizio: result.kind = Kind::ConfIndizio; break;
    case TTState::Aperto:
        result.pn = e.pn(); result.dn = e.dn(); result.md = e.md();
        if (copy) {
            copy.reset(k);
            copy.set_state(e.state());
            copy.set_flags(e.flags());
            copy.set_md(e.md());
            copy.set_pn_dn(e.pn(), e.dn());
            copy.set_lavoro(e.lavoro());
        }
        break;
    default: throw InternalError("unexpected parallel TT state");
    }
    return result;
}

#ifdef SOLVER_VERSIONED_RECORDS
void ParallelTeam::lock_bucket(TT::BucketGate& gate, u64 h) {
    PAR_PROF_SCOPE(BucketWait);
    gate.lock(main_.tt.record_bucket(h), main_.tt.gen3_);
}
#endif

TTEntry ParallelTeam::locked_snapshot(const Key& k, u64 h, TTLocal& local) {
#ifdef SOLVER_VERSIONED_RECORDS
    TT::BucketGate gate;
    if (levers_.bucket_gate) lock_bucket(gate, h);
    return main_.tt.snapshot(k, h, local.r) ? local.entry() : TTEntry{};
#else
    (void)local;
    return main_.tt.find(k, h);
#endif
}

ChildState ParallelTeam::state(Session& s, const Key& k, u64 h, int depth, TTEntry copy, std::uint8_t prepared) {
    PAR_PROF_SCOPE(Table);
    auto& part = shards_[shard(h)];
    TTLocal local;
#ifdef SOLVER_VERSIONED_RECORDS
    auto probe = [&]() -> TTEntry {
        return main_.tt.snapshot(k, h, local.r) ? local.entry() : TTEntry{};
    };
    std::unique_lock<ShardMutex> lock;
    TT::BucketGate gate;
#else
    auto probe = [&] { return main_.tt.find(k, h); };
    auto lock = measured_lock(part.lock, current_->table_lock);
#endif
    auto hit = probe();
#ifdef SOLVER_PAR_PROFILE
    if (hit && hit.state() == TTState::Dim && sat_.sampled(h)) sat_.archive_read(k, h, sat_spent());
#endif
    if (hit && hit.state() != TTState::Conf) return unpack_entry(hit, k, copy);
    const bool published_loss = bool(hit);
    if (lock) lock.unlock();
    // The archive lookup below misses its control byte almost always: start that miss now, so
    // that it overlaps the classification instead of lengthening the shard's critical section.
    if (levers_.archive_prefetch && !levers_.bucket_gate) prefetch_archive(h);
    Term t = Term::Internal;
    std::pair<u64,u64> numbers{1, 1};
    if (!published_loss) {
        PAR_PROF_SCOPE(Classify);
        t = s.term_of(k, s.classify_counted(k, prepared));
        if (t == Term::Internal) numbers = s.iniz(k, depth, s.child_run(k));
    }
#ifdef SOLVER_VERSIONED_RECORDS
    bool check_archive = true;
    if (levers_.bucket_gate && !published_loss) {
        // An unset bit excludes a published witness while this gate is held.
        // On a possible hit, drop the gate before taking the shard lock.
        lock_bucket(gate, h);
        check_archive = gate.maybe_archived(h);
        if (check_archive) gate.unlock();
    }
    if (check_archive)
#endif
    {
        if (levers_.archive_prefetch && levers_.bucket_gate) prefetch_archive(h);
        lock = measured_lock(part.lock, current_->table_lock);
        CompactArchive::Record a;
        bool found;
        {
            PAR_PROF_SCOPE(Archive);
            found = part.archive.get(k, h, a);
        }
        if (found) {
#ifdef SOLVER_PAR_PROFILE
            if (sat_.sampled(h)) sat_.archive_read(k, h, sat_spent());
#endif
            ChildState result;
            result.kind = a.np ? Kind::Dim : Kind::ConfCerto;
            result.rank = a.rank;
            return result;
        }
        if (published_loss) throw InternalError("published loss without archive record");
#ifdef SOLVER_VERSIONED_RECORDS
        if (levers_.bucket_gate) lock_bucket(gate, h);
#endif
    }
#ifdef SOLVER_VERSIONED_RECORDS
    if (main_.tt.snapshot(k, h, local.r, levers_.bucket_gate)) return unpack_entry(local.entry(), k, copy);
#else
    if (auto e = probe()) return unpack_entry(e, k, copy);
#endif
#ifdef SOLVER_VERSIONED_RECORDS
    auto e = local.entry();
#else
    auto e = main_.tt.insert(k, h, s.st);
    if (!e) throw InternalError("fixed parallel table has a pinned bucket");
#endif
    e.set_key(k);
    e.set_state(t == Term::Good ? TTState::TermBuono : t == Term::BadCertain ? TTState::TermCattivo :
                t == Term::Indizio ? TTState::Indizio : TTState::Aperto);
    e.set_flags(TTEntry::CLASSIFICATA);
    e.set_md(md_sat(depth));
    e.set_pn_dn(numbers);
#ifdef SOLVER_VERSIONED_RECORDS
    e.set_lavoro(levers_.bucket_gate ? gate.next_revision() : advance(part.revision));
    u64* occupied = levers_.shard_occupancy && !levers_.bucket_gate ? &part.occupied : nullptr;
    const bool count_globally = !levers_.shard_occupancy;
#ifdef SOLVER_PAR_PROFILE
    TTRecord old;
    const int victim = main_.tt.insert_record(h, local.r, s.st, occupied, sat_.on ? &old : nullptr,
                                             levers_.keep_expanded, count_globally);
    if (victim == 3 && sat_.on) {
        const u64 oh = key_hash(old.key);
        if (sat_.sampled(oh)) sat_.evict(old.key, oh, old.flags & TTEntry::ESPANSO, sat_spent());
    } else if (victim == 2 && sat_.on && TTState(old.st & 7) == TTState::Indizio) {
        const u64 oh = key_hash(old.key);
        if (sat_.sampled(oh)) sat_.evict_indizio(old.key, oh, sat_spent());
    }
#else
    main_.tt.insert_record(h, local.r, s.st, occupied, nullptr, levers_.keep_expanded, count_globally);
#endif
#else
    e.set_lavoro(advance(part.revision));
#endif
    return unpack_entry(e, k, copy);
}

void ParallelTeam::update(TTEntry copy, u64 h, u64 revision, u64 expansions) {
    PAR_PROF_SCOPE(Table);
    auto& part = shards_[shard(h)];
#ifdef SOLVER_PAR_PROFILE
    // Saturation registry: how this activation's write-back ends (gone: the entry was evicted while
    // the activation ran, unless the key was solved meanwhile and its archive copy evicted).
    const bool sampled = sat_.sampled(h);
#define SAT_EXIT(how) \
    do { if (sampled) sat_.exit(copy.key(), h, expansions, parsat::Exit::how, sat_spent()); } while (0)
#else
    (void)expansions;
#define SAT_EXIT(how) ((void)0)
#endif
#ifdef SOLVER_VERSIONED_RECORDS
    const bool direct = levers_.bucket_gate && main_.tt.gen3_ == 0
#ifdef SOLVER_PAR_PROFILE
        && !sampled
#endif
        ;
    const Key k = copy.key();
    std::unique_lock<ShardMutex> lock;
    TT::BucketGate gate;
    TTLocal local;
    TTRecord* slot;
    if (direct) {
        // The activation observed this nonzero revision on its way in. Once
        // retired, it cannot reappear in this bucket. Recheck the candidate's
        // full key, revision and state under the gate before publishing.
        auto* slots = main_.tt.record_bucket(h);
        slot = main_.tt.revision_slot(slots, revision);
        if (!slot) return;
        {
            PAR_PROF_SCOPE(BucketWait);
            gate.lock(slots, main_.tt.gen3_);
        }
        const auto rev = TT::sample(slot->lavoro);
        const auto st = TT::sample(slot->st);
        if (rev != revision || st != (main_.tt.gen3_ | std::uint8_t(TTState::Aperto)) ||
            !TT::same_key(*slot, k)) return;
        // The outgoing proof numbers both come from copy, so only carry the
        // old state, flags, depth and revision across the locked lookup.
        local.r = {k, st, TT::sample(slot->flags), TT::sample(slot->md), rev};
    } else {
        lock = measured_lock(part.lock, current_->table_lock);
        if (levers_.bucket_gate) lock_bucket(gate, h);
        slot = main_.tt.snapshot(k, h, local.r);
        if (!slot) {
#ifdef SOLVER_PAR_PROFILE
            if (sampled && part.archive.contains(k, h)) SAT_EXIT(Solved);
            else SAT_EXIT(Gone);
#endif
            return;
        }
    }
    auto e = local.entry();
#else
    auto lock = measured_lock(part.lock, current_->table_lock);
    auto e = main_.tt.find(copy.key(), h);
    if (!e) { SAT_EXIT(Gone); return; }
#endif
    if (e.state() != TTState::Aperto) { SAT_EXIT(Solved); return; }
    if (e.lavoro() != revision) { SAT_EXIT(Stale); return; }
    SAT_EXIT(Stored);
#undef SAT_EXIT
    // Slot revision also gives oldest-first replacement within the open class.
    // A conditional return has already reset its numbers to the local initial estimate.
#ifdef SOLVER_VERSIONED_RECORDS
    e.set_lavoro(levers_.bucket_gate ? gate.next_revision() : advance(part.revision));
#else
    e.set_lavoro(advance(part.revision));
#endif
    e.set_md(std::min(e.md(), copy.md()));
    e.add_flags(copy.flags() & (TTEntry::ESPANSO | TTEntry::CLASSIFICATA));
    e.set_pn_dn(std::clamp(copy.pn(), u64(1), MAXF), std::clamp(copy.dn(), u64(1), MAXF));
    if (copy.state() == TTState::Indizio) e.set_state(TTState::Indizio);
#ifdef SOLVER_VERSIONED_RECORDS
    main_.tt.store_record(*slot, local.r, false);
#endif
}

void ParallelTeam::reserve_records(u64 count) {
    const u64 limit = (main_.cfg.mib_archivio << 20) / PAR_ARCH_BYTES_PER_RECORD;
    u64 used = archive_size_.load(std::memory_order_relaxed);
    do {
        if (count > limit - used) throw Interrupt{"archivio_pieno"};
    } while (!archive_size_.compare_exchange_weak(used, used + count, std::memory_order_relaxed));
}

void ParallelTeam::mark_copy(const Key& k, u64 h, bool np) {
#ifdef SOLVER_VERSIONED_RECORDS
    TT::BucketGate gate;
    if (levers_.bucket_gate) {
        lock_bucket(gate, h);
        gate.remember_archive(h);
    }
    TTRecord value;
    if (auto* slot = main_.tt.snapshot(k, h, value)) {
        value.st = std::uint8_t(np ? TTState::Dim : TTState::Conf);
        value.lavoro = levers_.bucket_gate ? gate.next_revision() : advance(shards_[shard(h)].revision);
        main_.tt.store_record(*slot, value, false);
    }
#else
    if (auto e = main_.tt.find(k, h)) e.set_state(np ? TTState::Dim : TTState::Conf);
#endif
}

void ParallelTeam::publish_one(const Key& k, bool np, bool choice, const Key& witness, std::uint32_t rank) {
    PAR_PROF_SCOPE(Publish);
    const u64 h = key_hash(k);
    auto& part = shards_[shard(h)];
    auto lock = measured_lock(part.lock, current_->table_lock);
    CompactArchive::Record a;
    if (part.archive.get(k, h, a)) {
        if (a.np != np) throw InternalError("contradictory published witnesses");
        return;
    }
    reserve_records(1);
    CompactArchive::Record r;
    r.np = np;
    r.scelta = choice;
    r.witness = choice ? CompactArchive::fingerprint(key_hash(witness)) & r.witness_mask() : 0;
    r.rank = rank;
    part.archive.emplace_new(k, h, r);
    archive_grew(shard(h));
    mark_copy(k, h, np);
#ifdef SOLVER_PAR_PROFILE
    if (sat_.sampled(h)) sat_.solved(k, h, np, sat_spent());
#endif
}

// Under the shard's lock, after an insertion that may have grown its archive.
void ParallelTeam::archive_grew(unsigned id) {
    const auto& a = shards_[id].archive;
    auto& v = archive_views_[id];
    std::atomic_ref<const std::uint8_t*> ctrl(v.ctrl);
    if (ctrl.load(std::memory_order_relaxed) == a.control()) return;
    std::atomic_ref<u64>(v.cap).store(a.capacity(), std::memory_order_relaxed);
    ctrl.store(a.control(), std::memory_order_relaxed);
}

// Prefetch of the home control byte of h in its shard's archive, without the shard's lock or line.
// The view may be one growth old: a prefetch of a freed or smaller array is harmless.
void ParallelTeam::prefetch_archive(u64 h) const {
    auto& v = const_cast<ArchiveView&>(archive_views_[shard(h)]);
    const std::uint8_t* ctrl = std::atomic_ref<const std::uint8_t*>(v.ctrl).load(std::memory_order_relaxed);
    const u64 cap = std::atomic_ref<u64>(v.cap).load(std::memory_order_relaxed);
    if (ctrl && cap) __builtin_prefetch(ctrl + CompactArchive::home_of(h, cap), 0, 3);
}

void ParallelTeam::component(const std::vector<std::tuple<Key, bool, Key>>& records) {
    PAR_PROF_SCOPE(Publish);
    if (records.size() == 1) {
        const auto& [k, choice, witness] = records.front();
        publish_one(k, true, choice, witness, 0);
        return;
    }
    std::vector<unsigned> ids;
    for (const auto& r : records) ids.push_back(shard(key_hash(std::get<0>(r))));
    std::sort(ids.begin(), ids.end());
    ids.erase(std::unique(ids.begin(), ids.end()), ids.end());
    std::vector<std::unique_lock<ShardMutex>> locks;
    for (auto id : ids) locks.push_back(measured_lock(shards_[id].lock, current_->table_lock));
    u64 fresh = 0;
    for (const auto& [k, choice, witness] : records) {
        CompactArchive::Record a;
        const bool found = shards_[shard(key_hash(k))].archive.get(k, key_hash(k), a);
        if (found && !a.np) throw InternalError("contradictory non-loss component");
        if (!found) ++fresh;
    }
    reserve_records(fresh);
    for (const auto& [k, choice, witness] : records) {
        const u64 h = key_hash(k);
        auto& archive = shards_[shard(h)].archive;
        if (archive.contains(k, h)) continue;  // already archived, or twice in this component
        CompactArchive::Record r;
        r.np = true;
        r.scelta = choice;
        r.witness = choice ? CompactArchive::fingerprint(key_hash(witness)) & r.witness_mask() : 0;
        archive.emplace_new(k, h, r);
#ifdef SOLVER_VERSIONED_RECORDS
        if (levers_.bucket_gate) {
            TT::BucketGate gate;
            lock_bucket(gate, h);
            gate.remember_archive(h);
        }
#endif
#ifdef SOLVER_PAR_PROFILE
        if (sat_.sampled(h)) sat_.solved(k, h, true, sat_spent());
#endif
    }
    for (auto id : ids) archive_grew(id);
    // Optimistic readers can see a mirror while we still hold the shard locks.
    // Install every immutable component member before exposing the first mirror.
    for (const auto& record : records) {
        const auto& k = std::get<0>(record);
        mark_copy(k, key_hash(k), true);
    }
}

void ParallelTeam::loss(const Key& k, bool choice, const Key& witness, std::int64_t rank) {
    if (rank < 0 || rank > std::int64_t(UINT32_MAX)) throw InternalError("archive rank out of range in " + main_.inst.text(k));
    publish_one(k, false, choice, witness, std::uint32_t(rank));
}

void ParallelTeam::ticket() {
    PAR_PROF_SCOPE(Ticket);
    if (stop_.load(std::memory_order_relaxed)) throw YieldTask{};
    if (split_.on && root_recheck_.load(std::memory_order_relaxed)) {
        // A line proved its move: the leader goes back to its root; a relief task on the leader's thread ends
        // first, so that the parked leader sees the request (await_owner).
        if (current_ == workers_.front().get()) throw RootRecheck{};
        if (current_->index == 0 && current_->helping_while_waiting) throw YieldTask{};
    }
    if ((current_->stats.espansioni & 63) == 0) {
        for (const auto& token : current_->task.dependencies)
            if (token->load(std::memory_order_relaxed)) throw ChoiceChanged{};
        if (!nodes2_.empty() && recall_epoch_.load(std::memory_order_relaxed) != current_->search->recall_seen_)
            check_recall();
    }
    Worker& w = *current_;
    if (w.tickets) { --w.tickets; return; }
    // Tickets in blocks (lever): one CAS of the shared line per block instead of per expansion.
    // Near the cap the block shrinks to one ticket, so the job-wide cap stays exact; tickets left
    // in the workers' blocks are returned after the team (return_tickets).
    const u64 cap = main_.cfg.max_espansioni, block = levers_.ticket_block;
    u64 used = spent_.load(std::memory_order_relaxed), take;
    do {
        if (used >= cap) throw Interrupt{"budget_espansioni"};
        take = block == 1 ? 1 : std::clamp<u64>((cap - used) / (4 * workers_.size()), 1, block);
    } while (!spent_.compare_exchange_weak(used, used + take, std::memory_order_relaxed));
    w.tickets = take - 1;
    if (u64 next = split_next_.load(std::memory_order_relaxed); used + take >= next &&
        split_next_.compare_exchange_strong(next, used + take + split_.review, std::memory_order_relaxed))
        split_review(used + take);
}

// After the join: return unused tickets and fold occupancy into the table's counter.
void ParallelTeam::return_tickets() {
    u64 unused = 0;
    u64 fresh = 0;
    auto fold = [&](Worker& w) {
        unused += w.tickets;
        w.tickets = 0;
        if (levers_.bucket_gate && levers_.shard_occupancy) {
            const auto& st = w.stats;
            fresh += st.tt_inserimenti - st.tt_sostituzioni_aperte - st.tt_sostituzioni_terminali -
                     st.tt_sostituzioni_copie;
        }
    };
    for (const auto& w : workers_) {
        fold(*w);
        if (w->relief) fold(*w->relief);
    }
    spent_ -= unused;
    if (levers_.bucket_gate && levers_.shard_occupancy) {
        main_.tt.occupied_ += fresh;
        return;
    }
    for (auto& part : shards_) {  // the profile build's trace thread may still read them
        std::atomic_ref<u64> n(part.occupied);
        main_.tt.occupied_ += n.load(std::memory_order_relaxed);
        n.store(0, std::memory_order_relaxed);
    }
}

void ParallelTeam::Choice::select(int index) {
    if (index != chosen && cancelled) {
        cancelled->store(true, std::memory_order_relaxed);
        cancelled.reset();
    }
    chosen = index;
}
ParallelTeam::Descent::Descent(ParallelTeam& team, const Key& key, const std::vector<Key>& f,
                               const std::vector<ChildState>& s, int c, bool x, Choice& selection, u64 slack)
    : parent(key), children(f), states(s), best(c), at_x(x), proof_slack(slack), choice(selection),
      previous(current_->spine), fork(!x && f.size() > 1) {
    if (at_x) choice.select(best);
    if (fork) current_->forks.push_back(this);
    current_->spine = this;
    try {
        if (!current_->forks.empty() && team.idle_.load(std::memory_order_relaxed)) team.donate();
    } catch (...) {
        if (fork) current_->forks.pop_back();
        current_->spine = previous;
        throw;
    }
}
ParallelTeam::Descent::~Descent() {
    if (fork) current_->forks.pop_back();
    current_->spine = previous;
}

void ParallelTeam::donate() {
    PAR_PROF_SCOPE(Sched);
    Worker& donor = *current_;
    // Every descent that sees an idle helper calls here. If another donor holds the
    // scheduler, it is already serving the idle helpers: offer again at the next descent
    // instead of queueing all threads on the mutex.
    std::unique_lock lock(scheduler_, std::try_to_lock);
    ++donor.scheduler_lock.calls;
    if (!lock) return;
    if (stop_ || !idle_ || spent_ >= main_.cfg.max_espansioni) return;
    for (const auto& token : donor.task.dependencies)
        if (token->load(std::memory_order_relaxed)) return;
    const bool split = lines_.size() > 1;
    if (split) {
        serve_seeds();
        if (!idle_) return;
    }
    const unsigned line = donor.task.line;
    DonationCount* count = split_.on && line < max_lines ? &donation_[line] : nullptr;
    if (count) ++count->calls;
    // Soft shares (docs/worklog/X_MOVE_RACE.md §5): a line at its share gives no more workers unless more helpers are
    // free than the other started lines that have work to give (their last scan found an open reply) still miss.
    // Decided before the fork scan, which runs under the scheduler mutex (refusals were costly: job 37565).
    auto at_share = [&] {
        return split && line_active_[line] >= line_cap(line) && (!split_.soft || idle_ <= share_missing(line));
    };
    if (at_share()) {
        if (count) ++count->refused;
        return;
    }
    for (auto* f : donor.forks) {
        for (;;) {
            int best = -1;
            u64 cp = 1, cd = INF;
            for (size_t i = 0; i < f->children.size(); ++i) {
                const Key& k = f->children[i];
                if (int(i) == f->best || f->states[i].kind != Kind::Aperto || claims_.contains(k)) continue;
                u64 h = key_hash(k);
                auto& part = shards_[shard(h)];
                std::unique_lock<ShardMutex> read;
                TTLocal local;
                TTEntry e;
#ifdef SOLVER_VERSIONED_RECORDS
                TT::BucketGate gate;
                bool check_archive = true;
                if (levers_.bucket_gate) {
                    lock_bucket(gate, h);
                    check_archive = gate.maybe_archived(h);
                    if (check_archive) gate.unlock();
                    else if (main_.tt.snapshot(k, h, local.r, true)) e = local.entry();
                }
                if (check_archive)
#endif
                {
                    read = measured_lock(part.lock, donor.table_lock);
                    if (part.archive.contains(k, h)) continue;
                    e = locked_snapshot(k, h, local);
                }
                if (e && e.state() != TTState::Aperto) continue;
                const u64 dn = e ? e.dn() : f->states[i].dn;
                if (count) ++count->offered;
                if (best >= 0 && dn >= cd) continue;
                best = int(i);
                cp = e ? e.pn() : f->states[i].pn;
                cd = dn;
            }
            if (best < 0) break;
            if (split) lines_[line].wants = true;
            if (at_share()) {
                if (count) ++count->refused;
                return;
            }
            auto slot = std::find_if(workers_.begin(), workers_.end(),
                                     [](const auto& w) { return w->available; });
            if (slot == workers_.end()) return;
            auto& w = **slot;
            Task t{f->children[best], next_id_++, donor.task.generation + 1, donor.task.depth + 1,
                   donor.task.choices, donor.task.dependencies};
            t.line = line;
            // Reuse the AND parent's proof slack. A sibling gets a finite dn
            // window of its own, so a change of the principal line can redirect
            // help before that sibling's entire subtree closes.
            t.proof_limit = f->proof_slack >= INF ? INF : std::min(INF, cp + f->proof_slack);
            t.disproof_limit = cd >= MAXF ? INF : std::min(INF, cd + std::max<u64>(16, cd));
            for (auto* ancestor = f->previous; ancestor; ancestor = ancestor->previous) {
                ++t.depth;
                if (ancestor->at_x) {
                    t.choices.emplace_back(ancestor->parent, ancestor->children[ancestor->best]);
                    if (!ancestor->choice.cancelled) ancestor->choice.cancelled = std::make_shared<std::atomic<bool>>(false);
                    t.dependencies.push_back(ancestor->choice.cancelled);
                }
            }
            claims_.emplace(t.key, t.id);
            ++claim_filter_[key_hash(t.key) % claim_filter_.size()];
            if (split_.on) ++line_active_[line];
            if (count) ++count->given;
            w.inbox.emplace(std::move(t));
            w.available = false;
            --idle_;
            ++donor.donations;
            w.changed.notify_one();
            if (!idle_) return;
        }
    }
    if (count) ++count->nowork;  // every fork scanned, helpers still idle
    if (split) lines_[line].wants = false;  // nothing to give: it keeps no free helper for itself
}

void ParallelTeam::await_owner(const Key& k, u64 h) {
    if (!claim_filter_[h % claim_filter_.size()].load(std::memory_order_relaxed)) return;
    PAR_PROF_SCOPE(Sched);
    Worker& w = *current_;
    auto lock = measured_lock(scheduler_, w.scheduler_lock);
    auto leave = [&] {
        w.waiting_on = UINT64_MAX;
        waiting_.erase(w.task.id);
        passage_.erase(w.task.id);
        if (w.available) { w.available = false; --idle_; }
        if (w.inbox) {
            release_claim(w.inbox->key);
            if (split_.on) task_done(*w.inbox, -1);
            w.inbox.reset();
            ++w.abandoned_inbox;
        }
    };
    for (;;) {
        if (stop_) { leave(); throw YieldTask{}; }
        if (split_.on && root_recheck_.load(std::memory_order_relaxed) && &w == workers_.front().get()) {
            leave();
            throw RootRecheck{};
        }
        auto it = claims_.find(k);
        if (it == claims_.end() || it->second == w.task.id || passage_.contains(w.task.id)) {
            leave(); return;
        }
        ++w.collisions;
        // Keep one bounded relief context per physical thread. Its caller's
        // stack, conditional proofs and algorithmic counters remain parked.
        if (w.helping_while_waiting) throw YieldTask{};
        waiting_[w.task.id] = it->second;
        w.waiting_on = it->second;
        u64 id = it->second, oldest = w.task.id;
        for (size_t steps = 0; steps <= waiting_.size(); ++steps) {
            if (id == w.task.id) {
                passage_.insert(oldest);
                wake_all();
                break;
            }
            auto edge = waiting_.find(id);
            if (edge == waiting_.end() || passage_.contains(id)) break;
            oldest = std::min(oldest, id);
            id = edge->second;
        }
        if (passage_.contains(w.task.id)) { leave(); return; }
        if (w.inbox) {
            Task task = std::move(*w.inbox);
            w.inbox.reset();
            lock.unlock();
            if (!w.relief) {
                w.relief = make_worker(w.index);
                w.relief->helping_while_waiting = true;
            }
            int end;
            try {
                PAR_PROF_SCOPE(Search);
                end = execute(*w.relief, std::move(task));
            }
            catch (...) { current_ = &w; throw; }
            current_ = &w;
            lock.lock();
            release_claim(w.relief->task.key);
            if (split_.on) task_done(w.relief->task, end);
            continue;
        }
        if (!w.available) {
            w.available = true;
            ++idle_;
            lock.unlock();
            donate();
            lock.lock();
            continue;
        }
        const u64 start = nanos(CLOCK_MONOTONIC);
        PAR_PROF_SCOPE(ClaimSleep);
        w.changed.wait(lock);
        w.claim_sleep_ns += nanos(CLOCK_MONOTONIC) - start;
    }
}

ParallelTeam::Meter::Meter(const Key& k) : key(k), start(nanos(CLOCK_MONOTONIC)) {
    resume();
}
void ParallelTeam::Meter::pause() { if (tick) { cpu += nanos(CLOCK_THREAD_CPUTIME_ID) - tick; tick = 0; } }
void ParallelTeam::Meter::resume() { tick = nanos(CLOCK_THREAD_CPUTIME_ID); }
ParallelTeam::Meter::~Meter() {
    pause();
    auto& w = *current_;
    if (w.sampled_tasks.empty() || w.sampled_tasks.back().first != w.task.id)
        w.sampled_tasks.emplace_back(w.task.id, w.task.choices);
    w.samples.push_back({key, w.task.id, start, cpu});
}

int ParallelTeam::execute(Worker& w, Task task) {
    current_ = &w;
    w.task = std::move(task);
    const auto cpu0 = nanos(CLOCK_THREAD_CPUTIME_ID);
    w.max_depth = std::max(w.max_depth, w.task.depth);
    w.max_generation = std::max(w.max_generation, w.task.generation);
    const u64 exp0 = w.stats.espansioni;
    int end = EndOther;
    struct Count {  // how the task ended, with its expansions (docs/worklog/X_MOVE_RACE.md)
        std::array<std::atomic<u64>, 2 * EndKinds>& slot; const Stats& st; u64 exp0; int& end;
        ~Count() {
            slot[end].fetch_add(1, std::memory_order_relaxed);
            slot[EndKinds + end].fetch_add(st.espansioni - exp0, std::memory_order_relaxed);
        }
    } count{ends_[w.index], w.stats, exp0, end};
    w.search->watch_line_ = w.task.seed ? int(w.task.line) : 0;
    w.search->line_ = w.task.line;
    try {
        w.search->guard_count_ = 0;
        const Outcome o = w.search->mid(w.task.key, key_hash(w.task.key), 0, w.task.proof_limit, w.task.disproof_limit, false);
        end = o.kind == Kind::Dim ? (o.cond == COND_INF ? EndProved : EndConditional)
            : o.kind == Kind::Aperto ? EndOpen : EndDisproved;
        ++w.completed;
    } catch (const YieldTask&) {
        end = EndYield;
    } catch (const LineRefuted&) {
        end = EndDisproved;
    } catch (const ChoiceChanged&) {
        end = EndCancelled;
        if (!w.sampled_tasks.empty() && w.sampled_tasks.back().first == w.task.id)
            w.cancelled_tasks.push_back(w.task.id);
    } catch (const Interrupt& i) {
        // These limits are job-wide. A parked principal must also leave MID,
        // even if every other thread has just run out of archive space or time.
        if (i.reason == "archivio_pieno" || i.reason == "budget_espansioni" || i.reason == "budget_tempo") {
            std::lock_guard lock(scheduler_);
            if (budget_stop_.empty()) budget_stop_ = i.reason;
            stop_ = true;
            wake_all();
        }
    } catch (const Stall&) {
    }
    w.cpu_ns += nanos(CLOCK_THREAD_CPUTIME_ID) - cpu0;
    return end;
}
void ParallelTeam::release_claim(const Key& k) {
    auto claim = claims_.find(k);
    const auto owner = claim->second;
    claims_.erase(claim);
    --claim_filter_[key_hash(k) % claim_filter_.size()];
    for (const auto& w : workers_)
        if (w->waiting_on == owner) w->changed.notify_one();
}
void ParallelTeam::wake_all() {
    for (const auto& w : workers_) w->changed.notify_one();
}
void ParallelTeam::helper(Worker& w) {
    std::unique_lock lock(scheduler_);
    for (;;) {
        if (!stop_ && !w.inbox) {
            const u64 start = nanos(CLOCK_MONOTONIC);
            PAR_PROF_SCOPE(IdleInbox);
            w.changed.wait(lock, [&]{ return stop_ || w.inbox.has_value(); });
            w.no_inbox_ns += nanos(CLOCK_MONOTONIC) - start;
        }
        if (stop_) return;
        Task task = std::move(*w.inbox);
        w.inbox.reset();
        lock.unlock();
        const int end = execute(w, std::move(task));
        lock.lock();
        release_claim(w.task.key);
        w.available = true;
        ++idle_;
        if (split_.on) {
            task_done(w.task, end);
            serve_seeds();
        }
    }
}
void* ParallelTeam::entry(void* arg) {
    auto& w = *static_cast<Worker*>(arg);
#ifdef SOLVER_PAR_PROFILE
    parprof::clock.start();
    struct Save {
        Worker& w;
        ~Save() {
            parprof::clock.enter(parprof::Search);
            for (int c = 0; c < parprof::N; ++c) w.prof[c] = parprof::clock.acc[c];
        }
    } save{w};
#endif
    try { w.team->helper(w); }
    catch (...) {
        std::lock_guard lock(w.team->scheduler_);
        if (!w.team->failure_) w.team->failure_ = std::current_exception();
        w.team->stop_ = true;
        w.team->wake_all();
    }
    return nullptr;
}
void ParallelTeam::join() {
    { std::lock_guard lock(scheduler_); stop_ = true; wake_all(); }
    for (unsigned i = 1; i <= started_; ++i) pthread_join(workers_[i]->thread, nullptr);
    current_ = nullptr;
    return_tickets();
}
void ParallelTeam::write_samples() {
    std::ofstream out(main_.cfg.parallel_report + "/parallel.tsv");
    out.exceptions(std::ios::badbit | std::ios::failbit);
#ifdef SOLVER_PAR_PROFILE
    out << "tsc_ticks\t" << (tsc1_ - tsc0_) << '\n';
    const int categories = levers_.bucket_gate ? parprof::N : parprof::BucketWait;
    for (const auto& w : workers_) {
        out << "prof\t" << w->index;
        for (int c = 0; c < categories; ++c) out << '\t' << parprof::names[c] << '=' << w->prof[c];
        out << '\n';
    }
    if (sat_.on) {
        // The table's own view, summed over every search context, for cross-checks with the registry.
        std::vector<std::pair<std::string, u64>> totals;
        u64 v[6] = {};
        auto add = [&](const Stats& st) {
            v[0] += st.espansioni; v[1] += st.prime_espansioni; v[2] += st.riespansioni;
            v[3] += st.tt_inserimenti; v[4] += st.tt_sostituzioni_aperte; v[5] += st.tt_sostituzioni_copie;
        };
        for (const auto& w : workers_) {
            add(w->stats);
            if (w->relief) add(w->relief->stats);
        }
        const char* names[6] = {"espansioni", "prime_espansioni", "riespansioni", "tt_inserimenti",
                                "tt_sostituzioni_aperte", "tt_sostituzioni_copie"};
        for (int i = 0; i < 6; ++i) totals.emplace_back(names[i], v[i]);
        totals.emplace_back("spent", spent_.load());
        totals.emplace_back("tt_capacity", main_.tt.capacity());
        sat_.write(main_.cfg.parallel_report + "/saturazione.tsv", totals,
                   [this](const Key& k) { return main_.inst.text(k); });
    }
#endif
    out << "levers\t" << levers_.ticket_block << '\t' << levers_.shard_occupancy << '\t'
        << levers_.archive_prefetch << '\t' << levers_.own_config << '\t' << levers_.keep_expanded << '\n';
    out << "huge\t" << huge_ns_ << '\t' << huge_ok_ << '\t' << huge_chunks_ << '\t' << huge_errno_ << '\n';
    for (std::size_t k = 1; k < lines_.size(); ++k) {
        const auto& l = lines_[k];
        out << "line\t" << k << '\t' << main_.inst.text(l.child) << '\t' << l.started << '\t'
            << (l.live ? spent_.load() : l.ended) << '\t' << (l.live ? "open" : l.end.c_str()) << '\n';
    }
    if (split_.on) out << "split_reviews\t" << split_reviews_ << '\n';
    out << "team_ns\t" << team_ns_ << "\narchive_merge_ns\t" << merge_ns_
        << "\nserial_tail_cpu_ns\t" << serial_tail_cpu_ns_ << "\nsample_period\t" << main_.cfg.sample_period << '\n';
    for (const auto& w : workers_) {
        out << "worker\t" << w->index << '\t' << w->stats.espansioni << '\t' << w->donations << '\t'
            << w->completed << '\t' << w->max_generation << '\t' << w->max_depth << '\t' << w->collisions
            << '\t' << w->cpu_ns << '\n';
        out << "wait\t" << w->claim_sleep_ns << '\t' << w->no_inbox_ns << '\t' << w->abandoned_inbox << '\n';
        for (bool table : {true, false}) {
            const auto& m = table ? w->table_lock : w->scheduler_lock;
            out << (table ? "table_lock" : "scheduler_lock") << '\t' << m.calls << '\t'
                << m.sampled << '\t' << m.blocked << '\t' << m.wait_ns << '\n';
        }
        for (const auto& [id, choices] : w->sampled_tasks) {
            out << "task\t" << id;
            for (const auto& [p, k] : choices) out << '\t' << main_.inst.text(p) << '\t' << main_.inst.text(k);
            out << '\n';
        }
        for (const auto& s : w->samples)
            out << "sample\t" << s.task << '\t' << main_.inst.text(s.key) << '\t' << s.time << '\t' << s.cpu << '\n';
        for (u64 id : w->cancelled_tasks) out << "cancelled\t" << id << '\n';
    }
    out.close();
}

RootResult ParallelTeam::run(const Key& root) {
    auto& leader = *workers_.front();
    leader.task.key = root;
    if (workers_.size() == 1) {
        // One owner can pin a real TT entry and publish directly to the final archive.
        current_ = &leader;
        main_.sample_search = true;
        const auto start = nanos(CLOCK_MONOTONIC), cpu0 = nanos(CLOCK_THREAD_CPUTIME_ID);
        auto finish_serial = [&] {
            team_ns_ = nanos(CLOCK_MONOTONIC) - start;
            leader.cpu_ns = nanos(CLOCK_THREAD_CPUTIME_ID) - cpu0;
            leader.stats.espansioni = main_.st.espansioni;
            current_ = nullptr;
            main_.sample_search = false;
            write_samples();
        };
        RootResult result;
        try { result = main_.search_root(root); }
        catch (...) { finish_serial(); throw; }
        finish_serial();
        return result;
    }
    // Huge pages for the shared table (DAMA_PAR_HUGE=0 turns it off, for measurement).
    if (const char* h = std::getenv("DAMA_PAR_HUGE"); !h || *h != '0') huge_table();
    claims_.emplace(root, 0);
    ++claim_filter_[key_hash(root) % claim_filter_.size()];
    root_ = root;
    if (split_.on) {
        lines_.assign(1, Line{});
        lines_[0].live = true;
        line_active_.assign(1, 1);  // the leader's own task
        split_next_ = split_.signal;
    }
    idle_ = workers_.size() - 1;
    current_ = &leader;
    RootResult result;
    bool stalled = false;
    std::exception_ptr error;
    auto t0 = Clock::now();
    const auto cpu0 = nanos(CLOCK_THREAD_CPUTIME_ID);
#ifdef SOLVER_PAR_PROFILE
    tsc0_ = __rdtsc();
    parprof::clock.start();
    std::thread tracer;
    if (const char* path = std::getenv("DAMA_PAR_TRACE"))
        tracer = std::thread([this, p = std::string(path), t0, root] { trace_loop(p, t0, root); });
#endif
    std::thread gara;
    if (!gara_trace_.empty()) gara = std::thread([this, t0] { gara_trace_loop(gara_trace_, t0); });
    struct StopGara {  // the trace's last line after the team, before any later step
        ParallelTeam& t; std::thread& th;
        void operator()() {
            if (!th.joinable()) return;
            { std::lock_guard l(t.gara_m_); t.gara_done_ = true; }
            t.gara_cv_.notify_all();
            th.join();
        }
        ~StopGara() { (*this)(); }
    } stop_gara{*this, gara};
    try {
        pthread_attr_t attr;
        if (pthread_attr_init(&attr)) throw InternalError("pthread_attr_init failed");
        int err = pthread_attr_setstacksize(&attr, size_t(1) << 30);
        for (unsigned i = 1; !err && i < workers_.size(); ++i) {
            err = pthread_create(&workers_[i]->thread, &attr, entry, workers_[i].get());
            if (!err) ++started_;
        }
        pthread_attr_destroy(&attr);
        if (err) throw InternalError("could not create parallel search team");
        Outcome o;
        for (;;) {
            try { o = leader.search->mid(root, key_hash(root), 0, INF, INF, false); break; }
            catch (const RootRecheck&) { root_recheck_ = false; }  // a split line proved its move
        }
        if (o.kind == Kind::Dim && o.cond == COND_INF) result.esito = Esito::NonPerde;
        else if (o.kind == Kind::ConfCerto) result.esito = Esito::Perde;
        else if (o.kind == Kind::ConfIndizio) result.esito = Esito::PerdeIndizio;
        else throw InternalError("parallel root returned an open or conditional result");
    } catch (const YieldTask&) {
        // A helper hit a job-wide limit or reported an exception. Inspect the
        // first reason only after every helper has returned.
        result.esito = Esito::Ignoto;
    } catch (const Stall&) { stalled = true; }
      catch (const Interrupt& i) { result = {Esito::Ignoto, i.reason}; }
      catch (...) { error = std::current_exception(); }
    join();
    stop_gara();  // before finish() appends relief contexts to workers_
#ifdef SOLVER_PAR_PROFILE
    tsc1_ = __rdtsc();
    parprof::clock.enter(parprof::Search);
    for (int c = 0; c < parprof::N; ++c) leader.prof[c] = parprof::clock.acc[c];
    if (tracer.joinable()) {
        { std::lock_guard l(trace_m_); trace_done_ = true; }
        trace_cv_.notify_all();
        tracer.join();  // before finish() appends relief contexts to workers_
    }
#endif
    team_ns_ = micros_since(t0) * 1000;
    leader.cpu_ns = nanos(CLOCK_THREAD_CPUTIME_ID) - cpu0;
    if (failure_) std::rethrow_exception(failure_);
    if (error) std::rethrow_exception(error);
    if (!budget_stop_.empty() && result.esito == Esito::Ignoto) {
        result.motivo = budget_stop_;
        stalled = false;
    }
    // The shards stay unmerged unless the team's own tail below reads arch: the serial search
    // after a stall, the final closure of an open root, the light report of an exhausted
    // expansion budget. The other consumers merge when they need it (merge_team_archive). An
    // open root without the final closure (budget_tempo) keeps them: merging a large compact
    // archive into arch would hold it twice, at about five times the bytes per record (§7).
    const bool light = result.esito == Esito::Ignoto && result.motivo == "budget_espansioni" &&
                       main_.cfg.resoconto == 1 && main_.light_report;
    finish(!stalled && !light && !(result.esito == Esito::Ignoto && main_.cfg.chiusura_finale));
    main_.st.tempo_ricerca += micros_since(t0);
    if (!stalled && result.esito == Esito::Ignoto && result.motivo == "budget_espansioni" &&
        main_.cfg.resoconto == 1 && main_.light_report) {
        write_samples();
        main_.light_report->write(main_);
        throw LightStop{};
    }
    if (!stalled && (result.esito != Esito::Ignoto || !main_.cfg.chiusura_finale)) {
        write_samples();
        return result;
    }
    // A stall may leave a long serial tail. Give that work the same sample
    // and report its CPU separately from the physical team interval.
    auto tail = std::make_unique<Worker>();
    tail->index = 0;
    current_ = tail.get();
    main_.sample_search = true;
    const u64 before = main_.st.espansioni;
    const u64 cpu = nanos(CLOCK_THREAD_CPUTIME_ID);
    auto finish_tail = [&] {
        current_ = nullptr;
        main_.sample_search = false;
        tail->cpu_ns = nanos(CLOCK_THREAD_CPUTIME_ID) - cpu;
        serial_tail_cpu_ns_ = tail->cpu_ns;
        tail->stats.espansioni = main_.st.espansioni - before;
        workers_.push_back(std::move(tail));
        write_samples();
    };
    try { result = serial_finish(root, stalled, result); }
    catch (...) { finish_tail(); throw; }
    finish_tail();
    return result;
}

#ifdef SOLVER_PAR_PROFILE
// Every 10 s: tickets, TT occupancy, archive records, summed worker counters (read
// without synchronisation, approximate), root pn/dn (0/0 = not in the TT) and RSS.
void ParallelTeam::trace_loop(const std::string& path, Clock::time_point t0, const Key& root) {
    std::FILE* f = std::fopen(path.c_str(), "a");
    if (!f) return;
    std::fputs("t_s,spent,occupied,capacity,archive,exp,reexp,repl_open,repl_term,repl_copy,inserts,root_pn,root_dn,rss_mib,thp_mib,node0_pages,node1_pages,root_pn_frame,root_dn_frame,root_open_children\n", f);
    std::unique_lock lk(trace_m_);
    for (;;) {
        const bool last = trace_cv_.wait_for(lk, std::chrono::seconds(10), [&] { return trace_done_; });
        u64 v[6] = {};
        auto add = [&](const Stats& raw) {
            const volatile Stats& st = raw;
            v[0] += st.espansioni; v[1] += st.riespansioni; v[2] += st.tt_sostituzioni_aperte;
            v[3] += st.tt_sostituzioni_terminali; v[4] += st.tt_sostituzioni_copie; v[5] += st.tt_inserimenti;
        };
        for (const auto& w : workers_) {
            add(w->stats);
            if (Worker* r = w->relief.get()) add(r->stats);
        }
        auto team_occupancy = [&] {
            u64 n = main_.tt.occupancy();
            if (levers_.bucket_gate && levers_.shard_occupancy) {
                // The joined workers' counters have already been folded into n.
                const u64 evictions = v[2] + v[3] + v[4];
                return last ? n : std::max(n, v[5] - std::min(v[5], evictions));
            }
            for (auto& part : shards_)
                n += std::atomic_ref<u64>(const_cast<u64&>(part.occupied)).load(std::memory_order_relaxed);
            return n;
        };
        u64 pn = 0, dn = 0;
        {
            const u64 h = key_hash(root);
            std::lock_guard sl(shards_[shard(h)].lock);
            TTLocal local;
            if (auto r = locked_snapshot(root, h, local)) { pn = r.pn(); dn = r.dn(); }
        }
        long rss = 0;
        if (std::FILE* m = std::fopen("/proc/self/statm", "r")) {
            long vsz = 0;
            if (std::fscanf(m, "%ld %ld", &vsz, &rss) != 2) rss = 0;
            std::fclose(m);
        }
        // Anonymous memory backed by transparent huge pages, and resident anonymous memory per
        // NUMA node (the table is first touched by whichever worker inserts there).
        // Walking the page tables costs: every 6th line only (-1 = not read this time).
        static unsigned tick = 0;
        const bool walk = last || tick++ % 6 == 0;
        long thp_kib = -1;
        if (std::FILE* m = walk ? std::fopen("/proc/self/smaps_rollup", "r") : nullptr) {
            char line[256];
            while (std::fgets(line, sizeof line, m))
                if (std::sscanf(line, "AnonHugePages: %ld kB", &thp_kib) == 1) break;
            std::fclose(m);
        }
        long node_pages[2] = {walk ? 0 : -1, walk ? 0 : -1};
        if (std::FILE* m = walk ? std::fopen("/proc/self/numa_maps", "r") : nullptr) {
            char line[4096];
            while (std::fgets(line, sizeof line, m)) {
                if (!std::strstr(line, "anon=")) continue;
                for (int n = 0; n < 2; ++n) {
                    char tag[8];
                    std::snprintf(tag, sizeof tag, " N%d=", n);
                    if (const char* p = std::strstr(line, tag)) node_pages[n] += std::atol(p + std::strlen(tag));
                }
            }
            std::fclose(m);
        }
        // The root's numbers as the leader sees them: its own TT entry can be evicted,
        // its children's states in the leader's depth-0 frame cannot. X to move at the
        // root: pn = min over children, dn = sum (saturated). Unsynchronised, for tracing.
        u64 fpn = 0, fdn = 0, open = 0;
        {
            Session& lead = *workers_.front()->search;
            if (lead.frames_.size() > 0) {
                const std::vector<ChildState>& S = lead.frames_[0].S;
                fpn = INF;
                for (std::size_t i = 0; i < S.size(); ++i) {
                    const volatile ChildState& c = S[i];
                    const Kind k = c.kind;
                    const u64 p = k == Kind::Dim ? 0 : k == Kind::Aperto ? u64(c.pn) : INF;
                    const u64 d = k == Kind::Dim ? INF : k == Kind::Aperto ? u64(c.dn) : 0;
                    fpn = std::min(fpn, p);
                    fdn = std::min<u64>(INF, fdn + d);
                    open += k == Kind::Aperto;
                }
            }
        }
        std::fprintf(f, "%.1f,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%ld,%ld,%ld,%ld,%llu,%llu,%llu\n",
                     micros_since(t0) / 1e6, (unsigned long long)spent_.load(),
                     (unsigned long long)team_occupancy(), (unsigned long long)main_.tt.capacity(),
                     (unsigned long long)archive_size_.load(), (unsigned long long)v[0], (unsigned long long)v[1],
                     (unsigned long long)v[2], (unsigned long long)v[3], (unsigned long long)v[4],
                     (unsigned long long)v[5], (unsigned long long)pn, (unsigned long long)dn, rss * 4096 / (1 << 20),
                     thp_kib / 1024, node_pages[0], node_pages[1], (unsigned long long)fpn,
                     (unsigned long long)fdn, (unsigned long long)open);
        std::fflush(f);
        if (last) break;
    }
    std::fclose(f);
}
#endif

// The table is mapped with MADV_HUGEPAGE, but on a node with fragmented memory the
// faults fall back to 4 KiB pages (37176: 0.5 GB of a 48 GiB table on huge pages).
// MADV_COLLAPSE (Linux >= 6.1) allocates and maps a huge page per 2 MiB range
// synchronously, compacting if needed; the job's threads split the ranges.
void ParallelTeam::huge_table() {
#ifdef __linux__
#ifndef MADV_COLLAPSE
#define MADV_COLLAPSE 25
#endif
#ifndef MADV_POPULATE_WRITE
#define MADV_POPULATE_WRITE 23
#endif
    const u64 start = nanos(CLOCK_MONOTONIC);
    constexpr std::uintptr_t HP = std::uintptr_t(2) << 20;
    std::vector<std::pair<std::uintptr_t, std::uintptr_t>> ranges;
    for (const auto& b : main_.tt.blocks_) {
        if (!b.base || !b.mapped) continue;
        const std::uintptr_t a = (reinterpret_cast<std::uintptr_t>(b.base) + HP - 1) / HP * HP;
        const std::uintptr_t e = (reinterpret_cast<std::uintptr_t>(b.base) + b.len) / HP * HP;
        if (e > a) ranges.emplace_back(a, e);
    }
    std::atomic<u64> ok{0}, total{0};
    std::atomic<int> first_errno{0};
    std::vector<std::thread> pool;
    const unsigned n = std::max(1u, main_.cfg.threads);
    for (unsigned t = 0; t < n; ++t) {
        pool.emplace_back([&, t] {
            for (const auto& [a, e] : ranges) {
                const std::uintptr_t chunks = (e - a) / HP;
                for (std::uintptr_t c = t; c < chunks; c += n) {
                    total.fetch_add(1, std::memory_order_relaxed);
                    // Collapse needs mapped pages: populate the range first (4 KiB zero pages,
                    // or directly a huge page when the kernel finds one), then collapse.
                    void* p = reinterpret_cast<void*>(a + c * HP);
                    if (madvise(p, HP, MADV_POPULATE_WRITE) != 0) { int z = 0; first_errno.compare_exchange_strong(z, errno); }
                    if (madvise(p, HP, MADV_COLLAPSE) == 0) ok.fetch_add(1, std::memory_order_relaxed);
                    else { int z = 0; first_errno.compare_exchange_strong(z, 1000 + errno); }
                }
            }
        });
    }
    for (auto& th : pool) th.join();
    huge_ok_ = ok;
    huge_errno_ = first_errno;
    huge_chunks_ = total;
    huge_ns_ = nanos(CLOCK_MONOTONIC) - start;
#endif
}

// Mask of the root move kept by the measurement option DAMA_GARA_RADICE (docs/worklog/X_MOVE_RACE.md).
// The children of a position are generated in a fixed order, so the mask built at the root's first
// expansion holds for all its later iterations. The certificate stays valid: X needs one move.
const std::uint8_t* Session::root_filter(const Key& n, const std::vector<Key>& F, bool orn) {
    if (root_allow_.size() == F.size()) return root_allow_.data();
    if (!orn) throw InternalError("DAMA_GARA_RADICE: the opponent moves at the root " + inst.text(n));
    root_allow_.assign(F.size(), 0);
    unsigned found = 0;
    for (std::size_t i = 0; i < F.size(); ++i)
        if (inst.text(F[i]) == root_only_) root_allow_[i] = 1, ++found;
    if (found != 1) throw InternalError("DAMA_GARA_RADICE: not a move of the root: " + root_only_);
    return root_allow_.data();
}

RootResult ParallelTeam::serial_finish(const Key& root, bool stalled, RootResult result) {
    if (stalled) {
        ++main_.st.stalli;
        try { main_.closure(root, false); }
        catch (const Interrupt& i) { return {Esito::Ignoto, i.reason}; }
        return main_.search_root(root);
    }
    if (result.esito == Esito::Ignoto && main_.cfg.chiusura_finale) {
        main_.begin_extraction_budget();
        try { main_.closure(root, true); } catch (const Interrupt&) {}
        main_.extraction_phase_ = false;
        main_.resolved(root, result);
    }
    return result;
}
} // namespace solver
