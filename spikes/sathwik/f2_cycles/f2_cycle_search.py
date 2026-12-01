"""Spike F2: bounded cycle search. networkx simple_cycles(length_bound) vs an own budgeted DFS.

Throwaway experiment (never imported by src). Uses `random` with fixed seeds and wall-clock timing
ON PURPOSE; the kernel version will use neither.

Run from the repo root:
    docker compose -f docker/docker-compose.yml run --rm dev python spikes/sathwik/f2_cycles/f2_cycle_search.py

Questions
  Q1 correctness: do both find exactly the cycles a brute-force oracle finds (small graphs)?
  Q2 speed / memory / cycle counts on sparse, moderate, adversarial (complete) and planted graphs
  Q3 order stability: same graph, two runs, and different edge insertion orders -> same list?
  Q4 budgeting: can the search be stopped by a deterministic operation budget? How long can
     networkx run between two yielded cycles (a sync agent cannot interrupt it)?
"""

from __future__ import annotations

import itertools
import random
import time
import tracemalloc
from collections.abc import Callable, Iterable

import networkx as nx

Edge = tuple[str, str]
Cycle = tuple[str, ...]


# ------------------------------------------------------------------------------ own bounded DFS


def bounded_dfs(
    edges: Iterable[Edge], max_len: int, max_ops: int, max_cycles: int
) -> tuple[list[Cycle], int, bool]:
    """Every simple cycle of length 2..max_len, each reported once, rooted at its smallest node.

    Deterministic: nodes and neighbours are sorted, so the edge insertion order is irrelevant.
    Budget: one operation = one edge examined. Stops with truncated=True at max_ops or max_cycles.
    """
    adj: dict[str, list[str]] = {}
    for u, v in edges:
        if u != v:
            adj.setdefault(u, []).append(v)
            adj.setdefault(v, [])
    for u in adj:
        adj[u] = sorted(set(adj[u]))
    cycles: list[Cycle] = []
    ops = 0
    for start in sorted(adj):
        # stack of (node, path, index of next neighbour to examine)
        stack: list[tuple[str, list[str], int]] = [(start, [start], 0)]
        while stack:
            node, path, i = stack.pop()
            neighbours = adj[node]
            if i >= len(neighbours):
                continue
            stack.append((node, path, i + 1))
            ops += 1
            if ops > max_ops:
                return cycles, ops - 1, True
            nxt = neighbours[i]
            if nxt == start and len(path) >= 2:
                cycles.append(tuple(path))
                if len(cycles) >= max_cycles:
                    return cycles, ops, True
            elif nxt > start and nxt not in path and len(path) < max_len:
                stack.append((nxt, [*path, nxt], 0))
    return cycles, ops, False


def canonical(cycle: Iterable[str]) -> Cycle:
    items = list(cycle)
    k = items.index(min(items))
    return tuple(items[k:] + items[:k])


def nx_cycles(edges: list[Edge], max_len: int) -> list[Cycle]:
    g = nx.DiGraph()
    g.add_edges_from((u, v) for u, v in edges if u != v)
    return [tuple(c) for c in nx.simple_cycles(g, length_bound=max_len)]


def brute_force(edges: list[Edge], max_len: int) -> set[Cycle]:
    es = {(u, v) for u, v in edges if u != v}
    nodes = sorted({x for e in es for x in e})
    found: set[Cycle] = set()
    for k in range(2, max_len + 1):
        for combo in itertools.permutations(nodes, k):
            if combo[0] == min(combo) and all(
                (combo[i], combo[(i + 1) % k]) in es for i in range(k)
            ):
                found.add(combo)
    return found


# ------------------------------------------------------------------------------ graphs


def name(i: int) -> str:
    return f"N{i:04d}"


def random_graph(n: int, m: int, seed: int) -> list[Edge]:
    rng = random.Random(seed)
    edges: set[Edge] = set()
    while len(edges) < m:
        u, v = rng.randrange(n), rng.randrange(n)
        if u != v:
            edges.add((name(u), name(v)))
    out = sorted(edges)
    rng.shuffle(out)
    return out


def complete_graph(n: int) -> list[Edge]:
    return [(name(u), name(v)) for u in range(n) for v in range(n) if u != v]


def planted(seed: int) -> tuple[list[Edge], Cycle]:
    """200-node, 600-edge random noise graph plus a planted 4-cycle on fresh nodes P0..P3 that
    also has two noise edges into it (so it is reachable, but the only cycle through P nodes)."""
    edges = random_graph(200, 600, seed)
    cyc = ("P0", "P1", "P2", "P3")
    edges += [(cyc[i], cyc[(i + 1) % 4]) for i in range(4)] + [(name(1), "P0"), ("P2", name(7))]
    return edges, cyc


# ------------------------------------------------------------------------------ measurement


def measure(fn: Callable[[], object]) -> tuple[object, float, int]:
    tracemalloc.start()
    t0 = time.perf_counter()
    result = fn()
    elapsed = time.perf_counter() - t0
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return result, elapsed, peak


def q1_correctness() -> None:
    print(
        "== Q1 correctness vs brute force (200 random graphs, 7 nodes, 4..20 edges, length <= 5) =="
    )
    mismatches_dfs = mismatches_nx = 0
    total = 0
    for seed in range(200):
        rng = random.Random(seed)
        edges = random_graph(7, rng.randint(4, 20), seed)
        oracle = brute_force(edges, 5)
        dfs, _, truncated = bounded_dfs(edges, 5, 10**9, 10**9)
        assert not truncated
        nxs = {canonical(c) for c in nx_cycles(edges, 5)}
        total += len(oracle)
        mismatches_dfs += set(dfs) != oracle or len(dfs) != len(set(dfs))
        mismatches_nx += nxs != oracle
    print(
        f"  oracle cycles total: {total}; graphs where DFS differs: {mismatches_dfs}; "
        f"where networkx differs: {mismatches_nx}"
    )


def q2_q3_suite() -> None:
    print("== Q2/Q3 speed, memory, counts, order stability ==")
    print(
        f"  {'graph':34s} {'k':>2s} {'cycles':>9s} {'nx s':>7s} {'nx MB':>6s} {'dfs s':>7s} "
        f"{'dfs MB':>6s} {'dfs ops':>11s} same-set nx-stable nx-insertion-stable dfs-insertion-stable"
    )
    cases: list[tuple[str, list[Edge], int]] = [
        ("sparse 500 nodes / 3000 edges", random_graph(500, 3000, 1), 5),
        ("moderate 100 nodes / 2000 edges", random_graph(100, 2000, 2), 4),
        ("complete 12", complete_graph(12), 5),
        ("complete 16", complete_graph(16), 5),
        ("complete 20", complete_graph(20), 5),
        ("complete 12 deep", complete_graph(12), 6),
    ]
    edges_p, cyc = planted(3)
    cases.append(("planted 4-cycle in 200/600 noise", edges_p, 5))
    for label, edges, k in cases:
        nx_list, t_nx, m_nx = measure(lambda e=edges, k=k: nx_cycles(e, k))
        dfs_res, t_dfs, m_dfs = measure(lambda e=edges, k=k: bounded_dfs(e, k, 10**10, 10**9))
        dfs_list, ops, _ = dfs_res  # type: ignore[misc]
        same = {canonical(c) for c in nx_list} == set(dfs_list) and len(nx_list) == len(dfs_list)
        nx_stable = nx_list == nx_cycles(edges, k)
        shuffled = list(edges)
        random.Random(99).shuffle(shuffled)
        nx_ins = nx_list == nx_cycles(shuffled, k)
        dfs_ins = dfs_list == bounded_dfs(shuffled, k, 10**10, 10**9)[0]
        print(
            f"  {label:34s} {k:2d} {len(dfs_list):9,d} {t_nx:7.3f} {m_nx / 1e6:6.1f} {t_dfs:7.3f} "
            f"{m_dfs / 1e6:6.1f} {ops:11,d} {same!s:8s} {nx_stable!s:9s} {nx_ins!s:19s} {dfs_ins}"
        )
        if label.startswith("planted"):
            planted_found = [c for c in dfs_list if "P0" in c]
            print(f"    planted cycle found by DFS: {planted_found}; expected {[canonical(cyc)]}")


def q4_budget() -> None:
    print("== Q4 budgeting ==")
    edges = complete_graph(20)
    a = bounded_dfs(edges, 5, 100_000, 10**9)
    b = bounded_dfs(list(reversed(edges)), 5, 100_000, 10**9)
    print(
        f"  DFS on complete-20 with max_ops=100,000: cycles={len(a[0]):,}, ops={a[1]:,}, "
        f"truncated={a[2]}; identical on reversed insertion: {a == b}"
    )
    c = bounded_dfs(edges, 5, 10**10, 5_000)
    print(f"  DFS with max_cycles=5,000: cycles={len(c[0]):,}, ops={c[1]:,}, truncated={c[2]}")
    # A graph with very many paths of length <= 5 but NO cycle within the bound: 5 layers of 40
    # nodes, every node linked to every node of the next layer, last layer back to the first.
    # Every cycle has length exactly 5, so with length_bound=4 there is nothing to yield.
    layers = [[f"L{i}_{j:02d}" for j in range(40)] for i in range(5)]
    layered = [(u, v) for i in range(5) for u in layers[i] for v in layers[(i + 1) % 5]]
    gen = nx.simple_cycles(nx.DiGraph(layered), length_bound=4)
    t0 = time.perf_counter()
    first = next(gen, None)
    gap = time.perf_counter() - t0
    print(
        f"  networkx on 5x40 layered graph (64,000 paths per start, no cycle <= 4): first next() "
        f"returned {first} after {gap:.2f} s with no chance to stop it in between"
    )
    d = bounded_dfs(layered, 4, 200_000, 10**9)
    print(
        f"  DFS on the same graph with max_ops=200,000: cycles={len(d[0])}, ops={d[1]:,}, "
        f"truncated={d[2]} (stops deterministically)"
    )


def main() -> None:
    print(f"networkx {nx.__version__}")
    q1_correctness()
    q2_q3_suite()
    q4_budget()


if __name__ == "__main__":
    main()
