# Model comparison (run 3, package 4, 23 December 2026)

Candidates against the champion (qwen3 4B instruct 2507 Q4_K_M) under the frozen prompt
`2026-12-22.6`, on the same first 10 dev emails. Hardware: GTX 1650 Ti 4 GB, 16 GB RAM,
native Ollama, one model in memory at a time, memory guard on. Docker and WSL stopped.

**Rule, fixed before any candidate ran:** a candidate goes to the full dev + OOD run only if
its smoke field accuracy **and** health recall are both within 5 points of the champion's.
The champion is not changed by this comparison in any case (ADR 027: promotion is the
owner's decision).

| Model | Licence | Fields | Health recall | Allergy recall | Invalid JSON | p50 / p95 | VRAM (GPU share) | Verdict |
|---|---|---|---|---|---|---|---|---|
| qwen3:4b-instruct-2507-q4_K_M (champion, replayed) | Apache-2.0 | **97.5 %** | 100 % | 100 % | 0 % | 21.7 / 39.3 s | 2.5 GB (100 %) | baseline |
| qwen3:1.7b | Apache-2.0 | 83.8 % | 100 % | 100 % | 0 % | 4.6 / 7.9 s | 1.47 GB (100 %) | not qualified (−13.7) |
| llama3.2:3b | Llama 3.2 Community | 78.8 % | 100 % | 100 % | 10 % | 5.0 / 7.9 s | 2.32 GB (100 %) | not qualified (−18.7) |
| nuextract (3.8B) | Apache-2.0 | 35.0 % | 0 % | 0 % | 90 % | 38.1 / 40.8 s | 3.14 GB (74 %) | not qualified (−62.5) |

Ten emails give wide intervals: these are screening results, not a ranking. Every number is
provisional, like the rest of the benchmark (gold labels not yet reviewed by the owner).

## Notes

- **NuExtract** has an Ollama build, but its chat template renders only user and assistant
  messages: the system message of prompt `.6` (instructions, schema, quoting rules) is
  dropped. It also expects its own JSON-template input format. Its result says nothing about
  NuExtract with its native format; testing that would need a new prompt version, which this
  run may not create. It also spilled 26 % of the model to the CPU and tripped the memory
  guard twice while loading (free RAM fell from 4.0 to under 2 GB); the third attempt ran
  after the 2-minute wait, replaying the 8 answers already recorded.
- **qwen3:1.7b** is five times faster with the same health recall on these 10 emails; it
  loses on field values. A candidate for a later fast pre-screen, not for extraction.
- **llama3.2:3b**: one email in ten counted as invalid JSON by the harness.

## Files

- `mlflow-table.md`: the same table read back from MLflow
  (`.\tasks.ps1 tracking-compare --prefix evaluation/reports/model-comparison/ --out ...`).
- `qwen3-baseline/`, `qwen3-1.7b/`, `llama3.2-3b/`, `nuextract/`: the smoke reports.
- `evaluation/cassettes/<model>.jsonl`: the recorded answers (replay with `--offline`).
- MLflow experiment `email-extraction-bench` (`tasks.ps1 tracking-sync`): one run each.
