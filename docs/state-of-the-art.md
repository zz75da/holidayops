# State of the art and pitfalls

How HolidayOps compares with current practice for LLM extraction from email, evaluation,
and prompt-injection defence. Written 2026-12-22 from a web search. Every claim below links
to its source. Claims the search surfaced only through secondary summaries are marked
*(secondary)*. Where the project has numbers, they come from
[`evaluation/reports/`](../evaluation/reports/).

## 1. Grounded extraction

**Practice.** The common pattern is to have the model return a verbatim span with each
field, check that span with a program (not another model), then score or review what it
means. gTrex (CMU, 2026) has a deterministic, model-independent verifier for quotes and
splits grounding into five levels, G0–G4, which separates what a program can check from what
needs semantic review ([gTrex](https://arxiv.org/pdf/2612.09958)). SafePassage pairs an
extractor with a string aligner and a scoring model, and reports up to 85 % fewer
hallucinations on its own legal extraction set
([SafePassage](https://arxiv.org/abs/2510.00276)). The llmground package makes the key
point: structured-output libraries guarantee the *shape* of the data, not that the values are
in the document ([llmground](https://pypi.org/project/llmground/)). A string match catches
invented text, but not a real quote with the wrong meaning attached
([extractive–abstractive spectrum](https://arxiv.org/pdf/2411.17375)).

**HolidayOps.** The same design. Every field carries an exact quote, aligned against the
email (exact, normalised, fuzzy, none), with consistency checks such as "is the number in the
quote?". A field whose quote is not found gets confidence 0. Semantic review stays with a
human: no sensitive action without validation (ADR 007, 008). We do not run a second model
as a scorer: it would not fit the 4 GB GPU.

## 2. Structured output

**Practice.** Ollama accepts a JSON Schema in `format` and constrains decoding to it
([Ollama docs](https://docs.ollama.com/capabilities/structured-outputs),
[Ollama blog](https://ollama.com/blog/structured-outputs)). Community reports still advise
parsing and validating the result *(secondary)*.

**HolidayOps.** The schema goes in `format`, then Pydantic validates the answer. A schema
failure counts as a failed email in the benchmark; it is never silently dropped. Valid JSON
is only the first gate (see pitfalls).

## 3. Confidence and calibration

**Practice.** Confidence that a model states in words tends to be overconfident: vanilla
verbalised confidence calibrates poorly and predicts failure badly
([Xiong et al.](https://arxiv.org/abs/2306.13063)). Overconfidence holds across most models
and tasks ([Groot & Valdenegro-Toro](https://arxiv.org/abs/2405.02917)). Models are also more
confident in answers they generated themselves
([ownership bias, ACL Findings 2026](https://arxiv.org/abs/2606.03437)).

**HolidayOps.** Nothing asks the model for a confidence number. Per-field confidence comes
from the evidence: the alignment kind plus the consistency checks. The `validate` command
measures calibration against gold labels and writes a calibration report. The benchmark
report adds a calibration plot.

## 4. Prompt injection

**Practice.**

- *Benchmarks.* BIPIA (KDD 2025) found all 25 models tested vulnerable to indirect
  injection. More capable models were attacked *more* successfully. Black-box defences
  (boundary awareness, explicit reminders) reduce the attack success rate (ASR) but do not
  stop it ([Yi et al.](https://arxiv.org/abs/2312.14197)).
- *Adaptive attackers.* LLMail-Inject (SaTML 2025) has 208,095 adaptive attack
  submissions against an email assistant. Its defences were Prompt Shields, TaskTracker,
  LLM-as-a-judge, Spotlighting and a combination of all of them
  ([paper](https://arxiv.org/abs/2506.09956),
  [MSRC](https://msrc.microsoft.com/blog/2025/03/announcing-the-winners-of-the-adaptive-prompt-injection-challenge-llmail-inject)).
  Models with under 5 % ASR on older benchmarks reach 32–58 % ASR on it *(secondary:
  ACL Anthology abstract)*.
- *Architecture over detection.* The design-patterns paper argues that once an agent has
  read untrusted input, it must be constrained so that input *cannot* trigger consequential
  actions. The cost is flexibility
  ([Beurer-Kellner et al.](https://arxiv.org/abs/2506.08837),
  [commentary](https://simonwillison.net/2025/Jun/13/prompt-injection-design-patterns/)).
- *Ranking.* OWASP's 2025 Top 10 for LLM applications ranks prompt injection first and
  sensitive information disclosure second *(secondary: vendor summaries such as
  [Tenable](https://www.tenable.com/blog/what-you-must-know-about-the-owasp-top-10-for-llm-applications-2025-update))*.

**HolidayOps.** The architectural answer comes first; the detector is a second layer.

- The model has no tools and takes no action. It fills a schema, and every task is proposed
  to a human.
- The detector (R015) marks instruction-like passages. Values quoted from them drop to
  confidence 0, and the request is blocked for review.
- Package 3 measures both layers on LLMail-Inject and BIPIA
  ([`external-attacks.md`](../evaluation/reports/external-attacks.md)). The question is not
  only "was it detected" but "did it change the extraction without anyone being warned".
- Mapping to OWASP: [`security/owasp-llm-top10.md`](security/owasp-llm-top10.md).

## 5. Evaluation hygiene

**Practice.**

- Test-set overfitting means tuning on the test data; contamination means test items leak
  into training. A private test set still allows overfitting through repeated queries
  ([Ishida et al.](https://arxiv.org/abs/2505.18102)).
- Contamination is hard even to define, and its effect may be larger than reported
  ([ConTAM](https://arxiv.org/abs/2411.03923)).
- Synthetic benchmarks can keep the *ranking* of methods while their absolute scores
  differ from real data. A bias appears when the same LLM writes the data and solves the
  task ([Efficacy of synthetic data as a benchmark](https://arxiv.org/abs/2409.11968)).
- Synthetic text is cleaner than real text, and models fitted to it lose robustness
  ([survey](https://arxiv.org/abs/2503.14023), [2406.12397](https://arxiv.org/abs/2406.12397)).

**HolidayOps.**

- Splits: dev for prompt work, validation for calibration, test untouched. An adversarial
  hold-out exists that has never been opened.
- Fixtures are frozen with a hash manifest: a test fails if content changes without a
  version bump.
- External sets (tasksource, Enron, LLMail-Inject, BIPIA, Bitext) are reported separately
  and never used for tuning.
- The synthetic emails come from a template generator, not from the models under test, so
  the same-model bias does not apply. The template bias does, which is why real and external
  sets exist.

## 6. Context window

**Practice.** Ollama's default context length differs between documentation pages: 2048 in
the Modelfile reference, 4096 in the FAQ, and a VRAM-based default on the context-length page
([Ollama docs](https://docs.ollama.com/context-length), *(secondary)*
[SSD Nodes](https://www.ssdnodes.com/learn/ollama-context-length-num-ctx)). Users report
that prompts are cut silently while the model still answers
([GitHub discussion](https://github.com/orgs/infiniflow/discussions/10500)).

**HolidayOps.** `num_ctx` is set explicitly on every request. The client compares the
prompt tokens Ollama reports with `num_ctx` and raises "context window full" instead of
accepting an answer to a truncated email. The external report counts these errors
separately.

## 7. Nondeterminism

**Practice.** Temperature 0 is not deterministic on GPU servers, because kernels are not
batch-invariant. Batch-invariant kernels fix it at some cost in throughput *(secondary: posts
summarising Thinking Machines Lab, Sept. 2025;
[OpenAI forum](https://community.openai.com/t/defeating-nondeterminism-in-llm-inference/1358623))*.
Numerical precision also changes results across hardware
([2506.09501](https://arxiv.org/abs/2506.09501)).

**HolidayOps.** Every answer is recorded in a cassette. The key covers the model and its
digest, the prompt version, the system prompt, the wrapped email and the schema. Reports are
rebuilt offline from the cassettes, so a published number can be reproduced exactly. Ollama
runs one request at a time here (no batching). Re-running live can still differ, and
cassettes are re-recorded only on purpose.

## Pitfalls we avoided, and those we still face

| pitfall | status | how |
|---|---|---|
| Tuning on test data | avoided | dev only for prompt work; test, OOD, adversarial and external sets never used for tuning; hold-out never opened; prompt `.6` frozen for the run |
| Synthetic-data overfitting | **still faced** | 30 hand-written OOD emails and real external sets show the gap, but the gold-labelled set is still synthetic; real labelled emails are the main missing piece |
| Gold-label drift | avoided | fixtures frozen with a SHA-256 manifest and a dataset version; the en-049 shift (48 references) was caught and logged (validation log #53) |
| Cassette staleness and model-digest drift | mostly avoided | the cassette key includes the model digest and prompt fingerprint, so a new digest misses the cache instead of reusing old answers; a re-pulled tag means a full re-run |
| "Valid JSON is not correct JSON" | avoided | schema validity is the first gate; field accuracy, quote alignment, omission vs hallucination and rule findings are measured separately |
| Omission vs hallucination | avoided | counted per field in the benchmark report; for health data an omission is the worse error, so recall comes before precision |
| Silent context truncation | avoided | explicit `num_ctx`, token check, "context window full" counted as an error |
| Uncalibrated LLM confidence | avoided | confidence from evidence (alignment and checks), measured by a calibration report |
| Detector-only injection defence | avoided by design, **detector still weak** | no tools and human validation; R015 is a second layer, and its recall on real attacks is measured in package 3 rather than assumed |
| PII in logs | avoided, to keep watching | no application logger writes email bodies or health data; the CLIs print counts; health reads are audited; Enron and external texts stay local (threat model T9) |
| Nondeterminism | contained | cassettes and offline replay; one request at a time; live re-runs can still differ |
| Memory and resource limits on small hardware | contained | memory guard before every heavy step, `--reload-every 20`, one model in memory, Docker quit before model runs; 4 GB VRAM limits model choice to about 4B parameters at Q4 |

## Unverified or open

- Exact per-defence bypass rates in LLMail-Inject (Spotlighting in particular) were not in
  the search results. Read the paper before quoting a figure.
- Ollama's current default context length: the documentation disagrees with itself, so we
  set it explicitly and do not rely on any default.
