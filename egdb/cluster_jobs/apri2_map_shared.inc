// Called only for a valid image size on tmpfs/shmem. MAP_FIXED replaces
// only this function's own PROT_NONE reservation.
void* map_shared_image(int fd, std::size_t size) {
    constexpr std::size_t huge = 2u << 20;
    const long page = ::sysconf(_SC_PAGESIZE);
    if (page <= 0 || huge % static_cast<std::size_t>(page) != 0)
        return ::mmap(nullptr, size, PROT_READ, MAP_SHARED, fd, 0);
    const auto unit = static_cast<std::size_t>(page);
    if (size > std::numeric_limits<std::size_t>::max() - huge - unit) return MAP_FAILED;
    const std::size_t mapped = (size + unit - 1) / unit * unit;
    void* reserve = ::mmap(nullptr, mapped + huge, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (reserve == MAP_FAILED) return reserve;
    const auto begin = reinterpret_cast<std::uintptr_t>(reserve);
    const auto aligned = (begin + huge - 1) / huge * huge;
    const std::size_t prefix = aligned - begin;
    void* p = ::mmap(reinterpret_cast<void*>(aligned), mapped, PROT_READ, MAP_SHARED | MAP_FIXED, fd, 0);
    if (p == MAP_FAILED) { ::munmap(reserve, mapped + huge); return p; }
    if (prefix) ::munmap(reserve, prefix);
    ::munmap(static_cast<char*>(p) + mapped, huge - prefix);
    return p;
}
