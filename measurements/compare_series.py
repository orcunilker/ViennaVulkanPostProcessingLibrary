# compares series of the standalone benchmark on the configurations they share: the empty chain and the mean cost of
# the 15 single effects above it, the call time from the runs without timestamps and the GPU time from those with them
# usage, from this folder: python3 compare_series.py 2026-10-25 2026-11-06 2026-11-08
import csv
import statistics
import sys

from scipy import stats

EFFECTS = ["chromatic", "vignette", "tonemap", "colorgrade", "segmentation", "highlight", "greyscale", "invert",
           "solarize", "sabattier", "emboss", "sobel", "speedlines", "filmgrain", "dither"]
SIZES = [(1920, 1080), (3840, 2160)]


# per round the empty chain and the mean cost of the 15 effects above it, from one column of one CSV
def per_round(path, field):
    times = {}
    with open(path) as file:
        for line in csv.DictReader(file):
            size = (int(line["width"]), int(line["height"]))
            times.setdefault(size, {}).setdefault(line["config"], {})[int(line["round"])] = float(line[field])
    result = {}
    for size, configs in times.items():
        rounds = sorted(configs["empty"])
        result[size] = {"empty chain": [configs["empty"][r] for r in rounds],
                        "mean cost of an effect": [statistics.mean(configs[e][r] - configs["empty"][r] for e in EFFECTS)
                                                   for r in rounds]}
    return result


series = sys.argv[1:]
for kind, name, field in [("Call time", "standalone.csv", "mean_ms"), ("GPU time", "standalone-gpu.csv", "gpu_ms")]:
    data = {s: per_round(f"{s}/{name}", field) for s in series}
    for size in SIZES:
        print(f"{kind}, {size[0]} x {size[1]}")
        for s in series:
            values = data[s][size]
            print(f"  {s}: " + ", ".join(f"{key} {statistics.mean(v):.3f} ms" for key, v in values.items()))
        # difference of each later series from each earlier one in percent, with the p-value of Welch's t-test
        for i, first in enumerate(series):
            for second in series[i + 1:]:
                for key in data[first][size]:
                    x, y = data[first][size][key], data[second][size][key]
                    percent = 100 * (statistics.mean(y) - statistics.mean(x)) / statistics.mean(x)
                    p = stats.ttest_ind(y, x, equal_var=False).pvalue
                    print(f"  {second} against {first}, {key}: {percent:+.1f} %, Welch p = {p:.2g}")
