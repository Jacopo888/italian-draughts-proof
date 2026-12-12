// Fault injection for the actual library read loop; no database installation.
// Linked with --wrap so neither production hooks nor a second parser are needed.
#include "egdb_raw/egdb_raw.hpp"

#include <algorithm>
#include <cerrno>
#include <filesystem>
#include <iostream>
#include <new>
#include <unistd.h>

namespace {
std::size_t fail_size = 0, calls = 0, largest = 0;
bool short_reads = false, allocation_failed = false;
std::size_t descriptors() {
    return static_cast<std::size_t>(std::distance(std::filesystem::directory_iterator("/proc/self/fd"),
                                                 std::filesystem::directory_iterator{}));
}
}
extern "C" void* __real__Znwm(std::size_t);
extern "C" void* __wrap__Znwm(std::size_t n) {
    if (fail_size && n == fail_size + 1) {  // original string: an additional terminator
        fail_size = 0;
        allocation_failed = true;
        throw std::bad_alloc();
    }
    return __real__Znwm(n);
}
extern "C" void* __real__Znam(std::size_t);
extern "C" void* __wrap__Znam(std::size_t n) {
    if (fail_size && n == fail_size) {  // owned char buffer
        fail_size = 0;
        allocation_failed = true;
        throw std::bad_alloc();
    }
    return __real__Znam(n);
}
extern "C" ssize_t __real_read(int, void*, std::size_t);
extern "C" ssize_t __wrap_read(int fd, void* p, std::size_t n) {
    if (!short_reads) return __real_read(fd, p, n);
    largest = std::max(largest, n);
    if (++calls == 1) { errno = EINTR; return -1; }
    return __real_read(fd, p, std::min<std::size_t>(7, n));
}

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    using egdb_raw::Database;
    try {
        const std::string dir = argv[1];
        auto eager = Database::open(dir);
        auto lazy = Database::open(dir, 10, Database::Loading::OnFirstUse);
        const auto before = descriptors();
        // read_whole reserves expected+1 bytes to detect growth. The wrappers
        // support both its old string and its current uninitialised buffer.
        fail_size = std::filesystem::file_size(dir + "/db4.idx1") + 1;
        try { lazy->coverage({2, 0, 2, 0}, egdb_raw::Color::Black); }
        catch (const std::bad_alloc&) {}
        fail_size = 0;
        if (!allocation_failed || descriptors() != before) {
            std::cerr << "allocation failure leaked an index descriptor\n";
            return 1;
        }
        lazy = Database::open(dir, 10, Database::Loading::OnFirstUse);
        short_reads = true;
        lazy->load_all();
        short_reads = false;
        const auto a = eager->verify_crc(), b = lazy->verify_crc();
        if (calls < 3 || largest > (1u << 30) || a.files.size() != b.files.size()) return 1;
        for (std::size_t i = 0; i < a.files.size(); ++i)
            if (a.files[i].actual != b.files[i].actual) return 1;
        std::cout << "bad_alloc: no descriptor leak; EINTR and 7-byte short reads: identical CRCs\n";
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
