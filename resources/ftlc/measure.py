#!/usr/bin/env python3
"""Build time of SQLite, Stockfish and RocksDB with GCC, Clang and FTLC, and the speed of what they build.

Usage: ./measure.py [build] [speed] [phases] [rocksdb] [memory]     all by default, about 45 minutes

build   Every compiler on 1, 2, 4, 8 and 16 threads. GCC and Clang compile each file in its own process, like
        `make -jN`, and then link. FTLC compiles the whole program with one command and `-j N`. Its cache is off.
speed   speedtest1 of SQLite and `bench` of Stockfish, one thread, pinned to one core.
phases  How much of the build is parsing, and how much of that is headers.
rocksdb The library with its simple_example.cc on 16 threads, without optional dependencies.
memory  Peak memory of the same builds on 16 threads: all compiler processes together and the largest one.

Prints the median and the largest deviation from it. Run fetch_deps.sh first. For stable numbers close everything
else and choose the performance power profile. Threads are pinned to the first N CPUs: here 0-7 are separate cores
and 8-15 are their second threads.
"""

import os
import re
import shlex
import statistics
import subprocess
import sys
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DEPS = Path(__file__).resolve().parent / "deps"
SQLITE = DEPS / "sqlite-amalgamation-3550000"
SPEEDTEST = DEPS / "sqlite-src-3550000/test/speedtest1.c"
STOCKFISH = DEPS / "Stockfish-sf_19/src"
ROCKSDB = DEPS / "rocksdb-11.14.0"
NETWORK = DEPS / "nn-1a298aa575a0.nnue"
OUT = Path("/tmp/ftlc-measure")

COMPILERS = ["gcc", "clang", "ftlc"]
THREADS = [1, 2, 4, 8, 16]
ROUNDS = 3
FTLC_RUNS_PER_ROUND = 3  # its builds are short, so they get more runs


def run(*command, cwd=None):
    result = subprocess.run([str(c) for c in command], cwd=cwd, capture_output=True, text=True)
    if result.returncode:
        sys.exit(f"{shlex.join(str(c) for c in command)[:500]}...\nfailed:\n{result.stderr[:4000]}")
    return result.stdout + result.stderr


def timed(action):
    start = time.perf_counter()
    action()
    return time.perf_counter() - start


SQLITE_FLAGS = dict.fromkeys(COMPILERS, ["-O3", "-w", f"-I{SQLITE}"])
# What `make build ARCH=x86-64-bmi2` of Stockfish 19 passes to every compiler, and its additions for GCC and Clang.
# NNUE_EMBEDDING_OFF is ours: FTLC doesn't compile the inline assembly that puts the network into the executable.
STOCKFISH_COMMON = """-O3 -std=c++17 -fno-exceptions -m64 -DNDEBUG -funroll-loops -DIS_64BIT -msse -msse3 -mpopcnt
    -DUSE_POPCNT -DUSE_AVX2 -mavx2 -mbmi -DUSE_SSE41 -msse4.1 -DUSE_SSSE3 -mssse3 -DUSE_SSE2 -msse2 -DUSE_PEXT -mbmi2
    -DARCH=x86-64-bmi2 -flto -DNNUE_EMBEDDING_OFF -w""".split()
STOCKFISH_FLAGS = {
    "gcc": [*STOCKFISH_COMMON, *"-fno-ipa-cp-clone -fconstexpr-ops-limit=500000000 -flto-partition=one".split()],
    "clang": [*STOCKFISH_COMMON, *"""-flax-vector-conversions=none -fconstexpr-steps=500000000 -flto=full
        -Xclang -mllvm -Xclang -inline-threshold=500""".split()],
    "ftlc": STOCKFISH_COMMON,
}
STOCKFISH_FILES = [file for pattern in ["*.cpp", "nnue/*.cpp", "nnue/*/*.cpp", "syzygy/*.cpp"]
                   for file in sorted(STOCKFISH.glob(pattern))]


def build(compiler, flags, files, output, threads, cpp=False):
    if compiler == "ftlc":
        run(DEPS / "ftlc", *flags, "-j", threads, *files, "-o", output, "-lm", "-lpthread")
        return
    if cpp:
        compiler = {"gcc": "g++", "clang": "clang++"}[compiler]
    objects = [OUT / f"{output.name}-{i}.o" for i in range(len(files))]
    with ThreadPoolExecutor(threads) as pool:
        list(pool.map(lambda file, obj: run(compiler, *flags, "-c", file, "-o", obj), files, objects))
    run(compiler, *flags, *objects, "-o", output, "-lm", "-lpthread")


def build_sqlite(compiler, threads):
    files = [SQLITE / "sqlite3.c", SQLITE / "shell.c"]
    build(compiler, SQLITE_FLAGS[compiler], files, OUT / f"sqlite-{compiler}", threads)


def build_stockfish(compiler, threads):
    build(compiler, STOCKFISH_FLAGS[compiler], STOCKFISH_FILES, OUT / f"stockfish-{compiler}", threads, cpp=True)


def rocksdb_files():
    """LIB_SOURCES of src.mk with build_version.cc, which the Makefile generates, and an example with main().

    One line of backup_engine.cc is changed for every compiler: FTLC 0.4.28 rejects a std::vector of elements that
    can't be moved, constructed from a range (https://github.com/rysana-os/ftlc/issues/254).
    """
    sources = re.search(r"^LIB_SOURCES =(.*?)\n\n", (ROCKSDB / "src.mk").read_text(), re.S | re.M)[1]
    names = sources.replace("\\", " ").split()
    version = OUT / "build_version.cc"
    template = (ROCKSDB / "util/build_version.cc.in").read_text()
    version.write_text(re.sub(r"@\w+@", "", template.replace("@GIT_MOD@", "0")))
    patched = OUT / "backup_engine.cc"
    code = (ROCKSDB / "utilities/backup/backup_engine.cc").read_text()
    code = code.replace("std::vector<ReadLock> locks(", "std::deque<ReadLock> locks(")
    patched.write_text("#include <deque>\n" + code)
    replaced = {"util/build_version.cc": version, "utilities/backup/backup_engine.cc": patched}
    files = [replaced.get(name, ROCKSDB / name) for name in names if name.endswith(".cc")]
    return [*files, ROCKSDB / "examples/simple_example.cc"]


ROCKSDB_FLAGS = ["-O3", "-DNDEBUG", "-std=c++20", "-w", f"-I{ROCKSDB}", f"-I{ROCKSDB}/include",
                 "-DOS_LINUX", "-DROCKSDB_PLATFORM_POSIX", "-DROCKSDB_LIB_IO_POSIX"]


def build_rocksdb(compiler, threads):
    build(compiler, ROCKSDB_FLAGS, rocksdb_files(), OUT / f"rocksdb-{compiler}", threads, cpp=True)


def measure_rocksdb():
    os.sched_setaffinity(0, range(16))
    samples = defaultdict(list)
    for _ in range(2):
        for compiler in COMPILERS:
            for _ in range(FTLC_RUNS_PER_ROUND if compiler == "ftlc" else 1):
                samples[compiler].append(timed(lambda: build_rocksdb(compiler, 16)))
            run(OUT / f"rocksdb-{compiler}")
    report(f"RocksDB, {len(rocksdb_files())} files: build on 16 threads, seconds", samples)


def peak_memory(action):
    """Peak memory of all processes the action starts and of the largest one, GB. Shared pages count once (PSS)."""
    peaks = [0, 0]
    finished = threading.Event()

    def watch():
        while not finished.wait(0.02):
            sizes = [0]
            for process in Path("/proc").glob("[0-9]*"):
                try:
                    if int(process.name) != os.getpid() and os.getpgid(int(process.name)) == os.getpgrp():
                        sizes.append(int(re.search(r"^Pss:\s+(\d+)", (process / "smaps_rollup").read_text(), re.M)[1]))
                except (OSError, TypeError):
                    pass  # the process has finished
            peaks[:] = max(peaks[0], sum(sizes)), max(peaks[1], max(sizes))

    watcher = threading.Thread(target=watch)
    watcher.start()
    try:
        action()
    finally:
        finished.set()
        watcher.join()
    return [kilobytes * 1024 / 1e9 for kilobytes in peaks]


def measure_memory():
    os.sched_setaffinity(0, range(16))
    print("\nPeak memory of a build on 16 threads, GB")
    for project, build_project in [("SQLite", build_sqlite), ("Stockfish", build_stockfish), ("RocksDB", build_rocksdb)]:
        for compiler in COMPILERS:
            total, largest = peak_memory(lambda: build_project(compiler, 16))
            print(f"  {project + ', ' + compiler:22} {total:6.2f}, the largest process {largest:5.2f}", flush=True)


def report(title, samples):
    print(f"\n{title}")
    for name, values in samples.items():
        median = statistics.median(values)
        deviation = max(abs(v - median) for v in values) / median
        print(f"  {name:22} {median:8.3f}   ±{deviation:4.1%}, {len(values)} runs", flush=True)


def measure_builds():
    for project, build_project in [("SQLite", build_sqlite), ("Stockfish", build_stockfish)]:
        samples = defaultdict(list)
        for _ in range(ROUNDS):
            for threads in THREADS:
                os.sched_setaffinity(0, range(threads))
                for compiler in COMPILERS:
                    for _ in range(FTLC_RUNS_PER_ROUND if compiler == "ftlc" else 1):
                        samples[f"{compiler}, {threads}"].append(timed(lambda: build_project(compiler, threads)))
        by_compiler = sorted(samples, key=lambda name: COMPILERS.index(name.split(",")[0]))
        report(f"{project}: build, seconds", {name: samples[name] for name in by_compiler})


def measure_speed():
    os.sched_setaffinity(0, range(os.cpu_count()))
    for compiler in COMPILERS:
        build(compiler, SQLITE_FLAGS[compiler], [SQLITE / "sqlite3.c", SPEEDTEST], OUT / f"speedtest1-{compiler}", 16)
        build_stockfish(compiler, 16)
    (OUT / NETWORK.name).unlink(missing_ok=True)
    (OUT / NETWORK.name).symlink_to(NETWORK)

    os.sched_setaffinity(0, {2})
    seconds, nodes = defaultdict(list), defaultdict(list)
    for _ in range(20):
        for compiler in COMPILERS:
            output = run(OUT / f"speedtest1-{compiler}", "--memdb")
            seconds[compiler].append(float(re.search(r"TOTAL[. ]+([\d.]+)s", output)[1]))
    for _ in range(10):
        for compiler in COMPILERS:
            output = run(OUT / f"stockfish-{compiler}", "bench", cwd=OUT)
            nodes[compiler].append(int(re.search(r"Nodes/second\s*: (\d+)", output)[1]) / 1e6)
    report("SQLite: speedtest1 with an in-memory database, seconds", seconds)
    report("Stockfish: bench, million nodes per second", nodes)


def only_includes(source):
    """The file without everything but #include and the conditionals around it."""
    joined = source.read_text().replace("\\\n", "")
    directive = re.compile(r"\s*#\s*(include|if|ifdef|ifndef|elif|else|endif)\b")
    return "\n".join(line for line in joined.splitlines() if directive.match(line)) + "\n"


def measure_phases():
    os.sched_setaffinity(0, {2})
    headers = OUT / "headers"
    headers.mkdir(exist_ok=True)
    stripped = [headers / f"{i}-{source.name}" for i, source in enumerate(STOCKFISH_FILES)]
    for source, file in zip(STOCKFISH_FILES, stripped):
        file.write_text(only_includes(source))
    samples = defaultdict(list)
    for _ in range(ROUNDS):
        for compiler, cpp in [("gcc", "g++"), ("clang", "clang++")]:
            for name in ["sqlite3.c", "shell.c"]:
                parse = [compiler, *SQLITE_FLAGS[compiler], "-fsyntax-only", SQLITE / name]
                samples[f"{compiler}, {name}"].append(timed(lambda: run(*parse)))
            parse = [cpp, *STOCKFISH_FLAGS[compiler], "-fsyntax-only"]
            samples[f"{compiler}, Stockfish"].append(timed(lambda: [run(*parse, s) for s in STOCKFISH_FILES]))
            samples[f"{compiler}, its headers"].append(
                timed(lambda: [run(*parse, f"-I{s.parent}", f) for s, f in zip(STOCKFISH_FILES, stripped)]))
        run("gcc", *SQLITE_FLAGS["gcc"], "-S", SQLITE / "sqlite3.c", "-o", OUT / "sqlite3.s")
        samples["as after gcc, sqlite3.c"].append(timed(lambda: run("as", OUT / "sqlite3.s", "-o", OUT / "sqlite3.o")))
    report("Parsing only, one thread, seconds", samples)


if __name__ == "__main__":
    parts = {"build": measure_builds, "speed": measure_speed, "phases": measure_phases, "rocksdb": measure_rocksdb,
             "memory": measure_memory}
    chosen = sys.argv[1:] or list(parts)
    if not set(chosen) <= set(parts):
        sys.exit(__doc__)
    os.environ["FTLC_NOCACHE"] = "1"
    OUT.mkdir(exist_ok=True)
    for compiler in ["gcc", "clang", DEPS / "ftlc"]:
        print(run(compiler, "--version").splitlines()[0])
    for part in chosen:
        parts[part]()
