# FTLC against GCC and Clang: code behind the article

The article ([English](https://nikitasolonko.dev/en/posts/ftlc/), [Ukrainian](https://nikitasolonko.dev/uk/posts/ftlc/)) compares FTLC 0.4.28 with GCC and Clang.

| File | What it does |
|---|---|
| `fetch_deps.sh` | downloads FTLC, SQLite, Stockfish and RocksDB into `deps/` |
| `measure.py` | measures the build time and peak memory of SQLite, Stockfish and RocksDB, and the speed of SQLite and Stockfish |
| `test.py` | runs the tests of SQLite and Stockfish built with each compiler |
| `alias_bug.cpp` | a program FTLC generates wrong code for |

Requires Linux on x86-64, GCC, Clang and Python 3.

```sh
./fetch_deps.sh
./measure.py
./test.py
```

FTLC is a downloaded binary, so it is better to run it in an isolated environment without access to the network or your home directory.
