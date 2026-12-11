# evaluates the third series (measurements/2026-12-11): three pointwise effects in three passes against one merged
# pass (Table 5.8)
# usage, from this folder: python3 analyze_merged.py 2026-12-11/standalone.csv 2026-12-11/standalone-gpu.csv merged_cost.tex
# the first series gives the call times (column mean_ms), the second one the GPU times (column gpu_ms)
import csv
import math
import statistics
import sys

from scipy import stats

# tcg3 runs tonemapping, color grading and grayscale in three passes, merged computes the three in one pass
CONFIGS = ["empty", "tonemap", "colorgrade", "greyscale", "tcg3", "merged"]
POINTWISE = ["tonemap", "colorgrade", "greyscale"]
LABELS = [("tonemap", "Tonemapping alone"), ("colorgrade", "Color grading alone"), ("greyscale", "Grayscale alone"),
          ("tcg3", "The three in three passes"), ("merged", "The three in one pass")]


# reads one column of the CSV into times[(width, height)][config][round] = mean of that run in ms
def load(path, field):
    times = {}
    with open(path) as file:
        for line in csv.DictReader(file):
            size = (int(line["width"]), int(line["height"]))
            runs = times.setdefault(size, {}).setdefault(line["config"], {})
            round_id = int(line["round"])
            value = float(line[field])
            if round_id in runs or not math.isfinite(value) or value <= 0:
                raise ValueError("Duplicate or invalid observation")
            runs[round_id] = value
    return times


# mean over the rounds and half-width of its 95 % confidence interval
def mean_ci(values):
    n = len(values)
    half = stats.t.ppf(0.975, n - 1) * statistics.stdev(values) / n ** 0.5
    return statistics.mean(values), half


# Holm correction of a list of p-values, in the same order
def holm(pvalues):
    adjusted = [0.0] * len(pvalues)
    previous = 0.0
    for rank, index in enumerate(sorted(range(len(pvalues)), key=pvalues.__getitem__)):
        previous = max(previous, min(1.0, (len(pvalues) - rank) * pvalues[index]))
        adjusted[index] = previous
    return adjusted


series = [("Call time", load(sys.argv[1], "mean_ms")), ("GPU time", load(sys.argv[2], "gpu_ms"))]
sizes = sorted(series[0][1])
rounds = sorted(series[0][1][sizes[0]]["empty"])
if len(rounds) < 2 or rounds != list(range(1, len(rounds) + 1)):
    raise ValueError("Expected at least two complete consecutive rounds")
for _, data in series:
    if sorted(data) != sizes:
        raise ValueError("Both series need the same image sizes")
    for configs in data.values():
        if set(configs) != set(CONFIGS) or any(sorted(runs) != rounds for runs in configs.values()):
            raise ValueError("Incomplete or mismatched configuration grid")
print(f"{len(rounds)} rounds, {len(sizes)} image sizes")

# per round: the cost of each configuration above the empty chain and the saving of the merged pass against the three
# passes; the p-values of the saving are corrected per kind of time over the two sizes
results = {}
for kind, data in series:
    for size in sizes:
        d = data[size]
        cost = {c: [d[c][r] - d["empty"][r] for r in rounds] for c in CONFIGS if c != "empty"}
        pointwise = [statistics.mean(cost[c][i] for c in POINTWISE) for i in range(len(rounds))]
        saving = [d["tcg3"][r] - d["merged"][r] for r in rounds]
        results[kind, size] = dict(
            empty=[d["empty"][r] for r in rounds], cost=cost, pointwise=pointwise, saving=saving,
            saving_percent=[100 * s / c for s, c in zip(saving, cost["tcg3"])],
            p_saving=float(stats.ttest_1samp(saving, 0.0).pvalue), p_saving_w=float(stats.wilcoxon(saving).pvalue))
    for test in ["p_saving", "p_saving_w"]:
        for size, corrected in zip(sizes, holm([results[kind, s][test] for s in sizes])):
            results[kind, size][test + "_holm"] = corrected

    print(f"\n{kind}")
    for size in sizes:
        r = results[kind, size]
        empty, empty_half = mean_ci(r["empty"])
        print(f"  {size[0]} x {size[1]}, empty chain {empty:.3f} +- {empty_half:.3f} ms")
        for c in CONFIGS[1:]:
            mean, half = mean_ci(r["cost"][c])
            print(f"    {c:10} {mean:.3f} +- {half:.3f} ms above the empty chain")
        mean, half = mean_ci(r["saving"])
        pct, pct_half = mean_ci(r["saving_percent"])
        print(f"    saving of the merged pass {mean:.4f} +- {half:.4f} ms ({pct:.1f} +- {pct_half:.1f} % of the three "
              f"passes), negative in {sum(s < 0 for s in r['saving'])} of {len(rounds)}, Holm p={r['p_saving_holm']:.3g}, "
              f"Wilcoxon Holm p={r['p_saving_w_holm']:.3g}")
        mean, half = mean_ci([m - p for m, p in zip(r["cost"]["merged"], r["pointwise"])])
        print(f"    merged pass minus the mean of the three effects alone {mean:+.4f} +- {half:.4f} ms, merged pass "
              f"{100 * statistics.mean(r['cost']['merged']) / statistics.mean(r['cost']['tcg3']):.1f} % of the three passes")


# the table for chapter 5 in the grid format of the thesis: the empty chain, the costs above it and the saving
def cell(values):
    mean, half = mean_ci(values)
    return f"${mean:.3f} \\pm {max(half, 0.0005):.3f}$"


rows = [("Empty chain $T(E)$", lambda r: r["empty"])]
rows += [(label, lambda r, c=c: r["cost"][c]) for c, label in LABELS]
rows += [("Saving of the one pass", lambda r: r["saving"])]
size_labels = [f"$\\mathbf{{{w} \\times {h}}}$" for w, h in sizes]
lines = ["\\begin{tabular}{|l|" + "r|" * (2 * len(sizes)) + "}", "\t\t\\hline",
         "\t\t & " + " & ".join(f"\\multicolumn{{{len(sizes)}}}{{c|}}{{\\textbf{{{kind}}}}}" for kind, _ in series)
         + " \\\\", f"\t\t\\cline{{2-{2 * len(sizes) + 1}}}",
         "\t\t\\textbf{Configuration} & " + " & ".join(size_labels * len(series)) + " \\\\", "\t\t\\hline"]
for label, values in rows:
    lines.append(f"\t\t{label} & " + " & ".join(cell(values(results[kind, size])) for kind, _ in series for size in sizes)
                 + " \\\\")
    lines.append("\t\t\\hline")
lines.append("\t\\end{tabular}")
with open(sys.argv[3], "w") as file:
    file.write("\n".join(lines) + "\n")
print(f"\ntable written to {sys.argv[3]}")
