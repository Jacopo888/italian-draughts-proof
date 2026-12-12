# Experiments are patched only in node-local source copies. SOL_FULLDB=1.
set -euo pipefail
trap 'rm -rf -- "$SCRATCH"' EXIT
export CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
FULL=${DAMA_EGDB_FULL:?}
{
cmake -S egdb_raw -B "$SCRATCH/check-raw" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$SCRATCH/check-raw" --target egdb_unit_tests egdb_io_tests
"$SCRATCH/check-raw/egdb_unit_tests" --opening "$SCRATCH/opening"
"$SCRATCH/check-raw/egdb_unit_tests" --write-synthetic "$SCRATCH/synthetic"
"$SCRATCH/check-raw/egdb_io_tests" "$SCRATCH/synthetic"
cmake -S egdb -B "$SCRATCH/check-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$SCRATCH/check-egdb" --target egdb_unit_tests
"$SCRATCH/check-egdb/egdb_unit_tests" --synthetic "$SCRATCH/synthetic"
} > "$OUT/regressioni.log" 2>&1
g++ -std=c++20 -O2 -Wall -Wextra egdb/cluster_jobs/apri2_probe.cpp -o "$SCRATCH/probe"
"$SCRATCH/probe" > "$OUT/pagine.log" 2>&1
mkdir -p "$SCRATCH/v"
tar -xzf egdb/cluster_jobs/apri2_correzioni.tar.gz -C "$SCRATCH/v"
mkdir -p "$SCRATCH/v/egdb/cluster_jobs"
cp egdb/cluster_jobs/apri2_crc32c.hpp "$SCRATCH/v/egdb/cluster_jobs/"
python3 - "$SCRATCH/v/egdb_raw/src/idx1.cpp" <<'PY'
import pathlib,sys
p=pathlib.Path(sys.argv[1]); s=p.read_text()
a="""        while (!at_end() && t_[pos_] >= '0' && t_[pos_] <= '9') ++pos_;"""
b="""        std::uint64_t v = 0;
        while (!at_end() && t_[pos_] >= '0' && t_[pos_] <= '9') {
            v = v * 10 + static_cast<std::uint64_t>(t_[pos_] - '0');
            ++pos_;
        }"""
assert s.count(a)==1; s=s.replace(a,b)
a="""        std::uint64_t v = 0;
        for (std::size_t i = start; i < pos_; ++i) v = v * 10 + static_cast<std::uint64_t>(t_[i] - '0');
"""
assert s.count(a)==1; p.write_text(s.replace(a,''))
PY
build_variant() {
  local variant=$1; shift
  cmake -S "$SCRATCH/v/egdb" -B "$SCRATCH/$variant" -G Ninja -DCMAKE_BUILD_TYPE=Release "$@"
  cmake --build "$SCRATCH/$variant" --target egdb_apertura egdb_bench_native egdb_db_tests_native
}
build_variant number > "$OUT/build_number.log" 2>&1
# Second small candidate: remove zero-filling the input buffer before read().
python3 - "$SCRATCH/v/egdb_raw/src/database.cpp" <<'PY'
import pathlib,sys
p=pathlib.Path(sys.argv[1]); s=p.read_text(); s=s.replace('#include <map>', '#include <map>\n#include <limits>')
s=s.replace('std::string read_whole(', 'std::unique_ptr<char[]> read_whole(')
s=s.replace('    std::string text;\n', '')
s=s.replace('if (size >= text.max_size())', 'if (size >= std::numeric_limits<std::size_t>::max())')
s=s.replace('    text.resize(static_cast<std::size_t>(size) + 1);', '    std::unique_ptr<char[]> text(new char[static_cast<std::size_t>(size) + 1]);')
s=s.replace('while (got < text.size())', 'while (got < size + 1)')
s=s.replace('text.data() + got, std::min<std::size_t>(text.size() - got, 1u << 30)', 'text.get() + got, std::min<std::size_t>(size + 1 - got, 1u << 30)')
s=s.replace('    text.resize(got);\n', '')
s=s.replace('const std::string text = read_whole(', 'const auto text = read_whole(')
s=s.replace('crc32(text.data(), text.size())', 'crc32(text.get(), f.idx_size)')
s=s.replace('parse_idx1(text, idx_name)', 'parse_idx1(std::string_view(text.get(), f.idx_size), idx_name)')
p.write_text(s)
PY
build_variant buffer > "$OUT/build_buffer.log" 2>&1
build_variant bucket0 -DCMAKE_CXX_FLAGS=-DEGDB_BUCKET_BITS=0 > "$OUT/build_bucket0.log" 2>&1
# CRC-32C hardware avoids making corruption detection the new opening bottleneck.
python3 - "$SCRATCH/v/egdb/src/image.cpp" <<'PY'
import pathlib,sys
p=pathlib.Path(sys.argv[1]);s=p.read_text()
s=s.replace('#include "internal.hpp"', '#include "internal.hpp"\n#include "../cluster_jobs/apri2_crc32c.hpp"')
s=s.replace('kVersion = 2', 'kVersion = 3')
s=s.replace('fmt::crc32(&h, sizeof h)', 'image_crc_update(0, &h, sizeof h)')
s=s.replace('fmt::crc32_update(', 'image_crc_update(')
p.write_text(s)
PY
build_variant crc > "$OUT/build_crc.log" 2>&1
g++ -std=c++20 -O2 -Wall -Wextra -I "$SCRATCH/v/egdb/cluster_jobs" -x c++ -o "$SCRATCH/check_crc" - <<'CPP'
#include "apri2_crc32c.hpp"
#include <random>
int main() {
  using namespace egdb::detail;
  if (image_crc_update(0, "123456789", 9) != 0xe3069283u) return 1;
  std::mt19937 rng(19); unsigned char data[1040];
  for (auto& v : data) v = static_cast<unsigned char>(rng());
  for (int offset=0;offset<8;++offset) for (int n=0;n<=1024;++n) {
    const auto seed=static_cast<std::uint32_t>(rng());
    if (image_crc_update(seed,data+offset,n) != image_crc_soft(seed,data+offset,n)) return 2;
    const int half=n/2;
    if (image_crc_update(image_crc_update(seed,data+offset,half),data+offset+half,n-half) != image_crc_soft(seed,data+offset,n)) return 3;
  }
}
CPP
"$SCRATCH/check_crc"
python3 - "$SCRATCH/v/egdb/src/lookup.cpp" <<'PY'
import pathlib,sys
p=pathlib.Path(sys.argv[1]);s=p.read_text()
a='    std::uint32_t k = s.bucket[index >> s.bucket_shift];'
assert s.count(a)==1
p.write_text(s.replace(a,a+'\n    __builtin_prefetch(&lines[s.first + k]);'))
PY
build_variant prefetch > "$OUT/build_prefetch.log" 2>&1
python3 - "$SCRATCH/v/egdb/src/open.cpp" "$SCRATCH/v/egdb/src/lookup.cpp" <<'PY'
import pathlib,sys
p=pathlib.Path(sys.argv[1]);s=p.read_text()
for a in ('start_region = Region(nblocks * 4, options.huge_pages)',
          'meta_region = Region(nblocks * 2, options.huge_pages)',
          'bucket_region = Region(nbuckets * 4, options.huge_pages)'):
    assert s.count(a)==1;s=s.replace(a,a.replace('options.huge_pages','false'))
p.write_text(s)
lookup=pathlib.Path(sys.argv[2]);lookup.write_text(lookup.read_text().replace('    __builtin_prefetch(&lines[s.first + k]);\n',''))
PY
build_variant index4k > "$OUT/build_index4k.log" 2>&1
# Let the load generated by compilation decay before single-thread timings.
for attempt in $(seq 1 24); do
  awk '{exit !($1 <= 2)}' /proc/loadavg && break
  sleep 5
done
if ! awk '{exit !($1 <= 2)}' /proc/loadavg; then echo "nodo occupato: nessuna misura utilizzabile"; exit 0; fi
A="$BUILD/apri2-base/egdb_apertura"
F="$BUILD/apri2-fix/egdb_apertura"
for rep in 1 2 3; do
  echo "ripetizione $rep carico $(cut -d' ' -f1-3 /proc/loadavg)"
  for v in base fix number buffer crc; do
    B="$SCRATCH/$v/egdb_apertura"; [ "$v" != base ] || B="$A"; [ "$v" != fix ] || B="$F"
    echo "variante $v"
    for k in 1 3 51; do
      echo "fette $k"; "$B" raw "$FULL" --pigra --posizioni 1000 --fette "$k" --seme 7
    done
    "$B" raw "$FULL" --posizioni 1000 --fette 3
    "$B" egdb "$FULL" --indice "$SCRATCH/image_$v" --posizioni 1000 --fette 3
  done
done
for rep in 1 2 3; do
  echo "benchmark $rep carico $(cut -d' ' -f1-3 /proc/loadavg)"
  for v in private image copy image_nohuge copy_nohuge bucket0 prefetch index4k; do
    B="$SCRATCH/buffer/egdb_bench_native"
    opts=(); [ "$v" = private ] || opts=(--index-image "$SCRATCH/image_fix")
    case $v in copy*) opts+=(--index-image-huge-copy);; esac
    case $v in *nohuge) opts+=(--no-huge-pages);; esac
    if [ "$v" = bucket0 ]; then B="$SCRATCH/bucket0/egdb_bench_native"; opts=(--index-image "$SCRATCH/image_bucket0"); fi
    if [ "$v" = prefetch ]; then B="$SCRATCH/prefetch/egdb_bench_native"; opts=(--index-image "$SCRATCH/image_prefetch"); fi
    if [ "$v" = index4k ]; then B="$SCRATCH/index4k/egdb_bench_native"; opts=(); fi
    "$B" --db "$FULL" "${opts[@]}" --n 2000000 --raw-n 20000 --reps 3 --pieces 9-10 --workloads random,search > "$OUT/bench_${v}_$rep.tsv"
  done
done
echo "carico finale $(cut -d' ' -f1-3 /proc/loadavg)"
