# Compromise teacher: offline discard adapter audit

Date: 2026-11-17. Source: [compromise729/Mahjong-AI](https://github.com/compromise729/Mahjong-AI/tree/e5621cde2d85b9c22f0fa00801f78a649800c22b), pinned commit `e5621cde2d85b9c22f0fa00801f78a649800c22b`. Entry point is the actual `analyzeDecision` function in `ui/src/game/decision/agent.js`; reported upstream version is `hybrid-analysis-1.1`. No live engine, server, training module, EXE, model weights, or baseline policy was changed by this adapter work.

## Source provenance and execution review

Fetched 18 UTF-8 files, 63,065 bytes, through the connected GitHub `github_fetch` tool using commit-pinned `raw.githubusercontent.com` URLs. `.vendor/compromise/source_manifest.json` records each URL, byte count, and SHA-256. All 18 saved files were compared byte-for-byte with the original connector response; all matched, including LF line endings. The unchanged MIT license, copyright (c) 2026 Shi Huayang, is retained in `.vendor/compromise/LICENSE`.

The runtime subset consists of the teacher, its decision modules, state, responses, tile definitions, hand shape/value/context modules, and their complete relative import graph. `training/sim/policies.mjs` is retained only as a reference for the upstream teacher configuration and visible-state mapping; it is never imported (its simulator `engine.mjs` is intentionally not vendored). The local `package.json` only selects ES modules and has no dependencies or scripts. Nothing is installed with npm.

Before execution, reviewed source contents, imports, known-count handling, sampling, risk, scoring, and action validation. Runtime imports are relative audited source files. No runtime source uses networking, filesystem APIs, shell/process APIs, dynamic imports, `eval`, `Function`, persistent storage, or timers. Static import/sensitive-token scan also found no issues or missing runtime imports. Top-level source operations initialize constants, maps, and definitions. There are no fetched binaries or weights and no pickle, torch, joblib, Java, or other untrusted object deserialization. The only wrapper I/O is local Python/Node JSONL stdin/stdout. JSON is parsed as data.

## Exact benchmark scope

`CompromiseCandidate.choose(observation, legal_actions, seed=0)` returns a legal local `{'type':'discard','tile':0..26}` or `None` when there are no applicable discards. The harness should call it only after its frozen baseline selected discard; baseline owns exchange, dingque, hu, peng, gang, and pass decisions. The persistent Node process amortizes startup; `.close()` or the context manager terminates it. Local daemon reader/writer threads and queues bound both blocked pipe writes and missing replies to at most a 10-second response timeout. A timed-out worker is terminated/killed with bounded cleanup, and a runtime error is raised; the teacher's generous internal deterministic computation budget cannot hang the harness indefinitely.

Teacher configuration follows upstream training policy: `samples=32`, `searchDepth=0`, deterministic seed converted to uint32, `timeBudgetMs=1e9`. The worker selects the first ranked teacher discard intersecting the supplied local legal discards. It requires upstream status `ready` and exactly 32 sampled worlds. Invalid input, inconsistent inventory, failed teacher output, or an illegal output raises an error. No silent baseline/min-shanten fallback is present. `last_result` records real teacher method, version, budget, elapsed time, limitations, and ranked discard efficiency/risk/score evidence.

One rule override sets `mandatoryLastFourHu=false` in teacher enumeration, since room-specific win handling belongs to the frozen baseline and this adapter is only evaluating discards. This prevents upstream's forced-win restriction from deleting the requested discard candidates. It does not replace baseline win decisions.

This is a measured teacher configuration, not the upstream browser default (`samples=256`, `searchDepth=2`, time budget 2,800 ms) and not a learned policy. Source heuristic ranking combines exact structural distance, unseen effective tiles, hand route/value bonuses, sampled hidden-hand danger, and public danger features. At depth zero it runs no lookahead. Upstream explicitly says its heuristic score is not expected net score and its danger index is not calibrated deal-in probability. Its inventory-constrained uniform hidden-hand prior does not model actual opponent strategy.

## Public-state mapping

- Local numeric suits are 万/筒/条; upstream strings are `wan`/`tong`/`tiao`. Upstream's tile-array order is 万/条/筒, so explicit conversion is required in both directions.
- Relative seats are self/right/top/left from `(absolute_seat - my_index) % 4`, with dealer, dingque, winner status, and event sources transformed consistently.
- Own concealed hand is copied. Opponent `hand` fields are never supplied, even if accidentally included in the input. Opponent draw tile identities are always removed from events. Every adapter method takes observations, not an environment object or its hidden hands/wall.
- Pung, open kong, added kong, and concealed kong kinds map independently; available public event history reconstructs exposed meld sources. Quad kinds must be explicit rather than guessed. Post-peng state uses `pendingDiscard=true` with `hasDrawn=false`.
- `observation['public_rivers']` is the exact four-seat physical discard list, provided by the harness from already-public river data. It is checked against the observation's flattened `state['river']`. History `state['discards']` is not counted again: claimed pung/open-kong tiles belong to melds and must be absent from physical rivers. Ron, including multi-ron, retains one source-river tile. Robbed added-kong tiles similarly occur once. An alternate complete public-history replay is supported; insufficient history with claimed/robbed tiles raises rather than guessing source attribution.
- Prior winners leave danger calculations. The local public contract does not reveal an opponent's self-draw winning tile, while their physical concealed hand retains a 14th tile. The adapter keeps that unknown tile in the won player's inferred concealed inventory (`hasDrawn=true`) without inventing/revealing a tile. Discard winners retain 13-equivalent concealed tiles. This preserves full 108-tile inventory and 32-world sampling after either win type.
- Dealer index defaults to 0 only for older observations without a dealer field; the primary observed-friend environment supplies it explicitly. No hidden deal information is inferred from this default.
- Passed-win money thresholds and room-specific scoring are not translated into upstream certification rules. Baseline owns win acceptance. Upstream hand-value bonuses (including its 512 cap and compound hands) differ from the shared environment's room hypothesis (including cap32 and Qingdui8/16). The discard experiment tests this upstream teacher as written; it does not certify scoring compatibility or demonstrate the unavailable trained policy.

## Verification evidence

Tests were written before implementation; the first run failed because the adapter module did not exist. Final command from repository root:

```powershell
python diagnostics/20261117-open-source-benchmark/test_compromise_adapter.py
```

Result: **11 tests passed in 2.908 seconds**. Coverage includes explicit suit/relative-seat conversion, public-only/no mutation, opponent draw redaction, claimed physical rivers, multi-ron, robbed added kong, meld kinds/sources, post-peng phase, unknown self-draw winner inventory, non-discard applicability, persistent process, repeat-seed deterministic real-teacher ranking, 32 actual samples/depth0, and hard failure on invalid inventory. One integration test exercises 24 real-teacher discards against the observed-friend16 environment with legality and physical/ledger invariants checked on every transition. After independent review requested a bounded worker timeout, a nonresponding real-process test was also written RED, then GREEN: a child sleeps for 60 seconds without reading stdin, the request exceeds pipe capacity, and a 0.15-second configured timeout raises, kills the child, and finishes under 3 seconds. No teacher heuristics changed during this transport repair.

Additional independent stress used the harness's exact sanitized public-history contract and explicit public rivers, the observed-friend16 environment, dealer `seed % 4`, seeds **2, 17, 31**, and the real teacher at every discard by every seat. All three games reached terminal; **162 real-teacher calls** completed with zero inventory, legality, or simulator invariant failures. This stress run verifies adapter mechanics, not comparative strength; opening/meld choices were simple legal choices for exercising transitions.

Measured on the current machine with Node **v20.11.0**, one persistent worker across the three stress games: total **4.517 s**, cold first call **838.343 ms**, median end-to-end call **16.073 ms**, p95 **48.482 ms**, maximum **838.343 ms**; median upstream compute report **14.2195 ms**. Timings are local observations and include no live-room interaction. Cache reuse and hand structure affect latency. Comparative score/win/deal-in evidence must come from the parent frozen-baseline benchmark, not these self-play smoke scores.

Example import (the benchmark directory has a hyphen, so add it to the Python module path):

```python
sys.path.insert(0, str(Path('diagnostics/20261117-open-source-benchmark').resolve()))
from compromise_adapter import CompromiseCandidate
with CompromiseCandidate() as candidate:
    action = candidate.choose(public_observation, legal_actions, seed=123)
```
