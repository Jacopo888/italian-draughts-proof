// Keep one unnamed shmem image alive across execs. No named /dev/shm files.
// IMAGE N serial|parallel EXEC [ARGS...] -- @IMAGE@ is replaced with its fd path.
#include <algorithm>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <fstream>
#include <string>
#include <vector>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/wait.h>
#include <unistd.h>

struct Stats { unsigned long long rss = 0, pss = 0, pmd = 0; };
Stats stats(pid_t pid) {
    std::ifstream in("/proc/" + std::to_string(pid) + "/smaps");
    std::string line;
    bool image = false;
    Stats out;
    while (std::getline(in, line)) {
        unsigned long a = 0, b = 0;
        if (std::sscanf(line.c_str(), "%lx-%lx", &a, &b) == 2)
            image = line.find("memfd:apri2-shared-index") != std::string::npos;
        if (!image) continue;
        unsigned long long n = 0;
        if (std::sscanf(line.c_str(), "Rss: %llu", &n) == 1) out.rss += n;
        if (std::sscanf(line.c_str(), "Pss: %llu", &n) == 1) out.pss += n;
        if (std::sscanf(line.c_str(), "ShmemPmdMapped: %llu", &n) == 1) out.pmd += n;
    }
    return out;
}
int main(int argc, char** argv) {
    if (argc < 5) return 2;
    const int count = std::atoi(argv[2]);
    const bool parallel = std::string(argv[3]) == "parallel";
    if (count < 1 || count > 28) return 2;
    const int input = ::open(argv[1], O_RDONLY | O_CLOEXEC);
    const int fd = ::memfd_create("apri2-shared-index", 0);  // deliberately inherited by exec
    if (input < 0 || fd < 0) { std::perror("shmem open"); return 1; }
    std::vector<char> buffer(1u << 20);
    unsigned long long bytes = 0;
    for (;;) {
        const ssize_t n = ::read(input, buffer.data(), buffer.size());
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) { std::perror("shmem read"); return 1; }
        if (n == 0) break;
        ssize_t done = 0;
        while (done < n) {
            const ssize_t w = ::write(fd, buffer.data() + done, static_cast<std::size_t>(n - done));
            if (w < 0 && errno == EINTR) continue;
            if (w <= 0) { std::perror("shmem write"); return 1; }
            done += w;
        }
        bytes += static_cast<unsigned long long>(n);
    }
    ::close(input);
    const std::string path = "/proc/self/fd/" + std::to_string(fd);
    std::vector<std::string> args;
    for (int i = 4; i < argc; ++i) args.emplace_back(std::string(argv[i]) == "@IMAGE@" ? path : argv[i]);
    std::vector<char*> call;
    for (auto& s : args) call.push_back(s.data());
    call.push_back(nullptr);
    const pid_t parent = ::getpid();
    auto start = [&] {
        const pid_t child = ::fork();
        if (child == 0) {
            if (::prctl(PR_SET_PDEATHSIG, SIGKILL) != 0 || ::getppid() != parent) ::_exit(99);
            if (::setenv("DAMA_EGDB_INDEX_IMAGE", path.c_str(), 1) != 0) ::_exit(99);
            ::execv(call[0], call.data());
            ::_exit(127);
        }
        return child;
    };
    int result = 0;
    auto record = [&](int status) {
        if (!WIFEXITED(status) || WEXITSTATUS(status) != 0) result = WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
    };
    Stats peak;
    if (parallel) {
        std::vector<pid_t> children;
        for (int i = 0; i < count; ++i) {
            const pid_t child = start();
            if (child < 0) { std::perror("shmem fork"); return 1; }
            children.push_back(child);
        }
        while (!children.empty()) {
            Stats sum;
            for (pid_t child : children) {
                const auto s = stats(child);
                sum.rss += s.rss; sum.pss += s.pss; sum.pmd += s.pmd;
            }
            peak.rss = std::max(peak.rss, sum.rss); peak.pss = std::max(peak.pss, sum.pss); peak.pmd = std::max(peak.pmd, sum.pmd);
            for (std::size_t i = 0; i < children.size();) {
                int status = 0;
                const pid_t r = ::waitpid(children[i], &status, WNOHANG);
                if (r < 0 && errno != EINTR) { std::perror("shmem wait"); return 1; }
                if (r > 0) { record(status); children.erase(children.begin() + static_cast<std::ptrdiff_t>(i)); }
                else ++i;
            }
            if (!children.empty()) ::usleep(20000);
        }
    } else {
        // No smaps sampling during timings.
        for (int i = 0; i < count; ++i) {
            const pid_t child = start();
            if (child < 0) { std::perror("shmem fork"); return 1; }
            int status = 0;
            pid_t r;
            do r = ::waitpid(child, &status, 0); while (r < 0 && errno == EINTR);
            if (r < 0) { std::perror("shmem wait"); return 1; }
            record(status);
        }
    }
    std::fprintf(stderr, "shmem bytes=%llu children=%d observed=%d peak_image_rss_kib=%llu peak_image_pss_kib=%llu peak_shmem_pmd_kib=%llu\n",
                 bytes, count, parallel, peak.rss, peak.pss, peak.pmd);
    ::close(fd);
    return result;
}
