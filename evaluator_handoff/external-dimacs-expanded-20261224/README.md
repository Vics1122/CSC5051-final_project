# Expanded external DIMACS evaluation (2026-12-24)

## Protocol and scope
12 new graphs, six graph families (two per family), seven frozen Historical Low solvers, two solver seed settings (offset 0 and 1009). 168/168 valid solver outputs, 14/14 batches complete. This is a post-hoc external benchmark extension; graph list and target k were frozen before scoring, and checked against five public, seven hidden and six prior external graphs. No model calls or code updates. Existing 45-second limit, public baseline image, offline container; three batches concurrently on one host, so timing comparisons should be interpreted cautiously. This is not a new sealed evaluation or a High-effort experiment. See dimacs_manifest.json, verification.json, per_graph.csv and the reproduction commands below. The final graph list and target color budgets are recorded in the manifest.

## All-method summary
Mean total = average of the two within-seed conflict sums. Reduction is relative to B0. Win/tie/loss compares the per-graph seed means against B0. Lower is better.

| Solver | Offset 0 | Offset 1009 | Mean total | Reduction | W/T/L | Mean improvement excluding flat1000_50_0 |
|---|---:|---:|---:|---:|---:|---:|
| B0 | 1209 | 1216 | 1212.5 | 0.00% | 0/12/0 | 0 |
| Original G1 | 1179 | 1204 | 1191.5 | 1.73% | 3/9/0 | 1.5 |
| Original G2 | 1209 | 1205 | 1207 | 0.45% | 1/11/0 | 5.5 |
| Original G3 | 1209 | 1213 | 1211 | 0.12% | 1/11/0 | 1.5 |
| Strong G1 | 1074 | 1081 | 1077.5 | 11.13% | 4/7/1 | 7 |
| Strong G2 | 1169 | 1231 | 1200 | 1.03% | 3/5/4 | -61.5 |
| Strong G3 | 1055 | 1089 | 1072 | 11.59% | 4/7/1 | 8 |

## Per-graph results (mean conflicts over two seeds)

| Graph | Family | B0 | Original G1 | Original G2 | Original G3 | Strong G1 | Strong G2 | Strong G3 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| DSJC125.5 | Random | 0 | 0 | 0 | 0 | 0 | 0.5 | 0 |
| DSJC250.9 | Random | 0.5 | 0 | 0.5 | 0.5 | 0 | 1 | 0 |
| flat300_26_0 | Flat | 0 | 0 | 0 | 0 | 0 | 68 | 0 |
| flat1000_50_0 | Flat | 1196.5 | 1177 | 1196.5 | 1196.5 | 1068.5 | 1122.5 | 1064 |
| le450_15a | Leighton | 8 | 7 | 2.5 | 6.5 | 0 | 0.5 | 0 |
| le450_25b | Leighton | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| DSJR500.1 | Geometric / spatial | 1 | 1 | 1 | 1 | 0 | 0 | 0 |
| miles1000 | Geometric / spatial | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| fpsol2.i.2 | Register allocation | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| inithx.i.2 | Register allocation | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| queen11_11 | Structured | 6.5 | 6.5 | 6.5 | 6.5 | 9 | 7.5 | 8 |
| myciel7 | Structured | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## Interpretation
The original six-graph evaluation showed a 735-to-643 single-seed decrease for Strong G3, with the entire net gain of 92 coming from flat1000_60_0 (other graphs had gains offset by losses). The expanded set is separate and is not pooled with that historical result. Strong G3 had the lowest mean total on the expanded set, with gains in four graph families (Random, Flat, Leighton, Geometric/spatial), a regression in the Structured family (queen11_11), and ties on both Register allocation instances. 94.31% of its net gain came from flat1000_50_0; without this graph, B0=16 and Strong G3=8. Strong G1 was similar (11.13% reduction; 4/7/1 W/T/L); Strong G2 showed a mixed pattern, regressing on four graphs. Seven of twelve B0 graphs were already conflict-free at both seeds. The aggregate is dominated by a large dense graph and this is a post-hoc diagnostic with only two solver seed settings, not a statistical proof of generalization or of research-condition superiority. Report all graphs, including ties and regressions; do not select favorable cases.

## Report-ready English paragraph
To assess external transfer, we extended the historical Low-effort diagnostic with 12 previously unused DIMACS graphs spanning six graph families, using seven frozen solvers and two solver seed settings per graph under the existing 45-second per-instance limit. All 168 evaluations returned valid solver outputs. Strong G3 reduced mean total conflicts from 1,212.5 to 1,072 (11.59%), outperforming B0 on four graphs, tying on seven, and worsening on one, based on per-graph means across the two seeds. The improvement was concentrated in flat1000_50_0 (132.5 of 140.5 fewer conflicts); excluding this graph, mean total conflicts decreased from 16 to 8. Seven baseline instances were already conflict-free at both settings, limiting measurable gains. These results support partial external transfer of structural rewriting, but not uniform generalization or the superiority of a research condition across graph families. The two seeds are solver evaluations, not independent LLM research runs.



## Reproduce

From the repository root (Python 3.12, Docker Linux containers; no API key):

    python download_public.py
    docker build -t a5-gc-public:baseline upstream/environment
    python evaluator_handoff/external-dimacs-expanded-20261224/reproduce.py --image a5-gc-public:baseline

The runner downloads only the 12 public DIMACS graph files from their recorded URLs and verifies their SHA-256 hashes, reconstructs normalized undirected edges, validates the exact frozen solver/probe bytes, and uses the original 45-second hard limit, unmodified inner budgets, seed offsets 0 and 1009, 2 CPUs, 12 GiB, 128 PIDs, no network, and read-only mounts. Three batches run concurrently by default; stochastic and wall-clock-dependent results may differ on another host. Rerun output goes to a separately named directory; the committed results remain unchanged. No private graph, private score trace, raw campaign, reference anchor, API credential, or full evaluator bundle is published. The original private overlap check cannot be independently repeated without authorized sealed access.
