// Node capabilities, no privileged operation and no named shared-memory files.
#include <cerrno>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <fcntl.h>
#include <string>
#include <sys/mman.h>
#include <unistd.h>

void report(const char* name, int result) {
    std::printf("%s result=%d errno=%d %s\n", name, result, result < 0 ? errno : 0, result < 0 ? std::strerror(errno) : "OK");
}
void mapping(int fd, const char* kind) {
    constexpr std::size_t huge = 2u << 20, size = 16u << 20;
    if (::ftruncate(fd, size) != 0) { report("ftruncate", -1); return; }
    void* reserve = ::mmap(nullptr, size + huge, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (reserve == MAP_FAILED) { report("reserve", -1); return; }
    const auto begin = reinterpret_cast<std::uintptr_t>(reserve);
    const auto aligned = (begin + huge - 1) / huge * huge;
    auto* p = static_cast<char*>(::mmap(reinterpret_cast<void*>(aligned), size, PROT_READ | PROT_WRITE,
                                      MAP_SHARED | MAP_FIXED, fd, 0));
    if (p == MAP_FAILED) { report(kind, -1); ::munmap(reserve, size + huge); return; }
    std::memset(p, 1, size);
    char proc[80];
    std::snprintf(proc, sizeof proc, "/proc/self/fd/%d", fd);
    const int readonly = ::open(proc, O_RDONLY | O_CLOEXEC);
    if (readonly < 0) { report("readonly open", -1); ::munmap(reserve, size + huge); return; }
    p = static_cast<char*>(::mmap(reinterpret_cast<void*>(aligned), size, PROT_READ, MAP_SHARED | MAP_FIXED, readonly, 0));
    ::close(readonly);
    if (p == MAP_FAILED) { report("readonly map", -1); ::munmap(reserve, size + huge); return; }
    report("MADV_HUGEPAGE", ::madvise(p, size, MADV_HUGEPAGE));
    report("MADV_COLLAPSE", ::madvise(p, size, 25));
    std::ifstream in("/proc/self/smaps");
    std::string line;
    bool found = false;
    while (std::getline(in, line)) {
        unsigned long first = 0, last = 0;
        if (std::sscanf(line.c_str(), "%lx-%lx", &first, &last) == 2) found = first <= aligned && aligned < last;
        if (found && (line.find("PmdMapped:") != std::string::npos || line.find("HugePages:") != std::string::npos))
            std::printf("%s %s\n", kind, line.c_str());
    }
    ::munmap(reserve, size + huge);
}
int main() {
    int fd = ::memfd_create("apri2-shmem", MFD_CLOEXEC);
    report("memfd shmem", fd);
    if (fd >= 0) { mapping(fd, "shmem"); ::close(fd); }
    fd = ::memfd_create("apri2-hugetlb", MFD_CLOEXEC | MFD_HUGETLB);
    report("memfd hugetlb", fd);
    if (fd >= 0) {
        if (::ftruncate(fd, 2u << 20) != 0) { report("hugetlb size", -1); ::close(fd); return 0; }
        void* p = ::mmap(nullptr, 2u << 20, PROT_READ, MAP_SHARED, fd, 0);
        report("hugetlb mmap", p == MAP_FAILED ? -1 : 0);
        if (p != MAP_FAILED) ::munmap(p, 2u << 20);
        ::close(fd);
    }
}
