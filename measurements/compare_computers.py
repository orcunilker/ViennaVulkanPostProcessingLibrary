# compares the second series on the development computer and on the second computer in GPU time (Table 5.7)
# usage, from this folder: python3 compare_computers.py 2026-11-08/standalone-gpu.csv 2026-11-28-windows/standalone-gpu.csv computers.tex
# the first file is the chain series on the Apple M4 Pro, the second its repetition with the same program and protocol
# on the NVIDIA GeForce MX150 of the second computer; analyze_chains.py gives the tests of the chains on each computer
import csv
import math
import statistics
import sys

EFFECTS = ["chromatic", "vignette", "tonemap", "colorgrade", "segmentation", "highlight", "greyscale", "invert",
           "solarize", "sabattier", "emboss", "sobel", "speedlines", "filmgrain", "dither"]
# these three shaders also read neighboring pixels, the other twelve only their own pixel
NEIGHBORHOOD = ["chromatic", "emboss", "sobel"]
POINTWISE = [e for e in EFFECTS if e not in NEIGHBORHOOD]
CHAINS = {"vsg3": ["chromatic", "vignette", "filmgrain"],
          "vve5": ["chromatic", "vignette", "tonemap", "greyscale", "filmgrain"],
          "full": EFFECTS, "invert3": ["invert"] * 3, "invert5": ["invert"] * 5, "invert15": ["invert"] * 15}
SIZES = [(1920, 1080), (3840, 2160)]
# read and write model of Section 5.3: an effect reads and writes the rgba16f image (8 + 8 bytes per pixel), the two
# blits of the empty chain copy rgba16f into rgba16f (8 + 8) and rgba16f into BGRA8 (8 + 4)
EFFECT_BYTES, EMPTY_BYTES = 16, 28
# specified memory bandwidth in GB/s: Apple M4 Pro, and GeForce MX150 with 64-bit GDDR5 at 5010 MT/s
COMPUTERS = [("Development computer", 273.0), ("Second computer", 40.08)]


# reads the GPU times into times[(width, height)][config][round] = mean of that run in ms
def load(path):
    times = {}
    with open(path) as file:
        for line in csv.DictReader(file):
            size = (int(line["width"]), int(line["height"]))
            runs = times.setdefault(size, {}).setdefault(line["config"], {})
            round_id = int(line["round"])
            value = float(line["gpu_ms"])
            if round_id in runs or not math.isfinite(value) or value <= 0:
                raise ValueError("Duplicate or invalid observation")
            runs[round_id] = value
    return times


# per computer and size: the empty chain, the cost of each effect above it, the pointwise effects in the model, and
# per chain its deviation from the sum of its effects in percent of this prediction, all as means over the rounds
results = {}
for (computer, bandwidth), path in zip(COMPUTERS, sys.argv[1:3]):
    times = load(path)
    for size in SIZES:
        data = times[size]
        rounds = sorted(data["empty"])
        if rounds != list(range(1, len(rounds) + 1)) or set(data) != {"empty"} | set(EFFECTS) | set(CHAINS) \
                or any(sorted(runs) != rounds for runs in data.values()):
            raise ValueError("Incomplete or mismatched configuration grid")
        empty = statistics.mean(data["empty"].values())
        cost = {e: statistics.mean(data[e][r] - data["empty"][r] for r in rounds) for e in EFFECTS}
        pointwise = statistics.mean(cost[e] for e in POINTWISE)
        gb_s = EFFECT_BYTES * size[0] * size[1] / pointwise / 1e6
        chains = {}
        for name, effects in CHAINS.items():
            gap, percent = [], []
            for r in rounds:
                predicted = data["empty"][r] + sum(data[e][r] - data["empty"][r] for e in effects)
                gap.append(data[name][r] - predicted)
                percent.append(100 * gap[-1] / predicted)
            chains[name] = dict(gap=statistics.mean(gap), percent=statistics.mean(percent),
                                cost=statistics.mean(data[name][r] - data["empty"][r] for r in rounds))
        results[computer, size] = dict(
            empty=empty, effect_mean=statistics.mean(cost.values()), pointwise=pointwise, gb_s=gb_s,
            share=gb_s / bandwidth, others={e: cost[e] / pointwise - 1 for e in NEIGHBORHOOD},
            empty_in_pointwise=empty / pointwise, chains=chains,
            full_share=chains["full"]["cost"] / sum(cost.values()))

for (computer, bandwidth) in COMPUTERS:
    for size in SIZES:
        r = results[computer, size]
        print(f"{computer}, {size[0]} x {size[1]}: empty chain {r['empty']:.3f} ms, mean of the 15 effects "
              f"{r['effect_mean']:.3f} ms, pointwise effects {r['pointwise']:.4f} ms or {r['gb_s']:.1f} GB/s "
              f"({100 * r['share']:.1f} % of {bandwidth} GB/s), empty chain {r['empty_in_pointwise']:.3f} pointwise "
              f"effects against {EMPTY_BYTES / EFFECT_BYTES:.2f} in the model")
        print("  above the pointwise mean: " + ", ".join(f"{e} {100 * v:+.1f} %" for e, v in r["others"].items()))
        for name, effects in CHAINS.items():
            c = r["chains"][name]
            print(f"  {name:9} deviation from the sum of its effects {c['gap']:+.4f} ms ({c['percent']:+.2f} %), per "
                  f"further pass {c['gap'] / (len(effects) - 1):+.4f} ms")
        print(f"  an effect of the full chain adds {100 * r['full_share']:.1f} % of its individual cost")
for size in SIZES:
    mac, win = results[COMPUTERS[0][0], size], results[COMPUTERS[1][0], size]
    print(f"{size[0]} x {size[1]}: second computer / development computer = {win['effect_mean'] / mac['effect_mean']:.2f} "
          f"for the mean of the 15 effects, {win['pointwise'] / mac['pointwise']:.2f} for the pointwise effects, "
          f"specified bandwidths {COMPUTERS[0][1] / COMPUTERS[1][1]:.2f}")


# the table in the grid format of the thesis, the GPU times of both computers side by side
def cells(computer, size):
    r = results[computer, size]
    second = computer == COMPUTERS[1][0]
    percents = [c["percent"] for c in r["chains"].values()]
    digits = 2 if second else 1
    others = list(r["others"].values())
    return [f"{r['empty']:.3f}", f"{r['pointwise']:.3f}", f"{r['gb_s']:.{1 if second else 0}f}", f"{100 * r['share']:.0f}",
            f"{100 * min(others):+.0f} to {100 * max(others):+.0f}", f"{r['empty_in_pointwise']:.2f}",
            f"{max(percents):.{digits}f} to {min(percents):.{digits}f}", f"{100 * r['full_share']:.1f}"]


labels = ["Empty chain $T(E)$ in ms", "Pointwise effect, mean in ms", "Image data of a pointwise effect in GB/s",
          "Share of the specified memory bandwidth in \\%", "Neighborhood effects above the pointwise mean in \\%",
          "Empty chain in pointwise effects", "Deviation of the six chains from H1 in \\%",
          "Effect in the full chain, share of its individual cost in \\%"]
columns = [cells(computer, size) for computer, _ in COMPUTERS for size in SIZES]
lines = ["\\begin{tabular}{|>{\\raggedright\\arraybackslash}p{4.2cm}|r|r|r|r|}", "\t\t\\hline",
         "\t\t & " + " & ".join(f"\\multicolumn{{2}}{{c|}}{{\\textbf{{{computer}}}}}" for computer, _ in COMPUTERS)
         + " \\\\", "\t\t\\cline{2-5}",
         "\t\t & " + " & ".join(f"$\\mathbf{{{w} \\times {h}}}$" for _ in COMPUTERS for w, h in SIZES) + " \\\\",
         "\t\t\\hline"]
for i, label in enumerate(labels):
    values = [column[i].replace("-", "$-$").replace("+", "$+$") for column in columns]
    lines.append(f"\t\t{label} & " + " & ".join(values) + " \\\\")
    lines.append("\t\t\\hline")
lines.append("\t\\end{tabular}")
with open(sys.argv[3], "w") as file:
    file.write("\n".join(lines) + "\n")
print(f"table written to {sys.argv[3]}")
