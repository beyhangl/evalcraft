# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.13.0] — unreleased

Playback: run your current agent code against recorded model responses.

Until now an offline evalcraft test read a recording back. That checks a saved
run against your contracts, but it can't tell you whether a change to your
agent broke something, which is the first thing people want to know.

### Added
- **Reusable stateful scenarios**: `Scenario`, `ScenarioStep`, `ScenarioAction`,
  `StepOutcome`, `run_scenario`, and `run_scenarios` execute isolated environment
  code against explicit status, result, and business-state expectations.
  Detached before/after observations, independent expectation handling, honest
  action-attempt cassettes, and fresh-directory reports preserve evidence.
  `examples/stateful_scenarios.py` runs without model keys or optional SDKs;
  Pactrun provides the optional synthetic refund environment and case pack.
- **`playback(cassette)`** and **`@pytest.mark.evalcraft_playback(path)`** with
  the `evalcraft_playback` fixture. Your agent runs for real, and each OpenAI
  Chat Completions or Anthropic Messages call (sync or async) is answered from
  the recording. Every call must match the recorded request (model, messages,
  tool calls and results, system prompt, tool names), so a tool that stopped
  running, a tool bug or an edited prompt fails with the field that changed:
  `messages[3].content.status: recorded "shipped", now "unknown"`. Tool results
  are matched to the call they answer, and tool descriptions, schemas and
  settings such as `temperature` and `tool_choice` are compared too. More calls
  than recorded, fewer calls, a request with no recording, an unsupported
  client method (Responses API, `.parse()`, streaming) and errors the agent
  swallows all fail. Other network access, sync or async, is blocked except
  localhost. `match="sequence"`, `ignore_request_fields`, `allow_hosts` and
  `require_all` relax it.
- In pytest the fixture plays back by default and records live with
  `--evalcraft-record=new` (missing or expired) or `all`. Playback problems are
  reported as a failure of the test, once. A live recording is saved only if
  the test passes.
- **`examples/order-agent`**: a support agent and one offline test. Break the
  agent, not the recording, and the test fails; undo it and it passes. The
  test suite checks this on every run.

### Changed
- `GeminiAdapter` uses the current `google-genai` client, including sync and async
  non-streaming calls. Fresh/cache input and thinking-token accounting are
  recorded separately; requested functions are not labelled as executed tools.
  The Gemini extras and doctor discovery now use `google-genai`.
- Contributor onboarding reflects the package layout and gives an API-key-free
  first contribution path. Author metadata is `beyhangl <beyhangl@gmail.com>`.
- The OpenAI and Anthropic adapters store the exact request (in a normalised
  form) and response of each call in span metadata, so playback can reproduce
  them. Cassettes are larger. Older cassettes still play back, rebuilt from the
  recorded text.

### Data refresh (2026-12-02)
- **Prices** checked against the providers' pricing pages on 2026-12-02. New:
  Claude Fable 5.2 and Mythos 5.2 ($8/$40), Claude Haiku 5.5 ($0.10/$0.50),
  GPT-6.2 Astra ($8/$40), GPT-6.2 Sol ($2/$10), GPT-6.1 Terra ($1/$5) and
  GPT-5.5 Pro ($30/$180). Changed: GPT-5.6 Sol's promotion ended ($5/$30, was
  $4/$20), GPT-5.2 Pro is $21/$168 (was $10.50/$84), Claude Sonnet 5.5 reads
  cache at 0.05x, and GPT-4o and GPT-4o mini read cache at 0.5x (was billed at
  0.25x). Haiku 5.5 costs 5x for prompts over 100,000 tokens, which the table
  can't express, so those calls are under-counted.
- **Retirement calendar** checked on 2026-12-02. New: Claude Opus 4.5 retires
  2027-01-22. The dated GPT-4o, GPT-4o mini, GPT-4.1 and GPT-4.1 mini snapshots
  retire 2027-01-14. `gpt-5.5-cyber-preview` retires 2027-02-01. The base ids
  `gpt-5`, `gpt-5-mini`, `gpt-5-nano`, `gpt-5-pro`, `o3` and `o3-pro` shut down
  on 2026-12-11 with their snapshots (only the snapshots were listed before).
  Replacements are now named for the GPT-5.1, GPT-5.3 Codex and GPT-5.4 nano
  shutdowns.

### Fixed
- Playback blocks and restores both `httpx` and `httpx2` transports, covering
  current provider SDKs while retaining legacy SDK support. HTTP-mocked tests
  use the installed SDK's actual transport backend.

### Integration
- Documented the optional Pactrun cassette bridge and synthetic refund workflow,
  including the distinction between policy replay and changed-code playback.

## [0.12.0] — 2026-10-05

### Fixed
- **`evalcraft diff` missed argument changes.** Two runs that called the same
  tools in the same order and ended with the same answer were reported as
  unchanged even when the agent sent different arguments, for example
  `lookup_order(order_id="ORDER-999")` instead of `"ORDER-123"`. Tool calls are
  now compared field by field: argument changes are contract changes, result
  changes are informational, and arguments that are run-time timestamps or IDs
  on both sides are informational too. `--ignore PATTERN` drops fields and
  `--fail-on-contract` exits 1 on any argument change.

### Added
- `assert_same_tool_calls(run, baseline, ignore_fields=...)` fails a test with
  the exact field that changed against a baseline recording.
- `ReplayDiff.tool_changes`, `contract_changes` and `tool_args_changed`, and
  `evalcraft.replay.tool_diff.diff_tool_calls`.

### Documentation
- The case study is now labelled as an illustrative scenario. The team and the
  dollar figures were made up to show the workflow, and the page didn't say so.
- `CONTRIBUTING.md` said Python 3.9+ and that CI runs ruff and mypy. The floor
  is 3.10 and CI runs the tests and the build only. The README still called the
  project v0.1.0.

## [0.11.0] — 2026-10-05

Cost budgets and `check-stale` caught up with the model launches of the last few
weeks (Claude Sonnet 5.5, GPT-6.1 Sol, and the retirements that came with them).
Several of the fixes are for checks that passed when they should have failed.

### Fixed
- **Cost budgets passed for any model evalcraft didn't know.** A call to a model
  missing from the price tables, which included every Claude 5.x and GPT-6.x
  model, counted as $0, so `assert_cost_under` passed whatever the run cost.
  Calls with no recorded cost are now priced from the current tables, and a
  paid model with no known price fails the assertion with instructions to add
  one (`on_unknown_price="ignore"` restores the old behaviour).
- **Dated snapshots were priced as a bigger sibling.** OpenAI answers with ids
  like `gpt-4o-mini-2024-07-18`, and the first-prefix lookup priced that as
  `gpt-4o`, 16.7x too high (same for `gpt-4.1-mini-…`, `o3-mini-…`). The lookup
  now takes the exact id or an id it is a dated snapshot of (`-2024-07-18`,
  `-20251001`, `@20250929`, `-latest`), and never a different model that only
  shares a prefix: `gpt-5.5` was priced as `gpt-5`, `o3-pro` as `o3` (10x too
  low), `gpt-5-pro` as `gpt-5`, `gpt-4-1106-preview` as GPT-4 rather than GPT-4
  Turbo.
- **Wrong prices.** Claude Opus 4.6 was listed at 3x its price ($15/$75 instead
  of $5/$25), Claude Haiku 4.5 at $0.80/$4 instead of $1/$5, `gpt-4.1-mini` and
  `o4-mini` at half price, `gemini-2.5-flash` at its preview price. The
  Pydantic AI adapter kept its own table that disagreed with the others; it now
  uses the shared tables.
- **False CRITICAL for OpenAI reasoning models.** Since 0.7.0 every o-series,
  GPT-5 and `deepseek-reasoner` recording was reported as
  `reasoning_state_missing`. OpenAI recommends passing encrypted reasoning back
  but doesn't require it (and Chat Completions never returns it), and DeepSeek
  rejects it in input. The check now covers only models that require it:
  Claude Opus 5.5 and Fable 5.1.

### Added
- **Retirement calendar in `check-stale`.** Every recorded model is checked
  against the retirement dates OpenAI and Anthropic publish. A model that has
  been shut down is CRITICAL `model_shut_down`, one retiring within 90 days a
  WARNING `model_retiring` (`--retiring-within-days`, `retiring_within_days` in
  config, `--no-retirement-calendar`). For example Claude Sonnet 4.5 retires on
  2026-11-30 and OpenAI shuts down `o1`, `o3-mini`, `o4-mini` and `gpt-4.1-nano`
  on 2026-10-23. Dates are the providers' own platforms'; Bedrock, Google Cloud
  and Azure set their own schedules.
- **Prices for current models**: Claude Fable 5.1, Fable 5, Mythos 5.1/5, Opus
  5.5, Opus 5, Opus 4.8, Opus 4.7, Sonnet 5.5, Sonnet 5, Opus 4.5, Sonnet 4.5 and
  older 4.x snapshots; `o3-pro`, `gpt-5-pro`, `gemini-2.5-flash-lite`; GPT-6 Astra, GPT-6.1
  Sol, GPT-6 Sol, GPT-6 Luna, GPT-5.6 Sol/Terra/Luna and GPT-5.5. Cache rates
  are now per model (Opus 5.5 reads cache at 0.05x, GPT-6.1 Sol at 0.05x, GPT-5.x
  at 0.1x).
- **`register_price()` and `[tool.evalcraft.prices]`** to price fine-tunes
  (`ft:…` ids are matched exactly) and models evalcraft doesn't list yet.
  Registered prices also cover dated snapshots and win over the built-in table
  for the same id, without affecting other models. Local models (Ollama
  `name:tag` ids, `gpt-oss`) are never treated as unpriced paid models.
- **pass^k**: `consistency(runs, *checks)` reports mean, pass@k, pass^k and the
  gap between them over k recorded runs per task, and `assert_pass_hat_k`
  gates on it. One good run shows an agent can do a task; pass^k shows it does
  it every time.
- **`assert_cache_hit_rate_at_least(run, min_rate)`** catches a run whose cached
  prefix broke and now pays full price for re-sent context.

### Changed (behaviour)
- `assert_cost_under` can now fail where it used to pass (unknown paid model) or
  report a different total (calls without a recorded cost are priced).
- `check-stale` can now exit 1 on a recording of a model the provider has shut
  down, without `--models`.

## [0.10.0] — 2026-09-28

An opt-in expiry policy for recordings, so a suite can't quietly turn into a
record of how a model behaved a year ago.

### Added
- **`[tool.evalcraft]` in `pyproject.toml`.** Holds `expire_after_days`,
  `max_age_days`, `models`, `tools` and `prompts`, so `check-stale` and the pytest
  plugin share one policy and the CI step needs no flags. Paths are relative to
  the file. Evalcraft reads the nearest `pyproject.toml` that has the table,
  never above the repository root. Flags override it. A wrong type is an error,
  an unknown key a warning.
- **Expiry.** With `expire_after_days` set (or `--expire-after-days N`),
  `check-stale` reports an older recording as CRITICAL `expired` and exits 1.
  A recording with no timestamp gets an `unknown_age` warning instead of passing
  as new.
- **The pytest plugin applies the same policy** (`--evalcraft-expire-after-days
  N` or the config). Replaying an expired cassette fails in CI and raises an
  `EvalcraftExpiredCassetteWarning` locally. `--evalcraft-record=new` now treats
  an expired cassette like a missing one, so one command re-records exactly the
  stale recordings and leaves the rest alone. `0` switches a configured policy
  off for one run.
- Docs: [Keeping recordings fresh](docs/user-guide/expiry.md), with the
  re-record and review workflow.

### Changed
- New dependency on `tomli` for Python 3.10 only (3.11+ uses the standard
  library `tomllib`).
- Timestamps stored in milliseconds are read correctly for age checks.

## [0.9.0] — 2026-09-25

`check-stale` now catches three more ways a recording stops matching what you
ship. All three are warnings or notes, so existing CI gates keep their exit
codes. Existing cassettes load unchanged. The tool and alias checks need a
re-record with 0.9 to have data to compare.

### Added
- **Tool-definition drift (`--tools FILE`).** The OpenAI and Anthropic adapters
  now record each tool's name, description and a short hash of its parameter
  schema (everything but the name and description, so `strict` and a hosted
  tool's version count). `check-stale --tools tools.json` diffs them against the
  definitions your code ships (OpenAI, Anthropic or MCP format) and reports
  added, removed and changed tools as `tool_drift`
  warnings. The case it calls out by name is parameters that changed while the
  description did not, which leaves the model calling the tool the old way.
- **Run-time values baked into a recording.** `check-stale` always scans what
  the agent sent (LLM inputs and tool arguments, not outputs) for UUIDs,
  timestamps with a time of day and temp paths, and warns with
  `volatile_content`. Tool results and earlier assistant turns fed back into a
  prompt are skipped, as is any value that also appears in a recorded output. A recording like that can't match a rerun, so
  prompt-keyed mocks miss and every re-record churns the diff.
- **Model aliases.** The adapters record the model id you asked for when the
  provider served a different one. Such recordings get an INFO
  `floating_model_alias`. When the cassettes checked together show one id
  served by different snapshots, a `model_alias_moved` warning appears under
  "across cassettes" (and `across_cassettes` in `--json`).
- Python API: `StalenessChecker.check(..., current_tools=...)`,
  `evalcraft.staleness.find_alias_moves`, `find_volatile_values`, and
  `evalcraft.core.tool_defs` (`normalize_tool_definitions`,
  `load_tool_definitions`, `diff_tool_definitions`).

### Changed
- For cassettes recorded with 0.9+, `model_retired` judges the model id the code
  asked for. Asking for `gpt-4o`, being served `gpt-4o-2024-08-06` and passing
  `--models gpt-4o` used to be a CRITICAL false alarm. It is now the INFO
  `floating_model_alias`. Older cassettes keep exact matching on the served model.
- `check-stale --json` output gains a top-level `across_cassettes` list.

## [0.8.0] — 2026-09-24

The first run works, and a test run can no longer quietly rewrite its own
baseline. Most changes here came from running the published quickstart in a
clean environment and from how comparable open source test tools handle
recorded fixtures.

### Changed (behaviour)
- **A plain `pytest` never writes a cassette.** `@pytest.mark.evalcraft_capture`
  used to write its cassette on every run, whatever the record mode, so the
  documented "replay-only" default silently overwrote committed recordings.
  Writes now follow `--evalcraft-record`: `none` (default) never writes, `new`
  writes only cassettes that don't exist yet and never touches existing ones,
  `all` overwrites. To record, pass `--evalcraft-record=new`.
- **A missing cassette fails in CI.** In replay-only mode a missing cassette
  used to skip the test, so deleting a recording turned a red test into a skip
  and left CI green. When the `CI` environment variable is set it now fails.
  Locally it still skips with a hint. New `--evalcraft-missing=fail|skip`
  overrides either default.

### Fixed
- **The quickstart's first commands were broken.** The README told new users to
  run `pytest --evalcraft`, a flag that does not exist. It now shows
  `evalcraft init --framework generic` then `pytest`.
- **The scaffold `evalcraft init` generates failed on its first run.**
  `Cassette.add_span` promised to update metrics but did not, so counters like
  `llm_call_count` read 0 until the capture finished. It now updates them as
  spans arrive, sharing one code path with `compute_metrics()`.
- **The scaffold's replay tests could never pass.** In every framework template
  they loaded a cassette under a different name from the one the capture test
  saved. `init` now writes a small, deterministic sample recording, so record,
  replay and assert all go green on the first run, locally and in CI, with
  nothing skipped.
- **`evalcraft init` aborted without a terminal.** In CI or under a coding
  agent it now uses the default framework instead of aborting. Piped answers
  and real terminals still prompt.
- **Claude Opus 5.5 recordings are now checked for reasoning state.** Opus 5.5
  (released 2026-09-22) thinks on every turn, so a recording without its
  thinking blocks cannot be replayed faithfully. `check-stale` now reports that
  as CRITICAL. Claude 4.x stays excluded, because thinking is optional there.

### Added
- **An Agent Skill ships inside the package** at
  `evalcraft/.agents/skills/evalcraft/`, so coding agents can write evalcraft
  tests correctly. Install it with
  `uvx library-skills --claude --skill evalcraft`. It tells agents never to edit
  or re-record a cassette to make a failing test pass.
- `py.typed`, so type checkers use evalcraft's annotations, plus the
  `Framework :: Pytest` and `Typing :: Typed` classifiers.
- `examples/silent_tool_failure.py`, a runnable, no-API-key demo of an output-only
  eval passing a regression that the tool-call and cost assertions catch.
- `AGENTS.md` for agents working on the repo, and `SECURITY.md`.

### Tests
- The quickstart path, every framework scaffold (local and CI mode, zero
  skips), every example, the README's quoted output and every name the Agent
  Skill mentions are now all tested, so none of them can drift out of date
  unnoticed.

## [0.7.0] — 2026-09-21

Correctness and repositioning release. Two recorded values were wrong for modern
agent runs, and both are fixed here. **Existing cassettes are unaffected** — they
carry zeros in the new fields and price exactly as before.

### Fixed
- **Cost was overstated for cache-heavy runs — by up to an order of magnitude.**
  `TokenUsage` now segments prompt-cache tiers (`cache_read_tokens`,
  `cache_write_tokens`) and each tier is priced separately: providers bill cache
  *reads* at a steep discount and charge a premium to *write* the cache, so
  pricing every input token at the full rate badly overstated agent loops, where
  most of the prompt is re-sent each turn. On a realistic 100k-context loop this
  was ~6x. The OpenAI and Anthropic adapters now extract cache counts, and
  normalise a provider disagreement: `prompt_tokens` always means **fresh,
  uncached** input (Anthropic reports it that way already; OpenAI's includes the
  cached portion, so it is subtracted). New: `evalcraft.core.pricing`.
  *Note:* newly-recorded cache-heavy cassettes will report lower `cost_usd` than
  the same run recorded on ≤0.6.0 — the old number was wrong, not the new one.
- **Replay was invalid, not merely lossy, for reasoning models.** Extended-thinking
  responses carry opaque blocks (a signed `thinking` block; `redacted_thinking`
  data) that the provider requires back verbatim, and they were being dropped.
  The Anthropic adapter now captures them, and `check-stale` reports a new
  **CRITICAL** `reasoning_state_missing` finding for cassettes recorded from a
  reasoning model without them. New: `evalcraft.core.reasoning`.
- Token counts from mocked or unexpected SDK usage objects are coerced to plain
  ints, so a `MagicMock` can never land in a cassette as a token count.

### Changed
- **Dropped end-of-life Python 3.9** (EOL Oct 2025); minimum is now **3.10**.
  The `pytest` extra requires **pytest ≥ 8** — with `>=3.9` / `pytest>=7.0` an
  install could silently resolve to pytest 7, which pytest 9 no longer supports.
- **Repositioned.** The README, package description and docs now lead with the
  failure this actually catches — an agent that returns `200 OK`, reports "task
  completed", and skips the tool call that did the work — plus cost budgets,
  rather than the record/replay mechanism. Replay is how it works, not what it
  is for.
- **Honest caveats expanded.** Recorded-run tooling is not unique (Docker
  `cagent` ships committable session cassettes with baseline regression gating;
  EvalView ships `model-check` live-model drift detection). Evalcraft's narrower
  claim is that `check-stale` inspects the *saved artifact* and reports that it
  references a retired or swapped model. Also documents that a committed
  baseline is only trustworthy if nothing rewrites it — coding agents have been
  observed editing tests and golden fixtures to make them pass.

### Documentation
- **[What replay does and doesn't test](https://beyhangl.github.io/evalcraft/docs/user-guide/replay/)** —
  the README linked to this for two releases; now it exists. States plainly that
  `replay()` does not run your agent, so a green replay is not proof your current
  code works, and lays out which layer (replay / mocks / re-record + diff /
  live-eval) actually catches what.

## [0.6.0] — 2026-06-16

### Added
- **`assert_tool_trajectory`** — deterministic, `$0` tool-trajectory matching against a reference, in four modes: `strict` (exact tools, exact order), `unordered` (same tools with the same counts, any order — multiset equality), `subset` (every tool called is in the reference — no unexpected tools; the agent may skip some), and `superset` (every reference tool was called — all required present; the agent may add more). Complements `assert_tool_order` (which covers strict + ordered-subsequence) with the set/multiset comparisons agent trajectories are usually judged by. Reads only the recorded tool spans — no model call.

## [0.5.0] — 2026-06-16

### Added
- **Deterministic loop / repetition detection** — catch an agent stuck burning tokens on the same work, **offline and `$0`** (reads only the recorded spans, never calls a model):
  - `assert_no_loops` / `detect_loops` — flag the same `(tool_name, tool_args)` called more than `max_tool_repeats` times, or the same (or, with `similarity < 1.0`, a near-duplicate by token overlap) step output recorded more than `max_step_repeats` times. `detect_loops` returns a `LoopReport` of `LoopFinding`s for richer use.
  - `assert_no_repeated_tool_calls` — focused check on repeated identical tool calls.
- **`generate-tests` now emits a loop guard** (`assert_no_loops`) when the recorded baseline has tool calls and no loops of its own — locking the known-good run against future repetition regressions.

## [0.4.0] — 2026-06-16

### Added
- **Deterministic structured-output & tool-call-argument scorers** — a family of `$0`, offline, model-free assertions that lock the *shape* of what an agent returns. Agents increasingly emit structured JSON (function calling, `response_format`/structured outputs), and these turn "did it return the right shape?" into a byte-stable pytest check instead of an LLM-judge call:
  - `assert_output_json` — output is valid (or, with `embedded=True`, prose-wrapped) JSON.
  - `assert_output_json_schema` — output conforms to a JSON Schema. Schema may be a dict, a `.json` path, an inline JSON string, or a **pydantic model class** (pydantic is already a core dep). Uses a pure-stdlib JSON-Schema **subset** validator by default (type/required/properties/enum/min·max/length/pattern/items/uniqueItems/anyOf·allOf·oneOf/`$ref`+`$defs`), and transparently upgrades to full Draft 2020-12 if the optional `jsonschema` package is installed. The built-in validator **raises** on any keyword it doesn't implement, so a test can never get a false PASS.
  - `assert_output_has_keys`, `assert_output_field` (dotted/bracket paths, `equals`/`exists`), `assert_output_value_in` (enum), `assert_output_value_in_range` (numeric bounds, inclusive/exclusive).
  - `assert_match_groups` — fills the regex capture-group gap left by `assert_output_matches` (validates `.groups()` / `.groupdict()`).
  - `assert_tool_args_match_schema(tool_name, schema, which="all"|"any")` — validates each recorded `tool_args` dict against a schema. The deterministic, `$0` answer to "are the agent's tool calls shaped correctly?".
- **`generate-tests` now emits structured-output tests automatically** — when a recorded output parses as JSON, the generated pytest file gains `assert_output_json` + `assert_output_has_keys(...)` tests that lock the output's shape.

## [0.3.1] — 2026-06-16

### Fixed
- **README logo now renders on PyPI.** The header logo used a repo-relative path (`site/logo.png`), which only GitHub resolves — on PyPI it 404'd and showed the alt text. Switched to an absolute `raw.githubusercontent.com` URL so the logo renders on both GitHub and the PyPI project page. No SDK or docs behavior changes.

## [0.3.0] — 2026-06-01

### Added
- **`evalcraft check-stale`** — activates the provenance every cassette already records (model set, prompt hash, timestamp) to flag deterministic tests that have silently gone stale: a recorded model absent from the current `--models` set is **CRITICAL** (non-zero exit — a CI gate), a drifted `--prompts` hash is a **WARNING**, and age is **INFO**. Adds a `StalenessChecker` Python API (`evalcraft.staleness`) and refactors a shared `compute_prompt_hash` so recorded and recomputed prompt hashes match byte-for-byte. No new dependencies; runs fully offline.

## [0.2.1] — 2026-05-30

### Fixed
- **Removed references to the unregistered `evalcraft.dev` domain.** The cloud client and the `evalcraft cloud` CLI no longer default to a non-existent `api.evalcraft.dev` endpoint. There is **no public hosted service** — configure a self-hosted dashboard URL explicitly via `base_url=`, the `EVALCRAFT_BASE_URL` env var, or `~/.evalcraft/config.json`. A cloud call with no URL configured now raises a clear, self-host-pointing error instead of failing against a dead host. Also scrubbed the dead domain from the `evalcraft init` config template and the landing-page contact links.

## [0.2.0] — 2026-05-30

Ships everything developed since the initial `0.1.0` PyPI upload — a much larger
evaluation surface, new drift-catching and determinism tooling, an honest
re-scope of the project's positioning, several bug fixes, and a full lint/type
cleanup. Backward-compatible with `0.1.0` cassettes.

### Added

#### Evaluation
- **LLM-as-Judge scorers** — `assert_output_semantic`, `assert_factual_consistency`, `assert_tone`, `assert_custom_criteria` (OpenAI or Anthropic judge, configurable model)
- **RAG metrics** — `assert_faithfulness`, `assert_context_relevance`, `assert_answer_relevance`, `assert_context_recall`
- **Pairwise A/B** — `pairwise_compare` and `pairwise_rank` (round-robin tournament) with position-bias mitigation
- **Statistical eval** — `eval_n` with Wilson-score confidence intervals
- **Multi-judge consensus** — `JuryScorer`
- **Hallucination detection** — `assert_no_hallucination`, `detect_hallucinations` (per-claim breakdown)
- **Live-eval mode** — `run_live_eval` / `compare_to_baseline` + the `evalcraft live-eval` CLI: run scorers against the *real* model over a golden input set and gate CI on score regressions. This is the layer that catches model/prompt/retrieval drift, which replay cannot.

#### Cassettes
- **Provenance metadata** — each recording captures the model set, a prompt hash, SDK/Python versions, and record time (for staleness reasoning); surfaced in `evalcraft info`. Loads provenance-less cassettes unchanged.
- **Opt-in judge cache** — `evalcraft.eval.judge_cache.use_judge_cache(...)` / the `EVALCRAFT_JUDGE_CACHE` env var record/replay LLM-judge responses for deterministic, $0 judge scoring in CI (modes: `auto` / `record` / `replay`).

#### Other
- Regression `TrendDetector` for multi-run gradual-drift analysis
- **Gemini** and **Pydantic AI** adapters (Python); Gemini + Vercel AI adapters (JS)
- `evalcraft generate-tests` (pytest file from a cassette) and `evalcraft doctor` (setup diagnostics)
- TypeScript/JavaScript SDK (pre-release, source-only): capture/replay, mocks, 16 scorers, OpenAI/Gemini/Vercel AI adapters

### Fixed
- LangGraph adapter: two `NameError`s in `on_llm_end` / `on_chain_end` (referenced callback params they never receive)
- NetworkGuard: Python 3.9/3.10 crash from hard-coding the `all_errors` kwarg (added to the stdlib only in 3.11) — now forwards `**kwargs`
- De-flaked the JS fingerprint-determinism test (pinned `Span.timestamp`)
- Repointed the dead `evalcraft.dev` documentation URL to the GitHub Pages site

### Changed
- **Positioning** re-scoped from "The pytest for AI agents" to **"VCR for AI agents"** — honest about what replay does, and no longer colliding with DeepEval's tagline
- Documentation corrected for accuracy: offline-vs-live scorer labeling, fingerprint/regression semantics (detects *recorded* changes, not live drift), an accurate Python-vs-JS parity matrix, a fact-checked comparison table, and JS install instructions (build-from-source; not yet on npm)

### Internal
- ruff: 325 → 0 findings; mypy: made runnable and clean across the package (strict bug-catching checks kept on; annotation-completeness sub-checks right-sized to the codebase's style)
- 803 Python tests and 145 JS tests passing

## [0.1.0] — 2026-03-05

Initial public release of Evalcraft — the pytest for AI agents.

### Added

#### Core data model
- `Span` — atomic unit of capture, recording every LLM call, tool invocation, agent step, user input, and output with timing, token usage, and cost metadata
- `Cassette` — the fundamental recording unit that stores all spans from a single agent execution; supports fingerprinting for change detection, aggregate metrics, and JSON serialization/deserialization
- `AgentRun` — wrapper for live or replayed agent results
- `EvalResult` / `AssertionResult` — structured pass/fail results for assertions with score tracking
- `SpanKind` enum: `llm_request`, `llm_response`, `tool_call`, `tool_result`, `agent_step`, `user_input`, `agent_output`
- `TokenUsage` dataclass tracking prompt, completion, and total tokens

#### Capture
- `capture()` context manager — instrument any code block to record spans into a cassette
- `CaptureContext` — configurable capture session with name, agent name, framework tag, and optional auto-save path

#### Replay
- `ReplayEngine` — feeds recorded LLM responses back without making real API calls
- Tool result overriding for isolated replay testing
- `ReplayDiff` — compare two cassettes and detect changes in tool sequence, output text, token count, cost, and span count

#### Mock
- `MockLLM` — deterministic LLM fake with pattern-based response matching (`"*"` wildcard), token usage simulation, cost tracking, and automatic span recording
- `MockTool` — configurable tool fake with `.returns()` / `.raises()` / `.side_effect()` control

#### Eval scorers (8 built-in assertions)
- `assert_tool_called(cassette, tool_name, times=None, with_args=None, before=None, after=None)` — verify a tool was invoked, with optional count, arg, and ordering constraints
- `assert_tool_order(cassette, expected_order, strict=False)` — verify tool call sequence (strict or subsequence mode)
- `assert_no_tool_called(cassette, tool_name)` — verify a tool was never invoked
- `assert_output_contains(cassette, substring, case_sensitive=True)` — verify agent output text
- `assert_output_matches(cassette, pattern)` — verify agent output against a regex pattern
- `assert_cost_under(cassette, max_usd)` — budget enforcement
- `assert_latency_under(cassette, max_ms)` — latency enforcement
- `assert_token_count_under(cassette, max_tokens)` — token budget enforcement
- `Evaluator` — compose multiple assertions into a single evaluation with aggregate scoring

#### Framework adapters (4 adapters)
- `OpenAIAdapter` — patches the OpenAI Python SDK (`chat.completions.create`, sync and async) to auto-record LLM spans with token usage and cost
- `AnthropicAdapter` — patches the Anthropic Python SDK (`messages.create`, sync and async) with a built-in pricing table covering all Claude models
- `LangGraphAdapter` — injects a LangChain callback handler into compiled LangGraph graphs to record node executions, LLM calls, and tool calls
- `CrewAIAdapter` — instruments a CrewAI `Crew` to capture `kickoff()` timing, per-agent tool calls, task completions, and inter-agent delegation spans

#### pytest plugin (`pytest-evalcraft`)
- Auto-registered via `entry_points` — zero-config activation when evalcraft is installed
- Fixtures: `capture_context`, `mock_llm`, `mock_tool`, `cassette`, `replay_engine`, `evalcraft_cassette_dir`
- Markers: `@pytest.mark.evalcraft_cassette(path)`, `@pytest.mark.evalcraft_capture(name, save)`, `@pytest.mark.evalcraft_agent`
- CLI options: `--cassette-dir DIR`, `--evalcraft-record {none,new,all}`
- Terminal summary: per-test agent run metrics table (tokens, cost, tools, latency, fingerprint) appended to pytest output

#### CLI (`evalcraft`)
- `evalcraft capture <script>` — run a Python script under capture and save the cassette
- `evalcraft replay <cassette>` — replay a cassette and display metrics (`--verbose` shows all spans)
- `evalcraft diff <old> <new>` — compare two cassettes side-by-side (`--json` for machine-readable output)
- `evalcraft eval <cassette>` — run assertions with `--max-cost`, `--max-tokens`, `--max-latency`, `--tool` flags; exits 1 on failure (CI-friendly)
- `evalcraft info <cassette>` — inspect cassette metadata, metrics, tool sequence, and spans (`--json` for raw JSON)
- `evalcraft mock <cassette>` — generate ready-to-use `MockLLM` and `MockTool` Python fixtures from a recorded cassette

#### Project infrastructure
- MIT license
- Python 3.9–3.13 support
- Optional dependency groups: `[pytest]`, `[openai]`, `[anthropic]`, `[langchain]`, `[crewai]`, `[all]`, `[dev]`
- Hatchling build system
- Ruff linting, mypy strict type checking, pytest-asyncio for async tests
- GitHub Actions CI and PyPI publish workflows
- 260 tests

[0.1.0]: https://github.com/beyhangl/evalcraft/releases/tag/v0.1.0
