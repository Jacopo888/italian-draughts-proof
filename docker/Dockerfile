# Verifier image for the Italian draughts weak solution.
#
# Builds, from the sources of this repository, the project's checker (dama_verify), the database tool
# (egdb_tool) and the independent second checker (sc5), with tools/verification/build.sh, on a pinned Ubuntu
# 24.04 base. The image contains NO endgame database and NO certificates: you mount them as volumes.
#
#   docker build -t italian-draughts-proof -f docker/Dockerfile .
#   docker run --rm italian-draughts-proof help
#
# See docker/README.md for the volumes and the commands.

# Ubuntu 24.04 (noble), dated tag pinned by digest. g++ 13, CMake 3.28.
ARG BASE=ubuntu:noble-20261110.1@sha256:562111b88caa79c71391c0c4d3c2114a7d5c35915c20561fd893cb1e07929e6b

FROM ${BASE} AS build
RUN apt-get update \
 && apt-get install -y --no-install-recommends g++ cmake ninja-build make ca-certificates \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/dama/src
# Only what the three programs are built from (the trusted base verify/, egdb_raw/, docs/REGOLE.md, and sc5.cpp)
# plus the kit's scripts and lists. .dockerignore keeps everything else out of the build context.
COPY verify/ verify/
COPY egdb_raw/ egdb_raw/
COPY docs/REGOLE.md docs/REGOLE.md
COPY tools/audit/5/sc5.cpp tools/audit/5/sc5.cpp
COPY tools/audit/3/results/db_2_10.SHA256SUMS tools/audit/3/results/db_2_10.SHA256SUMS
COPY tools/verification/ tools/verification/
COPY certificates/MANIFEST.tsv certificates/MANIFEST.tsv
RUN SRC=/opt/dama/src BUILD=/opt/dama/build sh tools/verification/build.sh

FROM ${BASE}
# time: peak memory of the long runs (run_verifier.sh uses /usr/bin/time -v); python3: quick_check.py.
RUN apt-get update \
 && apt-get install -y --no-install-recommends time python3 \
 && rm -rf /var/lib/apt/lists/*
COPY --from=build /opt/dama/src /opt/dama/src
COPY --from=build /opt/dama/build/verify/dama_verify /opt/dama/build/verify/dama_verify
COPY --from=build /opt/dama/build/egdb_raw/egdb_tool /opt/dama/build/egdb_raw/egdb_tool
COPY --from=build /opt/dama/build/sc5/sc5 /opt/dama/build/sc5/sc5
COPY docker/dama-check.sh /usr/local/bin/dama-check
RUN sed -i 's/\r$//' /usr/local/bin/dama-check && chmod 755 /usr/local/bin/dama-check \
 && sh /opt/dama/src/tools/verification/make_kit.sh /opt/dama/kit > /dev/null \
 && ln -s /data/white /opt/dama/kit/white && ln -s /data/black /opt/dama/kit/black \
 && mkdir -p /work \
 && sha256sum /opt/dama/build/verify/dama_verify /opt/dama/build/egdb_raw/egdb_tool /opt/dama/build/sc5/sc5 \
      > /opt/dama/build/SHA256SUMS
WORKDIR /work
ENTRYPOINT ["/usr/local/bin/dama-check"]
CMD ["help"]
