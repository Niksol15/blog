# FTLC проти GCC і Clang: код до статті

[Стаття](https://nikitasolonko.dev/uk/posts/ftlc/) порівнює FTLC 0.4.28 з GCC і Clang.

| Файл | Що робить |
|---|---|
| `fetch_deps.sh` | завантажує FTLC, SQLite, Stockfish і RocksDB у `deps/` |
| `measure.py` | міряє час збірки SQLite, Stockfish і RocksDB та швидкість SQLite і Stockfish |
| `test.py` | запускає тести SQLite і Stockfish, зібраних кожним компілятором |
| `alias_bug.cpp` | програма, для якої FTLC генерує неправильний код |

Потрібні Linux на x86-64, GCC, Clang і Python 3.

```sh
./fetch_deps.sh
./measure.py
./test.py
```

FTLC - це завантажений бінарник, тому запускати його краще в ізольованому середовищі без доступу до мережі й домашньої теки.
