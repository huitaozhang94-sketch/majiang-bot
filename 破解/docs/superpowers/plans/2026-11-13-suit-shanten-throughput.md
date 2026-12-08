# Exact Suit Shanten Throughput Prototype

> Use superpowers:executing-plans inline. This is an isolated prototype during frozen v5 training; user authorized direct fixes and validation. Do not alter active training source or counters.

**Goal:** Enable enough complete-game training to pursue hu90%/dealin25%, preserving exact shanten values and existing opponents.

**Evidence:** One exposed-seed73-step profiled game took11.56s with profiling overhead. Teacher decisions used11.31s; xiangting9.47s and recursive _best_score8.79s/2.9million calls. This is one instrumented sample, not ordinary throughput or a strength result. Profile artifact is `diagnostics/20261113-goal90/proximal_game_profile.pstats`.

**Design:** Keep prototype outside hashed engine/training/srv paths. Cache per-suit (melds, head)->max taatsu frontiers and combine across three numbered suits and honors. For a fixed meld/head count, fewer taatsu may always be left unused, so the maximum is sufficient; globally cap melds+taatsu at4-open_melds and heads at1. Preserve quad-aware seven-pairs minimum for13/14 closed hands and existing normal score semantics. Test honors too, although current blood-battle training uses27 numbered tile types.

Files: `diagnostics/20261113-goal90/suit_shanten_prototype.py`, `tests/test_suit_shanten_prototype.py`.

- [x] Observe missing-prototype failures for crafted complete/partial/open/honor/quad hands and seeded legal hands.
- [x] Implement group recursion/frontier merging without changing production code or the running source hash.
- [x] Compare against the authoritative existing engine on seeded legal13/14-equivalent hands, suit permutations, dense ambiguous hands and neighboring draw/discard states. Benchmark with cold/warm caches and fixed datasets, report both exactness and speed.
- [x] Independently review correctness and expand equivalence before considering integration. A prototype speedup does not prove better play; later integration must preserve source provenance and rerun complete-game/behavior checks. Do not edit the frozen v5 source until training and its formal evaluation are terminal.
