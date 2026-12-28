#!/bin/bash
# Download FTLC 0.4.28, SQLite 3.55.0, Stockfish 19 with its neural network and RocksDB 11.14.0 into deps/.
set -eu
cd "$(dirname "$0")"; mkdir -p deps
get() { curl -sSfL -o "deps/$1" "$2"; }
get ftlc https://github.com/rysana-os/ftlc/releases/download/0.4.28/ftlc-x64-linux &
get ftlc-src.tar.gz https://github.com/rysana-os/ftlc/archive/refs/tags/0.4.28.tar.gz &
get sqlite.zip https://sqlite.org/2026/sqlite-amalgamation-3550000.zip &
get sqlite-src.zip https://sqlite.org/2026/sqlite-src-3550000.zip &
get stockfish.tar.gz https://github.com/official-stockfish/Stockfish/archive/refs/tags/sf_19.tar.gz &
get rocksdb.tar.gz https://github.com/meta/rocksdb/archive/refs/tags/v11.14.0.tar.gz &
get nn-1a298aa575a0.nnue https://tests.stockfishchess.org/api/nn/nn-1a298aa575a0.nnue &
wait
sha256sum -c <<'SUMS'
aa745a5c199ed656c109e4dc41fb6d251168a2a8b29cbc4eab0aae382271665c  deps/ftlc
1a298aa575a085434d29027978dc36867fe9c5bcea9376654b7a8eba1e52dfc2  deps/nn-1a298aa575a0.nnue
SUMS
for a in sqlite sqlite-src; do unzip -q -o deps/$a.zip -d deps; done
for a in ftlc-src stockfish rocksdb; do tar xf deps/$a.tar.gz -C deps; done
rm deps/*.zip deps/*.tar.gz
chmod +x deps/ftlc
