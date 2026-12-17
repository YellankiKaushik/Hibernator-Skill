# Synthetic benchmark results

## Current production-hardening measurements — 2026-12-17

Each measurement used one isolated synthetic Git project on a Windows/NTFS test host; the harness ran no project code. Machine identifiers, personal paths, and runner-specific details are omitted. Peak memory is the benchmark process peak working set. Times are single-trial observations, not service guarantees.

| Workload | Scan | Plan | Stage | Verify | Undo | Candidate logical bytes | Peak working set |
|---|---:|---:|---:|---:|---:|---:|---:|
| npm, 1,000 files × 128 B | 1.4562 s | 0.7507 s | 1.5651 s | 0.5212 s | 1.5522 s | 128,040 B | 99,790,848 B |
| npm, 10,000 files × 4 KiB | 13.2375 s | 5.7537 s | 12.1345 s | 4.9965 s | 15.5964 s | 40,960,040 B | 102,989,824 B |
| npm, 50,000 files × 128 B (scan only) | 102.7371 s | — | — | — | — | 6,400,040 B | 93,392,896 B |
| npm, 100,000 files × 128 B (scan only) | 173.7127 s | — | — | — | — | 12,800,040 B | 156,385,280 B |

Additional shape checks:

| Shape | Result |
|---|---|
| Mixed Node/Python, 100 npm files × 32 B, 1 MiB artifact, real bundled-pip venv | Scan 5.8894 s; plan 4.2867 s; stage 6.8084 s; verify 2.4118 s; undo 6.9456 s; 24,496,588 candidate logical bytes; 101,261,312 B peak; `UNDONE`. |
| Nested monorepo, 100 files | Scan 0.5672 s; found only `apps/web/node_modules`; 3,240 candidate logical bytes. |
| Deep tree, 1,000 files at 12 directory levels | Scan 2.7169 s; 128,040 candidate logical bytes. |

The current 10,000-file case is faster than the previously recorded 10,000 × 4 KiB run (scan 31.3322 s, plan 10.5890 s, stage 18.9846 s, verify 5.8173 s, undo 16.0431 s), but that older run used Python 3.13.14 while this one used 3.11.9. The observed process peak is higher in the current run (about 103 MB vs 52 MB); traversal speed improved, while peak-memory comparison is affected by runtime and environment differences and should not be treated as controlled regression evidence.

Every full lifecycle finished `UNDONE`; stage and undo reported zero reclaimed bytes. The 50,000- and 100,000-file trials measured scan only. The benchmark script bounds total payload to 512 MiB, limits runs to 100,000 files, and emits progress on stderr.

## Historical Windows / NTFS comparison

Command: `python benchmarks/benchmark_synthetic.py --files 10000 --payload-bytes 4096 --trials 1`

The benchmark generated and removed only disposable temporary Git projects.

| Measurement | Result |
|---|---:|
| Platform | Windows / NTFS |
| Filesystem | NTFS |
| Trials | 1 |
| Candidate files | 10,000 payload files plus package metadata |
| Candidate logical bytes | 40,960,040 |
| Peak process working set | 52,314,112 bytes |
| Scan | 31.3322 s |
| Plan | 10.5890 s |
| Stage with validation and same-volume move | 18.9846 s |
| Verify with fingerprints | 5.8173 s |
| Undo with validation | 16.0431 s |
| Reclaimed bytes | 0 |
| Final transaction state | `UNDONE` |

An initial 1,000-file smoke trial and a 10,000-file / 128-byte setup trial also completed, but the 4 KiB payload trial above is the representative result.

These are single-trial measurements on one local Windows/NTFS environment. They are not a cross-platform performance claim. Scan, plan, stage and undo include repeated safety validation and tree fingerprints; large dependency trees can take noticeable time. Staging changes location on the same volume and does not reclaim storage.
