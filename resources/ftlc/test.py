#!/usr/bin/env python3
"""Do SQLite and Stockfish built with GCC, Clang and FTLC pass their own tests, and what does alias_bug.cpp print?

Usage: ./test.py     about three minutes; it checks correctness only, so everything runs in parallel

SQLite     fuzzcheck, the part of its tests that needs no Tcl, with the options and files from its main.mk.
Stockfish  signature.sh, perft.sh, reprosearch.sh and instrumented.py. TestSyzygy is left out: its tablebases
           have to be downloaded separately.
"""

import os
import re
import shlex
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from measure import COMPILERS, DEPS, NETWORK, OUT, SQLITE, STOCKFISH, build, build_stockfish, run

SQLITE_SOURCE = DEPS / "sqlite-src-3550000"
STOCKFISH_NODES = "2497913"  # "Bench:" in the commit of Stockfish 19


def check(compiler, name, command, directory):
    result = subprocess.run([str(c) for c in command], cwd=directory, capture_output=True, text=True)
    output = result.stdout + result.stderr
    passed = result.returncode == 0 and "FAILED" not in output
    print(f"{compiler:6} {name:24} {'passed' if passed else 'FAILED'}", flush=True)
    if not passed:
        print(output[-2000:])
    return passed


def makefile_list(name):
    text = (SQLITE_SOURCE / "main.mk").read_text()
    values = re.findall(rf"^{name}\s*\+?=((?:.*\\\n)*.*)", text, re.M)
    return shlex.split(" ".join(values).replace("\\\n", " ").replace("$(TOP)", str(SQLITE_SOURCE)))


def sqlite_tests(compiler):
    flags = ["-O3", "-w", f"-I{SQLITE}", "-DSQLITE_THREADSAFE=0", *makefile_list("FUZZCHECK_OPT")]
    files = [SQLITE / f if f == "sqlite3.c" else f for f in makefile_list("FUZZCHECK_SRC")]
    fuzzcheck = OUT / f"fuzzcheck-{compiler}"
    build(compiler, flags, files, fuzzcheck, 8)
    for database in sorted((SQLITE_SOURCE / "test").glob("fuzzdata*.db")):
        copy = OUT / f"{compiler}-{database.name}"
        shutil.copy(database, copy)
        yield compiler, f"fuzzcheck {database.stem}", [fuzzcheck, copy], OUT


def stockfish_tests(compiler):
    directory = OUT / f"stockfish-tests-{compiler}"
    shutil.rmtree(directory, ignore_errors=True)
    shutil.copytree(STOCKFISH.parent / "tests", directory / "tests")
    (directory / "src").mkdir()
    for place in [directory, directory / "src"]:
        (place / NETWORK.name).symlink_to(NETWORK)
    build_stockfish(compiler, 8)
    shutil.copy(OUT / f"stockfish-{compiler}", directory / "stockfish")

    instrumented = directory / "tests/instrumented.py"
    lines = instrumented.read_text().splitlines(keepends=True)
    instrumented.write_text("".join(l for l in lines if l.strip() not in ("Syzygy.download_syzygy()", "TestSyzygy,")))

    yield compiler, "signature.sh", ["bash", "tests/signature.sh", STOCKFISH_NODES], directory
    yield compiler, "perft.sh", ["bash", "tests/perft.sh"], directory
    yield compiler, "reprosearch.sh", ["bash", "tests/reprosearch.sh"], directory
    yield compiler, "instrumented.py", ["python3", "tests/instrumented.py", "--none", "./stockfish"], directory


def alias_bug(compiler):
    program = OUT / f"alias_bug-{compiler}"
    build(compiler, ["-std=c++23", "-O3"], [Path(__file__).parent / "alias_bug.cpp"], program, 1, cpp=True)
    print(f"{compiler:6} alias_bug.cpp prints {run(program).strip()}, should be 13", flush=True)


if __name__ == "__main__":
    if sys.argv[1:]:
        sys.exit(__doc__)
    os.environ["FTLC_NOCACHE"] = "1"
    OUT.mkdir(exist_ok=True)
    for compiler in COMPILERS:
        alias_bug(compiler)
    tests = [test for compiler in COMPILERS for make in [sqlite_tests, stockfish_tests] for test in make(compiler)]
    with ThreadPoolExecutor(12) as pool:
        results = list(pool.map(lambda test: check(*test), tests))
    print(f"{sum(results)} of {len(results)} passed")
    sys.exit(not all(results))
