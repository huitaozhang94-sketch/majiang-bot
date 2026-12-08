# SDD ledger — plan: docs/superpowers/plans/2026-11-17-open-source-mahjong-benchmark.md

Ruling: workspace has no Git repository; use immutable Python source snapshot plus SHA256 manifest, no worktree or commit — user authorized direct testing, live files must stay untouched.

Two independent pinned-source adapters delegated; root owns snapshot, harness and statistics. No production integration is authorized by benchmark evidence yet.

Ruling: latest srv/room_rules.py binds observed room178644 to clear16. Use clear16 as primary, clear8 sensitivity, before any score data. Bind the same public room identifier only when the observed options fingerprint matches. Local baseline has wall-clock search deadlines; record and cache the first decision per identical public observation rather than claim hardware-independent reproducibility.

Task 1: complete — baseline source SHA256 96d8ba97670ca55826adaa479a1fc497bfd27aa4cdd7245f58717b9fc1af5ddd, 7 harness contracts.
Task 2: complete — 17 Ebony + 11 Compromise contracts; full 35 tests passed in 16.619 seconds. Reviewer checked actual upstream functions/history semantics. Fixed bounded transport, whole-game supervisor and robbed added-kong history before heldout.
Task 3: running — smoke 6/6 complete, config fixed 16 independent seeds4210000..4210015, both clear16 and clear8, 288 complete-game tasks (256 candidate +32 controls). Frozen runtime manifest captures source before execution. Benchmark uses a fresh child process per game and a persistent Node worker within each Compromise game; cache retains first baseline decision per public observation.

Ruling: use room178644 binding only for clear16 primary; clear8 sensitivity deliberately omits the binding so baseline ordinary scoring applies. No adapter heuristics changed after heldout start.

Correction before valid evaluation: reviewer executable assertion caught original BloodBattleEnv partial room_options did not activate native clear16 binding. Stopped first run; final quarantined file has9 records (one last result arrived during stop), config/results/runtime under invalid-room-binding/ excluded from all profit metrics. No remaining test subprocesses. N16 retained; fresh4220000..4220015 preregistered. Use frozen NetBloodBattleEnv/NetRulesConfig, native-net-v4, which already provides full public options and KaXin/calltransfer settlement. Added RED→GREEN binding contract (16->16,8->None) and per-game effective clear recording. Corrected smoke6/6 complete; reviewer independently exercised96 Net-environment adapter decisions with invariants. Candidate algorithms unchanged.

Valid Task3 run started with corrected config; baseline source fingerprint unchanged. Call-transfer per_winner remains an explicit scenario, not fully certified live-room payout behavior.

Ruling: fail fast on Ebony after four recorded 10-second decision-gate violations in its first16 attempted games. Its score/CI are invalid; additional score games cannot make it pass this mandatory latency gate. Stopped original scheduler, retained all33 valid records; append explicit skipped dispositions for unrun Ebony cells. Continue every fixed Compromise/control seed/seat/rule cell unchanged using resume_compromise.py; no score-based sample selection or heuristic tuning. This avoids spending most experiment time on a candidate already rejected for runtime. All prior failures remain in heldout.jsonl and summary.

Task3: complete — Compromise128/128 + controls32/32 complete, Ebony12/16 complete with4 failures;112 explicit skips. Comp primary64 games mean delta -1.125, seed-cluster95% CI[-2.390625,+.109375]; clear8 same outcomes in all64 matched cells. Both rule fingerprints/bindings differ correctly; sample does not demonstrate sensitivity to multiplier.
Task4: verification — fresh full36-test suite passes20.128s; build_report recomputes summary from all288 unique dispositions, verifies every finished ledger and source snapshots; independent final review pending. No live deployment.

Task4: complete — independent reviewer recomputed raw score means/clusterCI without B.evaluate, checked288 exact identities, exclusion of9 invalid rows, all ledgers/source hashes and16/8 binding. No remaining Critical/Important findings. RESULTS.md and verification.json regenerated after narrative corrections; review_status.json saved. Decision: learn components/offline adapters only; no real-time integration or EXE change.
