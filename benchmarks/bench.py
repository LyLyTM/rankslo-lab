"""8 benchmark tables for rankslo-lab.  Run: python3 -m benchmarks.bench"""
from fractions import Fraction

from rankslo.core import (
    batch_census, cap_census, cohort_bound, duplicate_table,
    margin_census, simulate, window_census,
)


def pct(x):
    return f"{100 * float(x):6.2f}%"


def main():
    print("== 1. Support cap: order / top-2 preservation census "
          "(n=4, scores 0..3) ==")
    for cap in range(4):
        r = cap_census(cap=cap)
        bind = pct(r["bind_order"]) if r["bind_order"] is not None else "  n/a "
        print(f"cap={cap}  order {pct(r['order'])}  top2 {pct(r['topk'])}"
              f"  order|cap binds {bind}")

    print("\n== 2. Margin condition exactness (holds <=> preserved) ==")
    for cap in range(3):
        r = margin_census(cap=cap)
        print(f"cap={cap}  holds {pct(r['holds'])}  preserved "
              f"{pct(r['preserved'])}  mismatches "
              f"{r['holds_not_preserved'] + r['preserved_not_holds']}")

    print("\n== 3. Duplicate transfers: reliability bought per extra copy "
          "(q=1/10 fail/copy) ==")
    for c, succ, gain, saved in duplicate_table():
        print(f"copies={c}  success {pct(succ)}  gain over 1 copy "
              f"{pct(gain)}  transfers saved by pruning {saved}")

    print("\n== 4. Sharp cohort bound implied by aggregate SLO ==")
    print("cohort f \\ aggregate s   95%     99%    99.9%")
    for f in (Fraction(1, 25), Fraction(1, 10), Fraction(1, 4),
              Fraction(1, 2)):
        row = "  ".join(pct(cohort_bound(f, s)) for s in
                        (Fraction(19, 20), Fraction(99, 100),
                         Fraction(999, 1000)))
        print(f"f={float(f):.2f}                  {row}")

    print("\n== 5. Batch census exact counts (400 instances, n=9, "
          "tight share 25%) ==")
    bc = batch_census()
    for prune in (False, True):
        print(f"-- {'pruned' if prune else 'with duplicates'}")
        for s, (agg, coh) in bc[prune].items():
            print(f"  {s:10s} aggregate {pct(agg)}  tight cohort {pct(coh)}")

    print("\n== 6. Slot simulation (tight cohort 4%, p=0.16) ==")
    for strat in ("fifo", "edf", "gate", "controller"):
        for prune in (False, True):
            agg, coh = simulate(strat, prune=prune)
            print(f"  {strat:10s} {'prune' if prune else 'raw  '} "
                  f"aggregate {pct(agg)}  tight cohort {pct(coh)}")
    for label, kw in (("edf+adaptive", dict(adaptive=True)),
                      ("edf+adaptive+prune", dict(adaptive=True, prune=True))):
        agg, coh = simulate("edf", **kw)
        print(f"  {label:22s} aggregate {pct(agg)}  tight cohort {pct(coh)}")

    print("\n== 7. Controller forecast error (work estimate scale) ==")
    for fc in (0.5, 0.75, 1.0, 1.5, 2.0):
        agg, coh = simulate("controller", forecast=fc)
        print(f"  forecast x{fc:<5} aggregate {pct(agg)}  "
              f"tight cohort {pct(coh)}")

    print("\n== 8. Load sweep + monitoring windows ==")
    for p in (0.10, 0.13, 0.16, 0.19, 0.22):
        fa, fc_ = simulate("fifo", p=p)
        ga, gc = simulate("gate", p=p)
        ca, cc = simulate("controller", p=p)
        print(f"  p={p:.2f}  fifo {pct(fa)}/{pct(fc_)}  "
              f"gate {pct(ga)}/{pct(gc)}  controller {pct(ca)}/{pct(cc)}"
              "   (aggregate/cohort)")
    for n, w, thr in ((20, 5, Fraction(1, 5)), (24, 6, Fraction(1, 6))):
        r = window_census(n=n, w=w, threshold=thr)
        print(f"  windows n={n} w={w} thr={float(thr):.3f}: aligned-pass "
              f"yet sliding-fail = {pct(r['conceal_given_pass'])} of "
              f"aligned-pass sequences; worst sliding/aligned ratio "
              f"{r['worst_ratio']}")


if __name__ == "__main__":
    main()
