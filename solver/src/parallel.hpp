// Fixed-capacity, single-job df-pn. Only compiled into dama_solver_par.
#pragma once
#include "search.hpp"
#include "par_profile.hpp"
#include "par_saturazione.hpp"

#include <atomic>
#include <condition_variable>
#include <mutex>
#include <optional>
#include <pthread.h>
#include <linux/futex.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <immintrin.h>

namespace solver {

// TT shard lock. Critical sections are a few cache misses long, so a short spin
// avoids the futex sleep/wake that std::mutex pays under contention (Drepper's
// three-state mutex: 0 free, 1 locked, 2 locked with sleepers).
class ShardMutex {
    std::atomic<std::uint32_t> state_{0};
    void wake() { syscall(SYS_futex, reinterpret_cast<std::uint32_t*>(&state_), FUTEX_WAKE_PRIVATE, 1, nullptr, nullptr, 0); }
    void sleep() { syscall(SYS_futex, reinterpret_cast<std::uint32_t*>(&state_), FUTEX_WAIT_PRIVATE, 2, nullptr, nullptr, 0); }
public:
    bool try_lock() {
        std::uint32_t free = 0;
        return state_.compare_exchange_strong(free, 1, std::memory_order_acquire, std::memory_order_relaxed);
    }
    void lock() {
        for (int i = 0; i < 64; ++i) {
            if (state_.load(std::memory_order_relaxed) == 0 && try_lock()) return;
            _mm_pause();
        }
        while (state_.exchange(2, std::memory_order_acquire) != 0) sleep();
    }
    void unlock() {
        if (state_.exchange(0, std::memory_order_release) == 2) wake();
    }
};

// Second level of the split (docs/worklog/X_MOVE_RACE.md §6): a search that has the listed X node `index` of its
// path below its innermost activation unwinds to that node's activation, which reads its children again.
struct NodeRecall { std::size_t index; };
// A second-level line's own move at its node is refuted: its search task ends (the node is not refuted).
struct LineRefuted {};

class ParallelTeam {
public:
    explicit ParallelTeam(Session& main);
    RootResult run(const Key& root);
    ChildState state(Session& s, const Key& k, u64 h, int depth, TTEntry copy = {}, std::uint8_t prepared = 255);
    // revision: the entry's revision when the activation read it; expansions: the activation's own
    // (read by the measurement build's saturation registry only).
    void update(TTEntry copy, u64 h, u64 revision, u64 expansions = 0);
    void component(const std::vector<std::tuple<Key, bool, Key>>& records);
    void loss(const Key& k, bool choice, const Key& witness, std::int64_t rank);
    void ticket();
    void await_owner(const Key& k, u64 h);
    // The leader's root frame at each root iteration (Session::root_watch_, docs/worklog/X_MOVE_RACE.md).
    void root_numbers(const std::vector<Key>& F, const std::vector<ChildState>& S, int chosen);
    // Live numbers of the root move searched by line `line` (0: the leader's current move).
    void line_numbers(unsigned line, const Key& move, u64 pn, u64 dn);
    // Second level (DAMA_GARA_LIVELLO2): listed X nodes, the mask of the moves a search of line `line` keeps at
    // one of them (nullptr: every move), and the refutation of that kept move (true: the caller is the node's
    // second-level line; false: the node is opened to every move for the others).
    bool level2_on() const { return !nodes2_.empty(); }
    bool level2_listed(const Key& n) const { return nodes2_index_.count(n) != 0; }
    const std::uint8_t* node_mask(const Key& n, const std::vector<Key>& F, unsigned line, std::vector<std::uint8_t>& buf);
    bool node_refuted(const Key& n, unsigned line);
#ifdef SOLVER_PAR_PROFILE
    // Saturation registry (par_saturazione.hpp): one expansion of k, as the table saw it.
    void sat_expand(const Key& k, u64 h, bool first_in_table) {
        if (sat_.sampled(h)) sat_.expand(k, h, first_in_table, spent_.load(std::memory_order_relaxed));
    }
#endif
    void prefetch(u64 h) const {
#ifdef SOLVER_VERSIONED_RECORDS
        main_.tt.prefetch_shared(h);
#elif !defined(SOLVER_TT_CONTROL)
        main_.tt.prefetch(h);
#else
        (void)h;  // this experimental prefetch reads mutable occupancy bytes
#endif
    }
    // Shard of a key of hash h (archive shards; Session::TeamArchive after the team).
    static unsigned shard_of(const TT& tt, u64 h) { return unsigned(tt.bucket(h) % shard_count); }
#ifdef SOLVER_PAR_PROFILE
    // Test bench of the tail after the team (docs/worklog/SERIAL_TAIL.md), measurement
    // builds only: DAMA_SERA_DUMP=<file> saves the sharded archive when the team ends;
    // replay() (run_job, DAMA_SERA_REPLAY=<file>) skips the search and starts the tail
    // from such a file, with the same options (same table: same shard of every key).
    static RootResult replay(Session& main, const Key& root, const std::string& path);
#endif

    // Only the owner reads the linked frames. A newly idle helper signals demand;
    // the next descent examines the entire live spine, including older forks.
    struct Choice {
        int chosen = -1;
        std::shared_ptr<std::atomic<bool>> cancelled;
        void select(int index);
    };
    struct Descent {
        const Key& parent;
        const std::vector<Key>& children;
        const std::vector<ChildState>& states;
        int best;
        bool at_x;
        u64 proof_slack;
        Choice& choice;
        Descent* previous;
        bool fork;
        Descent(ParallelTeam& team, const Key& parent, const std::vector<Key>& children,
                const std::vector<ChildState>& states, int best, bool at_x, Choice& choice, u64 proof_slack);
        ~Descent();
    };
    struct Meter {
        Key key;
        u64 start = 0, tick = 0, cpu = 0;
        explicit Meter(const Key& k);
        void pause();
        void resume();
        ~Meter();
    };

private:
    using Edge = std::pair<Key, Key>;
    struct Task {
        Key key;
        u64 id = 0;
        unsigned generation = 0, depth = 0;
        std::vector<Edge> choices;
        std::vector<std::shared_ptr<std::atomic<bool>>> dependencies;
        u64 proof_limit = INF, disproof_limit = INF;
        bool seed = false;  // the task that searches its split line's root move
        unsigned line = 0;  // root line (docs/worklog/X_MOVE_RACE.md): 0 = the leader's, k = the k-th other X move
    };
    struct Sample { Key key; u64 task, time, cpu; };
    struct alignas(64) Worker {  // own lines: hot per-thread counters
        ParallelTeam* team;
        unsigned index;
        Stats stats;
        std::unique_ptr<Instance> view;
        // The worker's own copy of the job's configuration (lever own_config), on its own lines.
        struct alignas(64) OwnConfig { Config cfg; };
        std::unique_ptr<OwnConfig> own_cfg;
        std::unique_ptr<Session> search;
        pthread_t thread{};
        Task task;
        // The physical slot's inbox is protected by scheduler_. Its running
        // task and spine belong exclusively to its OS thread.
        bool available = false;
        std::optional<Task> inbox;
        std::unique_ptr<Worker> relief;
        bool helping_while_waiting = false;
        Descent* spine = nullptr;
        std::vector<Descent*> forks;  // owner only, shallowest first
        std::condition_variable changed;
        u64 waiting_on = UINT64_MAX;
        u64 donations = 0, completed = 0, collisions = 0, cpu_ns = 0;
        u64 claim_sleep_ns = 0, no_inbox_ns = 0, abandoned_inbox = 0;
        struct LockMeter { u64 calls = 0, sampled = 0, blocked = 0, wait_ns = 0; };
        LockMeter table_lock, scheduler_lock;
        unsigned max_depth = 0, max_generation = 0;
        u64 tickets = 0;  // expansion tickets drawn from spent_ and not yet used (ticket blocks)
#ifdef SOLVER_PAR_PROFILE
        std::uint64_t prof[parprof::N] = {};  // rdtsc ticks per category, physical threads only
#endif
        std::vector<Sample> samples;
        std::vector<u64> cancelled_tasks;
        std::vector<std::pair<u64, std::vector<Edge>>> sampled_tasks;
    };
    struct alignas(64) Shard {
        ShardMutex lock;
        std::uint32_t revision = 0;
        CompactArchive archive;
        u64 occupied = 0;  // fresh TT slots filled under this lock (shard occupancy lever)
    };
    static_assert(sizeof(Shard) == 64, "lock, revision, archive header and occupancy in one cache line");
    // Where each shard's archive control bytes are, for prefetching without the shard's line:
    // read-mostly (rewritten only when that archive grows), so it stays in every core's cache.
    struct ArchiveView { const std::uint8_t* ctrl = nullptr; u64 cap = 0; };
    // Rate levers (docs/PORTATA_PER_NODO.md), read once from the environment when the team is built.
    struct Levers {
        u64 ticket_block = 64;          // DAMA_PORTATA_BIGLIETTI=N: tickets drawn per CAS of spent_ (1 = old)
        bool shard_occupancy = true;    // DAMA_PORTATA_OCCUPAZIONE=0 off: TT occupancy counted per shard
        bool archive_prefetch = true;   // DAMA_PORTATA_PREFETCH_ARCHIVIO=0 off: archive slot of a new child
        bool own_config = true;         // DAMA_PORTATA_CFG_PROPRIA=0 off: each worker reads its own Config copy
        // DAMA_SATURA_RIMPIAZZO=1 on: a full bucket keeps the open and INDIZIO entries of expanded positions
        // (docs/worklog/TABLE_SATURATION.md section 12); off by default.
        bool keep_expanded = false;
        bool bucket_gate = false;       // DAMA_TT_BUCKET_GATE=1: use bucket-local TT writer locks
    };
    static constexpr unsigned shard_count = 256;
    Session& main_;
    Config local_cfg_;
    Levers levers_;
    std::array<Shard, shard_count> shards_;
    alignas(64) std::array<ArchiveView, shard_count> archive_views_{};
    std::vector<std::unique_ptr<Worker>> workers_;
    unsigned started_ = 0;
    // Separate cache lines: spent_ is written on every expansion, stop_ and idle_ are
    // read on every expansion and descent, the scheduler and archive counters change
    // at other rates. Sharing one line made every expansion a coherence miss.
    alignas(64) std::atomic<u64> spent_{0};
    alignas(64) std::atomic<u64> archive_size_{0};
    alignas(64) std::mutex scheduler_;
    alignas(64) std::atomic<unsigned> idle_{0};
    std::atomic<bool> stop_{false};
    alignas(64) std::array<std::atomic<unsigned>, 1024> claim_filter_{};
    alignas(64) std::unordered_map<Key, u64, KeyHash> claims_;
    std::unordered_map<u64, u64> waiting_;
    std::unordered_set<u64> passage_;
    u64 next_id_ = 1;
    std::exception_ptr failure_;
    std::string budget_stop_;
    static thread_local Worker* current_;
    u64 team_ns_ = 0, merge_ns_ = 0, serial_tail_cpu_ns_ = 0;
    // Back the shared table with huge pages before the team starts (populate + MADV_COLLAPSE).
    u64 huge_ns_ = 0, huge_ok_ = 0, huge_chunks_ = 0;
    int huge_errno_ = 0;  // first failure: errno of POPULATE_WRITE, or 1000 + errno of COLLAPSE
    void huge_table();
    // Root watch and trace (docs/worklog/X_MOVE_RACE.md). DAMA_GARA_TRACCIA=<file>: every DAMA_GARA_PASSO
    // seconds (default 2) one line with the tickets, the archive, how tasks ended and the numbers of
    // every root move as the leader last computed them. Tasks end per physical slot: proved, proved
    // conditionally, disproved, open (threshold exit), cancelled (X choice changed above), yield or
    // stop, other; counts then expansions. Then the watch of the leader's root move (§5c): its first
    // choice node and two levels of choices below, as the archive and the table hold them (watch_probe,
    // trace thread only). A write error or any exception ends the trace; the search never sees it.
    enum TaskEnd { EndProved, EndConditional, EndDisproved, EndOpen, EndCancelled, EndYield, EndOther, EndKinds };
    std::unique_ptr<std::array<std::atomic<u64>, 2 * EndKinds>[]> ends_;
    std::mutex root_m_;
    std::vector<std::string> root_texts_;
    std::vector<ChildState> root_states_;
    int root_chosen_ = -1;
    u64 root_iterations_ = 0, root_switches_ = 0;
    std::string gara_trace_;
    double gara_step_ = 2;
    std::mutex gara_m_;
    std::condition_variable gara_cv_;
    bool gara_done_ = false;
    void gara_trace_loop(const std::string& path, Clock::time_point t0);
    char watch_probe(const Key& k, u64& pn, u64& dn);
    // Conditional split of the root (docs/worklog/X_MOVE_RACE.md §3), off unless DAMA_GARA_DIVISA=1. Once the
    // team has drawn `signal` tickets without a result, up to `extra` other open X moves at the root whose
    // pn is within `factor` of the best are each given to a line of `quota` workers (same team, same
    // table): one task searches that move to its end, its replies are donated within the line. The
    // leader's root leaves those moves out. A line whose move is proved sends the leader back to the root
    // (which then closes on it); a line whose pn exceeds `bad` times the best other move is cancelled and
    // its move returns to the leader. Reviewed every `review` tickets.
    struct Split {
        bool on = false;
        u64 signal = 2'000'000'000, review = 64'000'000;
        double factor = 4, bad = 8;
        unsigned extra = 2, quota = 0;  // quota 0: a third of the team per line
        // DAMA_GARA_ELENCO=<file>: root moves (child positions, one per line) in an order computed outside
        // (e.g. Kingsrow's scores). When given, the lines take the first moves of the list that are open and
        // not the leader's, in list order, without the pn filter; moves not listed get no line.
        std::vector<std::string> order;
        bool soft = true;  // DAMA_GARA_MORBIDE=0: rigid shares (a line at its share never gives a worker)
    } split_;
    struct Line {
        unsigned move = 0;  // index among the root's children
        Key child;
        std::shared_ptr<std::atomic<bool>> cancel;
        u64 seed = 0;      // id of the task that searches the move (0: not given to a worker yet)
        bool live = false, pending = false;
        u64 started = 0, ended = 0;  // tickets at its start and end
        std::string end;   // proved, disproved, bad, open (team stopped)
        int node2 = -1;    // second-level line: index in nodes2_ (its search task is rooted at that X node)
        int parent = -1;   // second-level line: the line whose share it takes half of
        unsigned quota = 0;
        bool wants = true;  // its last donation scan found an open reply (only such a line keeps free helpers)
    };
    struct Node2 {         // a listed X node; fields after `order` under root_m_
        Key node, under;   // the node and the root move above it
        Key second_key;    // the node's second listed move: the second-level line's search task is rooted there
        std::vector<std::string> order;  // its moves, Kingsrow's order (the first two are used)
        int first = -1, second = -1;     // their indices among the node's children (resolved at first use)
        int sub = -1;                    // its second-level line
        bool sub_live = false, parent_open = false;
    };
    std::vector<Node2> nodes2_;
    std::unordered_map<Key, std::size_t, KeyHash> nodes2_index_;  // fixed after the constructor
    std::vector<Key> recalled_;                                    // under root_m_
    alignas(64) std::atomic<u64> recall_epoch_{0};
    void check_recall();
    std::vector<Line> lines_;            // under scheduler_; [0] is the leader's
    std::vector<unsigned> line_active_;  // under scheduler_: tasks running or in an inbox, per line
    std::vector<Key> root_keys_;         // under root_m_
    struct LineView { Key move{}; u64 pn = 0, dn = 0; bool set = false; };
    static constexpr unsigned max_lines = 16;
    std::array<LineView, max_lines> line_views_{};  // under root_m_
    // Donations under the split, per line, under scheduler_ (trace rows 'shares'): calls of donate() by a donor
    // of the line, workers given, calls refused because the line was at its share, calls that ended with idle
    // helpers left and no open reply on the donor's forks, replies on offer found by the scan.
    struct DonationCount { u64 calls = 0, given = 0, refused = 0, nowork = 0, offered = 0; };
    std::array<DonationCount, max_lines> donation_{};
    std::vector<std::uint8_t> root_mask_;  // under root_m_: 1 = a move the leader keeps
    alignas(64) std::atomic<u64> split_next_{UINT64_MAX};
    std::atomic<bool> root_recheck_{false};
    u64 split_reviews_ = 0;
    void split_review(u64 spent);
    void serve_seeds();
    unsigned line_cap(unsigned line) const;
    unsigned share_missing(unsigned line) const;
    void task_done(const Task& t, int end);
public:
    // The leader's mask of root moves under the split (Session::mid, path index 0); nullptr = all.
    const std::uint8_t* root_mask(std::vector<std::uint8_t>& copy);
    bool split_on() const { return split_.on; }
private:
#ifdef SOLVER_PAR_PROFILE
    u64 tsc0_ = 0, tsc1_ = 0;
    void trace_loop(const std::string& path, Clock::time_point t0, const Key& root);
    parsat::Registry sat_;
    u64 sat_spent() const { return spent_.load(std::memory_order_relaxed); }
    std::mutex trace_m_;
    std::condition_variable trace_cv_;
    bool trace_done_ = false;
#endif

    unsigned shard(u64 h) const;
    template <class Mutex>
    std::unique_lock<Mutex> measured_lock(Mutex& mutex, Worker::LockMeter& meter);
#ifdef SOLVER_VERSIONED_RECORDS
    void lock_bucket(TT::BucketGate& gate, u64 h);
#endif
    void reserve_records(u64 count);
    void publish_one(const Key& k, bool np, bool choice, const Key& witness, std::uint32_t rank);
    void archive_grew(unsigned id);
    void prefetch_archive(u64 h) const;
    void return_tickets();
    void mark_copy(const Key& k, u64 h, bool np);
    TTEntry locked_snapshot(const Key& k, u64 h, TTLocal& local);
    void wake_all();
    std::unique_ptr<Worker> make_worker(unsigned index);
    void donate();
    void helper(Worker& w);
    int execute(Worker& w, Task task);  // how the task ended (TaskEnd)
    void release_claim(const Key& k);
    static void* entry(void* w);
    void join();
    void finish(bool keep_shards);
#ifdef SOLVER_PAR_PROFILE
    void dump_archive(const std::string& path) const;
#endif
    Key root_{};
    RootResult serial_finish(const Key& root, bool stalled, RootResult result);
    void write_samples();
};
} // namespace solver
