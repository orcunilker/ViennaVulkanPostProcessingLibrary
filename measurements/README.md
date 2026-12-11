# Measurements of the thesis

Timing data and analysis scripts behind chapter 5 of the master's thesis *Post-processing library for
Vulkan game engines* (University of Vienna, 2026). Except for the series of 2026-11-28, all runs took
place on a MacBook Pro with an Apple M4 Pro under macOS 15.7.9 with MoltenVK of the Vulkan SDK
1.4.357.1, in release builds without the validation layer. Every configuration had run once before in
a debug build with the validation layer, which reported no error in the library's commands. The
display of the computer was on during the series of 2026-10-25, the chain series of 2026-11-08 and the
recording and the third series of 2026-12-11, and asleep during the earlier run of the chain series on
2026-11-06. The series of 2026-11-28 repeated the chain series on a second computer, a
notebook with Windows 11 and an NVIDIA GeForce MX150 (driver 581.29).

## Programs

- Standalone benchmark: `tests/bench.cpp` with `tests/bench.sh` on the branch `benchmark` of this
  repository. One run of the program measures one configuration: 500 calls of `apply()` without
  timing, then 500 timed calls, each with reset, recording, submission and waiting. `bench.sh`
  runs the rounds, with both image sizes as blocks in random order and the configurations in random
  order inside each block.
  - Series of 2026-10-25 without GPU timestamps: commit
    [`2a3b81f`](https://github.com/orcunilker/ViennaVulkanPostProcessingLibrary/tree/2a3b81fcb140e5ee6660bbc49f0b072711d8ef23)
  - Series of 2026-10-25 with GPU timestamps: commit
    [`63631c5`](https://github.com/orcunilker/ViennaVulkanPostProcessingLibrary/tree/63631c5d41a26e38ea06e8bd48bb9cb59534615a)
  - Chain series, both variants from one program (timestamps with `VVPP_GPU_TIMESTAMPS=1`): tag
    `measurements-2026-11-06`, the commit that added this folder. The run of 2026-11-08 used the same
    program, built anew from this tag. The function `setInvertPasses()` exists only on this branch and
    fills the chain with the invert shader for `invert3`, `invert5` and `invert15`.
  - Series of 2026-11-28 on the second computer: the same program, built with MSVC 19.43 (Visual
    Studio 2022) and slangc of the Vulkan SDK 1.4.363.1.
  - Third series of 2026-12-11: tag `measurements-2026-11-29`, the commit that added its data to this
    folder, with version 1.1 of the library. The function `setMergedPass()` exists only on this branch
    and replaces the chain with one pass that computes tonemapping, color grading and grayscale
    (`shaders/merged.slang`), for the configuration `merged`.
  - Recording of 2026-12-11: the program of the chain series, run under `xcrun xctrace record` with
    the template Metal System Trace of Instruments (Xcode 26.3).
- Engine benchmark: `examples/postprocessing_measure` in the fork of the Vienna Vulkan Engine, commit
  [`96c8215`](https://github.com/orcunilker/VVE-using-VVPPL/tree/96c821569a0cfaa585dc81f4b6347e8f584bea0b)
  on the branch `V3_measurement`, with the library `v1.0`. Its timestamps are written only with
  `VVPP_GPU_TIMESTAMPS=1`.

## Data

Each CSV line is one run, the mean of its timed calls or frames in ms. Within a round, every
configuration ran once.

- `2026-10-25/`: the series of Tables 5.4 and 5.5 and Figures 5.2 and 5.3, 20 rounds.
  - `standalone.csv`, `standalone-gpu.csv`: standalone benchmark at 1920 × 1080 and 3840 × 2160,
    the empty chain, the 15 single effects and the full chain, without and with GPU timestamps.
    `mean_ms` is the call time, `gpu_ms` the time between the two timestamps around `apply()`.
  - `engine.csv`, `engine-gpu.csv`: engine benchmark at 1920 × 1080, the direct copy, the empty
    chain and the full chain. `mean_ms` is the frame time, `gpu_post_ms` the post-processing GPU
    time and `gpu_frame_ms` the GPU time of the whole command buffer, both 0 without timestamps.
  - `protocol.json`: the protocol fixed before the series.
- `2026-11-08/`: the chain series of Table 5.6 and Figure 5.4, 20 rounds. Besides the configurations
  of the standalone benchmark above, the default chains of the example applications (`vsg3`:
  chromatic aberration, vignette and film grain, `vve5`: in addition tonemapping and grayscale) and
  the invert shader repeated in three, five and fifteen passes (`invert3`, `invert5`, `invert15`).
  `protocol.json` lists the effects of every chain.
- `2026-11-06/`: the earlier run of the chain series with the same program and configurations, during
  which the display was asleep. Section 5.4 compares it with the other two series.
- `2026-11-28-windows/`: the chain series repeated with the same configurations and protocol on the
  NVIDIA GeForce MX150 of the second computer, Table 5.7 together with the chain series of 2026-11-08.
- `2026-12-11/`: the third series of Table 5.8, 20 rounds: the empty chain, tonemapping, color grading
  and grayscale alone (`tonemap`, `colorgrade`, `greyscale`) and the three in three passes (`tcg3`) and
  in one pass (`merged`).
- `2026-12-11-instruments/`: the recording of the GPU work of Section 5.3, with the scripts that made
  and evaluate it. `run.py` launched the program of the chain series with GPU timestamps under the
  Metal System Trace of Instruments, once for the empty and once for the full chain at both sizes.
  `record.py` exports the table `metal-gpu-intervals` of each trace and reduces it to the timed calls.
  `runs.csv` has one line per run, `calls.csv` the timed calls of each run with the times of their
  passes in ns, relative to the first timestamp. The traces and the exported tables are not included.

## Reproducing the tables and figures

The scripts need Python 3 with numpy, scipy and matplotlib. The thesis was built with numpy 2.5.4,
scipy 1.18.1 and matplotlib 3.11.2. From this folder:

```sh
python3 analyze.py 2026-10-25/standalone.csv effect_cost.tex . 2026-10-25/standalone-gpu.csv
python3 analyze_engine.py 2026-10-25/engine.csv engine_cost.tex . 2026-10-25/engine-gpu.csv
python3 analyze_chains.py 2026-11-08/standalone.csv 2026-11-08/standalone-gpu.csv chain_cost.tex .
python3 compare_series.py 2026-10-25 2026-11-06 2026-11-08
python3 compare_computers.py 2026-11-08/standalone-gpu.csv 2026-11-28-windows/standalone-gpu.csv computers.tex
mkdir -p windows && python3 analyze_chains.py 2026-11-28-windows/standalone.csv 2026-11-28-windows/standalone-gpu.csv windows/chain_cost.tex windows
python3 analyze_merged.py 2026-12-11/standalone.csv 2026-12-11/standalone-gpu.csv merged_cost.tex
python3 2026-12-11-instruments/analyze.py
```

`analyze.py` writes Table 5.4 (`effect_cost.tex`) and Figure 5.2 (`eval_additivity.pgf`),
`analyze_engine.py` Table 5.5 (`engine_cost.tex`) and Figure 5.3 (`eval_engine_rounds.pgf`), and
`analyze_chains.py` Table 5.6 (`chain_cost.tex`) and Figure 5.4 (`eval_chains.pgf`). All three print
the differences, confidence intervals and p-values that chapter 5 reports: paired differences per
round, 95 % confidence intervals, t-tests with the Holm correction and the Wilcoxon signed-rank test
as a check. `compare_series.py` prints the empty chain and the mean cost of an effect in each series
and their differences between the series, which Section 5.4 reports. In the thesis, `engine_cost.tex` additionally has three `\phantom{{<}\,}` set by hand
for the alignment of the column.

`compare_computers.py` writes Table 5.7 (`computers.tex`) and prints the costs of the pointwise
effects, the read and write model and the deviations of the chains on both computers. Run on the
series of the second computer, `analyze_chains.py` prints the tests of its chains that Section 5.3
reports; its table and figure are not part of the thesis. `analyze_merged.py` writes Table 5.8
(`merged_cost.tex`) and prints the saving of the merged pass with its tests and the merged pass against
the three effects alone. `2026-12-11-instruments/analyze.py` writes `results/RESULTS.md` with the passes of
the recording: how much of the second blit lies after the second timestamp, and how long the blits and
the effect passes take in the empty and in the full chain.
