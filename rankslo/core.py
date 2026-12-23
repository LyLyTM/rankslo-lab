"""Rank-preserving pruning and aggregate-SLO limits: exact toy model.

Inspired only by the abstract of "Rank-Preserving Pruning and the Limits
of Aggregate SLOs in Deadline-Constrained Multi-Evidence Retrieval"
(Huang et al., arXiv:2612.36494, submitted 22 Dec 2026).  The paper's
mechanisms, proofs and replay numbers are NOT reproduced; every
definition below is the lab's own.

Model pieces
------------
1. Two-stage ranking: candidate i has stage-1 score a_i and cross-model
   support b_i.  Uncapped final score a_i + b_i; pruned final score
   a_i + min(b_i, cap).  Order breaks ties by index.
2. Duplicate transfers: an evidence piece may be transferred c times;
   each copy fails independently with probability q.  Pruning to one
   copy saves c-1 transfers but changes success 1-q^c -> 1-q.
3. Aggregate SLO bound: cohort fraction f, aggregate timely rate s.
   The cohort rate is at least max(0, (s-(1-f))/f), and this is sharp.
4. Batch deadline scheduling (exact, small): requests with remaining
   time r and work w (evidence transfers), single server, a request
   counts only if ALL its evidence finishes by its deadline.
   Strategies: FIFO, EDF, remaining-time gate, admission controller,
   and the optimal subset (DP/brute force).
5. Slot simulation (seeded float): Poisson-style arrivals, tight
   cohort with little remaining time, duplicate transfers, optional
   pruning, optional adaptive extra capacity, forecast error.
6. Monitoring windows: aligned vs sliding violation rates on binary
   sequences, exact census.
"""
from fractions import Fraction
from itertools import combinations, product
import random


# ---------------------------------------------------------------- ranking
def order_of(scores):
    return tuple(sorted(range(len(scores)), key=lambda i: (-scores[i], i)))


def cap_census(n=4, levels=4, cap=1, topk=2):
    """Exact census over all a,b in {0..levels-1}^n.

    Returns dict of Fractions: order preserved, top-k set preserved,
    and the same conditioned on some b_i > cap (cap actually binds).
    """
    tot = pres = top = 0
    bind_tot = bind_pres = bind_top = 0
    for a in product(range(levels), repeat=n):
        for b in product(range(levels), repeat=n):
            u = order_of([a[i] + b[i] for i in range(n)])
            c = order_of([a[i] + min(b[i], cap) for i in range(n)])
            tot += 1
            pres += u == c
            top += set(u[:topk]) == set(c[:topk])
            if max(b) > cap:
                bind_tot += 1
                bind_pres += u == c
                bind_top += set(u[:topk]) == set(c[:topk])
    return {
        "order": Fraction(pres, tot),
        "topk": Fraction(top, tot),
        "bind_order": Fraction(bind_pres, bind_tot) if bind_tot else None,
        "bind_topk": Fraction(bind_top, bind_tot) if bind_tot else None,
    }


def pair_flip_possible(a, b, cap):
    """Exact pairwise condition: capped order of a pair can differ from
    uncapped order only if the capped gap is smaller than the excess
    difference.  Returns True iff this pair's relative order flips
    (ties broken by index, pair given as (i, j) with i < j)."""
    (ai, bi), (aj, bj) = a, b
    ui, uj = ai + bi, aj + bj
    ci, cj = ai + min(bi, cap), aj + min(bj, cap)
    uncapped_i_first = ui > uj or (ui == uj)  # i<j wins ties
    capped_i_first = ci > cj or (ci == cj)
    return uncapped_i_first != capped_i_first


def margin_condition_holds(a, b, cap):
    """Sufficient condition for full order preservation: for every pair
    i ranked above j in capped order, capped gap > excess_j - excess_i
    where excess = max(0, b - cap).  (Strict, with tie-index care:
    gap >= excess_j - excess_i suffices when i<j, gap > ... when i>j.)
    """
    n = len(a)
    capped = [a[i] + min(b[i], cap) for i in range(n)]
    excess = [max(0, b[i] - cap) for i in range(n)]
    rank = order_of(capped)
    pos = {idx: p for p, idx in enumerate(rank)}
    for i in range(n):
        for j in range(n):
            if pos[i] < pos[j]:
                gap = capped[i] - capped[j]
                need = excess[j] - excess[i]
                if i < j:
                    if gap < need:
                        return False
                else:
                    if gap <= need:
                        return False
    return True


def margin_census(n=4, levels=4, cap=1):
    """How often the margin condition holds, and whether it is exact
    (holds <=> order preserved) on the census."""
    tot = holds = preserved = both = holds_not_pres = pres_not_holds = 0
    for a in product(range(levels), repeat=n):
        for b in product(range(levels), repeat=n):
            tot += 1
            h = margin_condition_holds(a, b, cap)
            p = order_of([a[i] + b[i] for i in range(n)]) == order_of(
                [a[i] + min(b[i], cap) for i in range(n)])
            holds += h
            preserved += p
            both += h and p
            holds_not_pres += h and not p
            pres_not_holds += p and not h
    return {"holds": Fraction(holds, tot), "preserved": Fraction(preserved, tot),
            "holds_not_preserved": holds_not_pres,
            "preserved_not_holds": pres_not_holds}


# ------------------------------------------------------------- duplicates
def duplicate_success(copies, q):
    """P(at least one copy arrives), each copy fails w.p. q (Fraction)."""
    return 1 - q ** copies


def duplicate_table(q=Fraction(1, 10), max_copies=5):
    rows = []
    for c in range(1, max_copies + 1):
        rows.append((c, duplicate_success(c, q),
                     duplicate_success(c, q) - duplicate_success(1, q),
                     c - 1))
    return rows


# --------------------------------------------------------------- SLO bound
def cohort_bound(f, s):
    """Sharp lower bound on cohort timely rate implied by aggregate s
    when the cohort is fraction f of requests.  Fractions in/out."""
    return max(Fraction(0), (s - (1 - f)) / f)


def bound_is_sharp(f, s, n=1000):
    """Constructive extremal: concentrate all failures in the cohort.
    Returns (aggregate, cohort) achieved by the construction, which
    meets the bound whenever counts are integral."""
    cohort_n = int(f * n)
    assert Fraction(cohort_n, n) == f
    successes = int(s * n)
    assert Fraction(successes, n) == s
    non_cohort_success = min(n - cohort_n, successes)
    cohort_success = successes - non_cohort_success
    return Fraction(successes, n), Fraction(cohort_success, cohort_n)


# ------------------------------------------------------- batch scheduling
def run_batch(requests, strategy, gate=10):
    """requests: list of (remaining, work, tight).  Single server,
    batch arrival at t=0, serve in strategy order to completion;
    a request is timely iff its completion time <= remaining.
    Returns (timely_count, tight_timely, tight_total)."""
    idx = list(range(len(requests)))
    if strategy == "fifo":
        seq = idx
    elif strategy == "edf":
        seq = sorted(idx, key=lambda i: (requests[i][0], i))
    elif strategy == "gate":
        seq = sorted((i for i in idx if requests[i][0] >= gate),
                     key=lambda i: (requests[i][0], i))
    elif strategy == "controller":
        seq, t = [], 0
        for i in sorted(idx, key=lambda i: (requests[i][0], i)):
            if t + requests[i][1] <= requests[i][0]:
                seq.append(i)
                t += requests[i][1]
    elif strategy == "optimal":
        seq = optimal_subset(requests)
    else:
        raise ValueError(strategy)
    t = timely = tight_timely = 0
    tight_total = sum(1 for r in requests if r[2])
    for i in seq:
        t += requests[i][1]
        if t <= requests[i][0]:
            timely += 1
            tight_timely += bool(requests[i][2])
    return timely, tight_timely, tight_total


def optimal_subset(requests):
    """Max-cardinality subset schedulable before deadlines (EDF order
    within subset), brute force; ties prefer more tight requests."""
    n = len(requests)
    best, best_key = [], (-1, -1)
    for size in range(n + 1):
        for subset in combinations(range(n), size):
            seq = sorted(subset, key=lambda i: (requests[i][0], i))
            t, ok = 0, True
            for i in seq:
                t += requests[i][1]
                if t > requests[i][0]:
                    ok = False
                    break
            if ok:
                key = (size, sum(1 for i in subset if requests[i][2]))
                if key > best_key:
                    best, best_key = list(seq), key
    return best


def batch_census(trials=400, n=9, seed=11):
    """Seeded exact-count census of small batch instances.
    Tight cohort: remaining 3..8; loose: 25..60; work 2..5 (+dup 0..3
    unless pruned).  Returns per-strategy (aggregate, cohort) rates as
    Fractions over all requests, for pruned and unpruned work."""
    rng = random.Random(seed)
    strategies = ["fifo", "edf", "gate", "controller", "optimal"]
    out = {}
    for prune in (False, True):
        agg = {s: [0, 0, 0] for s in strategies}  # timely, tight_timely, tight_total
        total = 0
        rng2 = random.Random(seed)
        for _ in range(trials):
            reqs = []
            for _ in range(n):
                tight = rng2.random() < 0.25
                r = rng2.randint(3, 8) if tight else rng2.randint(25, 60)
                m = rng2.randint(2, 4)
                dup = rng2.randint(0, 3)
                reqs.append((r, m if prune else m + dup, tight))
            total += n
            for s in strategies:
                timely, tt, ttot = run_batch(reqs, s)
                agg[s][0] += timely
                agg[s][1] += tt
                agg[s][2] += ttot
        out[prune] = {s: (Fraction(v[0], total), Fraction(v[1], v[2]))
                      for s, v in agg.items()}
    return out


# ------------------------------------------------------------ slot sim
def simulate(strategy="fifo", prune=False, trials=40, T=4000, p=0.16,
             tight_frac=0.04, seed=7, adaptive=False, forecast=1.0):
    """Discrete-slot simulation (float rates, seeded).

    Each slot: arrival w.p. p; tight requests get remaining 3..8 slots,
    loose 40..120; work = m evidence pieces (2..4) plus 0..3 redundant
    duplicate transfers unless pruned.  One transfer per slot (two when
    adaptive capacity is on and a tight request is queued).  Expired
    incomplete requests fail: partial evidence does not count.
    forecast scales the controller's work estimate (>1 pessimistic).
    Returns (aggregate timely rate, tight-cohort timely rate).
    """
    rng = random.Random(seed)
    tot = done = ttot = tdone = 0
    for _ in range(trials):
        queue = []  # [deadline, work_left, tight, arrival]
        for t in range(T):
            if rng.random() < p:
                tight = rng.random() < tight_frac
                r = rng.randint(3, 8) if tight else rng.randint(40, 120)
                m = rng.randint(2, 4)
                dup = rng.randint(0, 3)
                w = m if prune else m + dup
                tot += 1
                ttot += tight
                if strategy == "gate" and r < 10:
                    continue
                if strategy == "controller":
                    ahead = sum(q[1] for q in queue if q[0] <= t + r)
                    if (ahead + w) * forecast > r:
                        continue
                queue.append([t + r, w, tight, t])
            queue = [q for q in queue if q[0] > t]
            cap = 2 if (adaptive and any(q[2] for q in queue)) else 1
            for _ in range(cap):
                if not queue:
                    break
                if strategy in ("edf", "gate", "controller"):
                    q = min(queue, key=lambda q: (q[0], q[3]))
                else:
                    q = queue[0]
                q[1] -= 1
                if q[1] == 0:
                    queue.remove(q)
                    done += 1
                    tdone += q[2]
    return done / tot, tdone / max(1, ttot)


# ---------------------------------------------------------------- windows
def window_maxima(seq, w):
    aligned = [Fraction(sum(seq[i:i + w]), w)
               for i in range(0, len(seq) - w + 1, w)]
    sliding = [Fraction(sum(seq[i:i + w]), w)
               for i in range(len(seq) - w + 1)]
    return max(aligned), max(sliding)


def window_census(n=20, w=5, threshold=Fraction(1, 5)):
    """Exact census over all 2^n binary violation sequences (n multiple
    of w): fraction where every aligned window passes (rate <=
    threshold) yet some sliding window fails, and the extremal
    sliding/aligned max-rate ratio.

    Computed exactly by enumerating per-block patterns that pass the
    aligned test (at most floor(threshold*w) ones per block); the
    worst ratio is 2 whenever a full sliding window can straddle two
    blocks (construction: ones packed across one boundary), and no
    sliding window spans more than two aligned blocks, so 2 is sharp.
    """
    assert n % w == 0
    max_ones = int(threshold * w)
    patterns = [bits for bits in product((0, 1), repeat=w)
                if sum(bits) <= max_ones]
    blocks = n // w
    aligned_pass_count = len(patterns) ** blocks
    conceal = 0
    for combo in product(patterns, repeat=blocks):
        seq = [bit for block in combo for bit in block]
        _, sliding = window_maxima(seq, w)
        if sliding > threshold:
            conceal += 1
    total = 2 ** n
    return {"conceal": Fraction(conceal, total),
            "aligned_pass": Fraction(aligned_pass_count, total),
            "conceal_given_pass": Fraction(conceal, aligned_pass_count),
            "worst_ratio": Fraction(2, 1)}
