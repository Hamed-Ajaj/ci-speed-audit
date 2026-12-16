#!/usr/bin/env python3
"""Simulate test sharding before you change CI.

Given per-file timings (from ci_timings.py --json, or a CSV "file,seconds"),
estimate for 1..N shards: the slowest shard, wall time, and billed minutes
once per-shard overhead (checkout, install, boot) is added. More shards cut
wall time but add overhead to the bill; this shows where that stops paying.

  python3 shard_sim.py timings.json --max-shards 8 --overhead 90
  python3 shard_sim.py timings.json --shards 4 --show
  python3 shard_sim.py timings.json --lists shard1.txt shard2.txt shard3.txt

Strategies:
  balanced  greedy longest-first by measured time (what a timing-aware splitter
            such as pytest-split or a custom sequencer can reach)
  naive     files sorted by path, cut into equal-count chunks (a rough stand-in
            for a split that ignores time)
  --lists   the real assignment your runner makes: one file per shard listing
            its test files (e.g. what the runner prints/lists for --shard=i/N)

Timings are summed per-file test time on ONE worker. If a shard runs W workers
in parallel, pass --workers W and the estimate divides by it (optimistic).

Stdlib only.
"""
import argparse
import csv
import heapq
import json
import sys


def load_timings(path):
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    try:
        data = json.loads(text)
        return {str(name): float(value) for name, value in data.items()}
    except ValueError:
        rows = csv.reader(text.splitlines())
        return {row[0]: float(row[1]) for row in rows if len(row) >= 2 and _is_number(row[1])}


def _is_number(value):
    try:
        float(value)
        return True
    except ValueError:
        return False


def balanced(timings, shard_count):
    heap = [(0.0, index) for index in range(shard_count)]
    shards = [[] for _ in range(shard_count)]
    loads = [0.0] * shard_count
    for name, value in sorted(timings.items(), key=lambda item: (-item[1], item[0])):
        load, index = heapq.heappop(heap)
        shards[index].append(name)
        loads[index] = load + value
        heapq.heappush(heap, (loads[index], index))
    return shards


def naive(timings, shard_count):
    names = sorted(timings)
    size = -(-len(names) // shard_count)  # ceil
    shards = [names[i * size:(i + 1) * size] for i in range(shard_count)]
    return shards


def shard_loads(shards, timings):
    return [sum(timings.get(name, 0.0) for name in shard) for shard in shards]


def summarize(loads, overhead, workers):
    per_shard = [load / workers for load in loads]
    slowest = max(per_shard)
    return {
        "slowest_shard_s": slowest,
        "fastest_shard_s": min(per_shard),
        "imbalance": (slowest / (sum(per_shard) / len(per_shard))) if sum(per_shard) else 1.0,
        "wall_s": overhead + slowest,
        "billed_min": (len(loads) * overhead + sum(per_shard)) / 60,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("timings", help="JSON {file: seconds} or CSV file,seconds")
    parser.add_argument("--max-shards", type=int, default=8)
    parser.add_argument("--shards", type=int, help="show a single shard count")
    parser.add_argument("--overhead", type=float, default=60.0,
                        help="fixed seconds per shard before tests run: checkout, install, build, boot (default 60)")
    parser.add_argument("--workers", type=int, default=1, help="parallel workers inside each shard (default 1)")
    parser.add_argument("--show", action="store_true", help="list the files in each balanced shard")
    parser.add_argument("--lists", nargs="+", help="real shard assignment: one text file of test paths per shard")
    args = parser.parse_args(argv)

    timings = load_timings(args.timings)
    if not timings:
        print("No timings loaded.", file=sys.stderr)
        return 1
    total = sum(timings.values())
    print(f"{len(timings)} files, {total:.0f}s summed test time, overhead {args.overhead:.0f}s/shard, "
          f"{args.workers} worker(s)/shard\n")

    if args.lists:
        shards = []
        for path in args.lists:
            with open(path, encoding="utf-8") as handle:
                shards.append([line.strip() for line in handle if line.strip()])
        missing = [name for shard in shards for name in shard if name not in timings]
        loads = shard_loads(shards, timings)
        stats = summarize(loads, args.overhead, args.workers)
        print("Real assignment from --lists:")
        for index, load in enumerate(loads, 1):
            print(f"  shard {index}: {load / args.workers:7.0f}s  ({len(shards[index - 1])} files)")
        print(f"  wall ~{stats['wall_s']:.0f}s, imbalance x{stats['imbalance']:.2f}, billed ~{stats['billed_min']:.1f} min")
        best = summarize(shard_loads(balanced(timings, len(shards)), timings), args.overhead, args.workers)
        print(f"  balanced split of the same files: wall ~{best['wall_s']:.0f}s, imbalance x{best['imbalance']:.2f}")
        if missing:
            print(f"  note: {len(missing)} listed files have no timing (path mismatch?), e.g. {missing[0]}")
        return 0

    counts = [args.shards] if args.shards else range(1, args.max_shards + 1)
    print(f"{'shards':>6} {'balanced wall':>14} {'imbal':>6} {'naive wall':>11} {'imbal':>6} {'billed min':>11}")
    for count in counts:
        bal = summarize(shard_loads(balanced(timings, count), timings), args.overhead, args.workers)
        nai = summarize(shard_loads(naive(timings, count), timings), args.overhead, args.workers)
        print(f"{count:6d} {bal['wall_s']:13.0f}s x{bal['imbalance']:5.2f} {nai['wall_s']:10.0f}s "
              f"x{nai['imbalance']:5.2f} {bal['billed_min']:11.1f}")
    biggest_name, biggest = max(timings.items(), key=lambda item: item[1])
    print(f"\nFloor: no split beats the slowest single file, {biggest:.0f}s ({biggest_name}). "
          "Split or speed up that file if it sets the wall time.")
    if args.show and args.shards:
        for index, shard in enumerate(balanced(timings, args.shards), 1):
            print(f"\nshard {index} ({sum(timings[n] for n in shard):.0f}s):")
            for name in shard:
                print(f"  {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
