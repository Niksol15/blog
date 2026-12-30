---
title: "Is FTLC Really 405 Times Faster Than GCC?"
date: 2026-12-28
description: "I tried the new C++ compiler FTLC on SQLite, Stockfish and RocksDB, compared build times and program speed with GCC and Clang, and dug into a bug in its optimizer."
tags: ["C++", "Compilers", "FTLC", "GCC", "Clang"]
categories: ["Programming"]
---

Hi! On December 25, a company called Rysana released [FTLC](https://github.com/rysana-os/ftlc), a new open-source C23 and C++23 compiler. Its [website](https://rysana.com/ftlc) promises that it builds programs 405 times faster than GCC 16, and that the programs themselves run 1.21 times faster.

I tried FTLC on SQLite, Stockfish and RocksDB. With the same number of threads it built them 23-87 times faster than GCC, but the programs it compiles run no faster than the ones compiled with GCC. At the end I'll show a small program that FTLC miscompiled.

I ran the measurements on a Ryzen 7 7700X (8 cores, 16 threads), and the tables show the median of several runs. The scripts are [in the blog's repository](https://github.com/Niksol15/blog/tree/master/resources/ftlc).

All the measurements are for FTLC 0.4.28, and on December 30 I also checked version 0.5.6. The bug I cover at the end is already fixed in it. RocksDB now builds without changes to its code, but takes about 1.5 times as long. Build times for SQLite and Stockfish and the speed of the programs have barely changed.

## What FTLC Is

FTLC isn't built on LLVM. Its C++ standard library and libc are [its own](https://github.com/rysana-os/ftlc/blob/master/docs/start-here.md) too. [According to](https://news.ycombinator.com/item?id=51058167) one of the developers, AI agents did a lot of the work, but FTLC was engineered by humans over years of R&D.

The main limitation is that all of a program's code has to be compiled with FTLC. It [won't link](https://github.com/rysana-os/ftlc/blob/master/docs/differences.md#building) a library built with GCC or Clang. So you need the source code of every dependency, and FTLC has to be able to compile it. It doesn't create shared libraries either: the output is always a single executable. On Linux it's statically linked. On macOS and Windows it dynamically links only the system libraries.

FTLC's best-supported platform is x86-64 Linux, and that's where I ran all the measurements in this post. Other platforms, such as macOS and Windows, are still [experimental](https://github.com/rysana-os/ftlc/blob/master/docs/targets.md).

## SQLite

SQLite 3.55 is written in C, and its code is also distributed as a single file, `sqlite3.c`. The command-line shell is built from a separate C file that gets linked with SQLite. Time to build the shell with `-O3`, in seconds:

| Threads | 1 | 2 | 4 | 8 | 16 |
|---|---|---|---|---|---|
| GCC 16.2 | 23.9 | 19.5 | 19.5 | 19.7 | 19.4 |
| Clang 23.1 | 9.2 | 7.2 | 7.2 | 7.4 | 7.2 |
| FTLC 0.4.28 | 1.03 | 0.61 | 0.37 | 0.26 | 0.22 |

GCC and Clang compile each file in a single thread. With two threads the shell's file is compiled in parallel with `sqlite3.c`, and more threads don't help, because there are only two files. FTLC parallelizes the compilation of even a single file. With 16 threads it's 87 times faster than GCC and 32 times faster than Clang.

Now let's see how fast SQLite itself runs. It has its own benchmark for that, [speedtest1](https://www.sqlite.org/cpu.html), which runs typical database queries:

| | GCC | Clang | FTLC |
|---|---|---|---|
| Time, seconds (lower is better) | 1.76 | 1.89 | 1.86 |

FTLC is 5-6% slower than GCC and roughly on par with Clang. Keep in mind that with GCC and Clang the program uses glibc, while with FTLC it uses FTLC's own libc, so the difference may not come from optimizations alone.

From SQLite's test suite I ran [fuzzcheck](https://www.sqlite.org/testing.html#fuzzcheck), which checks SQLite on inputs found by fuzzing. It passes with all three compilers.

## Stockfish

Stockfish 19 is a chess engine written in C++. FTLC couldn't build it without changes. Stockfish embeds the weights of its neural network into the executable through inline assembly, and FTLC doesn't compile that part. I turned it off with a compile option in all three builds, so that the engine reads the weights from disk.

Build time with `-O3`, LTO and AVX2, in seconds:

| Threads | 1 | 2 | 4 | 8 | 16 |
|---|---|---|---|---|---|
| GCC | 28.0 | 17.3 | 12.7 | 10.1 | 9.2 |
| Clang | 18.1 | 10.2 | 6.7 | 4.9 | 4.4 |
| FTLC | 0.49 | 0.32 | 0.23 | 0.19 | 0.18 |

There are 26 files here, so GCC and Clang gain more from extra threads. But Stockfish's Makefile sets up LTO so that linking runs in a single thread, and with GCC that takes 6.5 of the 9.2 seconds. FTLC builds all of Stockfish in half a second even with one thread.

The speed of a chess engine is the number of positions it can search per second. Stockfish measures it with the built-in `bench` command, which I ran in one thread:

| | GCC | Clang | FTLC |
|---|---|---|---|
| Million positions per second (higher is better) | 1.95 | 2.08 | 1.93 |

Here FTLC is on par with GCC and 7% slower than Clang.

Stockfish's tests also pass with all three compilers.

## RocksDB

RocksDB is a key-value database from Meta. It's written in C++, and programs embed it as a library. The FTLC website uses its build as an example: 2 seconds against 19 minutes with GCC.

RocksDB 11.14 didn't build for me without changes. FTLC failed to compile this line:

```cpp
std::vector<ReadLock> locks(mutexes.begin(), mutexes.end());
```

`ReadLock` can be neither copied nor moved. When a vector is constructed from a pair of iterators like these, the standard [doesn't require](https://eel.is/c++draft/sequence.reqmts#8) that, because the size is known in advance and the elements are constructed in place right away. But `std::vector` in FTLC did require it, which was already a known [bug](https://github.com/rysana-os/ftlc/issues/254). I replaced `std::vector` with `std::deque` in this line, and everything built. Build time with 16 threads, in seconds:

| GCC | Clang | FTLC |
|---|---|---|
| 76.1 | 53.7 | 2.2 |

So the 2 seconds are real. The 19 minutes are for GCC on a single thread, as the caption under the chart says. If you give both of them 16 threads, FTLC is 35 times faster. It used a bit over 2 GB of memory, while all the GCC processes together used almost 9 GB. I didn't measure the speed of RocksDB itself.

## Comparing With the Website's Numbers

The 405x on the website is an average over 25 projects, but the site doesn't say which projects they are or how many threads were used. With the same number of threads, the most I got was 87x. If you compare GCC in one thread with FTLC in 16, Stockfish builds about 150 times faster.

The programs didn't run 1.21 times faster either. SQLite compiled with FTLC runs 5-6% slower than SQLite compiled with GCC, and for Stockfish there's almost no difference between them.

Daniel Lemire, one of the authors of simdjson, [got](https://lemire.me/blog/2026/12/26/a-c-compiler-that-is-40-times-faster-than-gcc/) similar results on his own libraries. On a single core FTLC compiled them 41 times faster than GCC, and the code was 8% slower on average. Only five of the libraries built without changes. For the rest he had to fix the code or the build.

## Why FTLC Compiles Faster

FTLC compiles the whole program at once, so it reads each header only once. For Stockfish that saves a lot, because GCC and Clang spend more than half of the build time on headers. But even without the headers GCC still needs 11 seconds, while FTLC does everything in half a second.

SQLite is a different story. It has only two files, and GCC and Clang spend about 0.3 seconds on parsing, headers included. Almost all the remaining time goes into optimizations and code generation. So FTLC either does this stage much faster or does fewer optimizations. The documentation doesn't say which.

## A Bug in the Optimizer

This program should print 13, but with FTLC it [printed](https://godbolt.org/z/9v98cqWPz) 12:

```cpp
struct Point {
    int x;
    int y;
};

[[gnu::noinline]] int increment_then_sum(const Point& point, int& value) {
    ++value;
    return point.x + point.y;
}

int main() {
    Point position{5, 7};
    std::println("{}", increment_then_sum(position, position.y));
}
```

`value` refers to `position.y`, so after `++value` it holds 8, and 5 + 8 = 13. That's what GCC and Clang [print](https://godbolt.org/z/7T1Efxja9). `const` doesn't get in the way here: it forbids changing the object through the `point` reference, but `position` itself isn't const.

Let's look at the assembly. GCC with `-O3`:

```asm
increment_then_sum(Point const&, int&):
        addl    $1, (%rsi)
        movl    (%rdi), %eax
        addl    4(%rdi), %eax
        ret
```

FTLC:

```asm
increment_then_sum:
        addl    $0x1,(%rsi)
        movl    $0xc,%eax
        retq
```

The function increments `position.y` but returns `0xc`, which is 12.

Why? FTLC sees the whole program, so it knows that the function is called only once and that `position` holds 5 and 7 at that point. So it puts these numbers straight into the function. This optimization is called interprocedural constant propagation. It's only valid if nothing writes to `position` before its fields are read. FTLC [checked](https://github.com/rysana-os/ftlc/blob/0.4.28/src/ir/constants.cpp#L1582) whether another pointer to `position` was passed to the function, but it missed a pointer to its field `position.y`. If you remove `[[gnu::noinline]]`, the program prints 13.

I took the example from an [issue](https://github.com/rysana-os/ftlc/issues/333) opened on December 27 and rewrote it a little. The bug was fixed the next day. But at the end of December the repository still had [almost 30 open issues](https://github.com/rysana-os/ftlc/issues?q=is%3Aissue+is%3Aopen+%22wrong+code%22+in%3Atitle) with "wrong code" in the title.

## Conclusion

The idea is interesting, and the speedup is real, but it's smaller than advertised. It also comes at a cost: you have to build all your dependencies from source, and the code doesn't always compile without changes. On top of that, the compiler is still too immature, and the scariest part is having bugs in it and not being able to trust it. So for now I wouldn't use FTLC for anything but experiments.
