"""
Checks the estimator against the simulator's truth on many virtual orchards.

For each seed: simulate a session (generate_session.simulate), estimate it with the backend engine
(app.estimation.engine.build_report_content, no convergence curve), compare with the true crop.

Usage (from software/mock, with the backend's Python environment):
    python validate_estimator.py                       # 40 seeds, 15 rows (300 trees) and 10 rows (200 trees)
    python validate_estimator.py --seeds 20 --rows 15 --boot 1000

Prints, per orchard size: mean and standard deviation of the relative error, how many times the true crop
falls inside the 90 % range, the average half-width, stops and trees walked, and how often the reserves were
activated. Results are from the simulator only; the field trial must measure the real values.
"""
from __future__ import annotations

import argparse
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run(seeds, rows, boot, first_seed=1000):
    import generate_session as mock
    from app.estimation.engine import EstimationError, build_report_content

    errs, inside, hws, stops, walked, activated, failed = [], 0, [], [], [], 0, 0
    for s in range(first_seed, first_seed + seeds):
        _, bundle, truth, _ = mock.simulate(s, rows=rows)
        try:
            est = build_report_content(bundle, n_boot=boot, convergence=False, seed=s)
        except EstimationError:
            failed += 1
            continue
        e = est.body["estimate"]
        t = truth["true_kg"]
        errs.append((e["kg"] - t) / t)
        inside += e["kg_low"] <= t <= e["kg_high"]
        hws.append((e["kg_high"] - e["kg_low"]) / 2 / e["kg"])
        stops.append(len(est.body["stops"]))
        walked.append(sum(1 for m in bundle["messages"] if m["type"] == "tree_observed"))
        activated += any(m["type"] == "route_update" for m in bundle["messages"])
    n = len(errs)
    return {"rows": rows, "trees": rows * 20, "n": n, "failed": failed,
            "mean_err": statistics.mean(errs), "sd_err": statistics.stdev(errs) if n > 1 else 0.0,
            "mean_abs_err": statistics.mean(abs(x) for x in errs), "inside": inside,
            "half_width": statistics.mean(hws), "stops": statistics.mean(stops),
            "walked": statistics.mean(walked), "activated": activated}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=40)
    ap.add_argument("--rows", type=int, nargs="*", default=[15, 10])
    ap.add_argument("--boot", type=int, default=1000)
    ap.add_argument("--first-seed", type=int, default=1000)
    ap.add_argument("--backend", default=str(HERE.parent / "backend"), help="folder that holds the `app` package")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, str(HERE))
    sys.path.insert(0, args.backend)
    print("| Orchard | Error of the estimate | Mean abs. error | True crop inside the 90 % range | "
          "Average half-width | Stops | Trees walked | Reserves activated |")
    print("|---|---|---|---|---|---|---|---|")
    for rows in args.rows:
        t0 = time.time()
        r = run(args.seeds, rows, args.boot, args.first_seed)
        print(f"| {r['trees']} trees | {100 * r['mean_err']:+.1f} % ± {100 * r['sd_err']:.1f} % | "
              f"{100 * r['mean_abs_err']:.1f} % | {r['inside']} / {r['n']} ({100 * r['inside'] / r['n']:.0f} %) | "
              f"±{100 * r['half_width']:.1f} % | {r['stops']:.1f} | {r['walked']:.0f} | {r['activated']} / {r['n']} |"
              + (f" ({r['failed']} failed)" if r["failed"] else ""), flush=True)
        print(f"<!-- {rows} rows: {time.time() - t0:.0f} s -->", file=sys.stderr)


if __name__ == "__main__":
    main()
