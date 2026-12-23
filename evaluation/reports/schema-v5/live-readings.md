# Live hardware readings, schema v5 smoke run (2026-12-22)

The report next to this file was rebuilt offline from the cassette after a metric fix (the
"quote before value" column counted health items, whose key order Ollama sets alphabetically).
Offline rebuilds cannot read hardware, so the live readings are kept here, copied from the run
output:

- VRAM, read after the first email with the model loaded at `num_ctx` 2048:
  2.33 GB on GPU of 3.23 GB (**72.2 % on GPU**). baseline-v3 (num_ctx 4096): 2.35 of 3.54 GB,
  66.2 %.
- Host: minimum free RAM 3.61 GB, maximum commit 30 %.
- Answer length 159-266 tokens (baseline-v3: 214-337), prompt 590-699 tokens, generation about
  10-11 tokens/s including prompt processing.
