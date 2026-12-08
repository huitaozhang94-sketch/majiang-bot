# Flush opportunity and ready-hand risk repair

User explicitly authorized fixing the observed game and comparing the earlier period. Continue autonomously; the design below records engineering choices, not claimed user-selected parameters. Follow systematic debugging, TDD and independent review. No git repository is present; preserve file backups instead of commits.

## Design

The confirmed defects are exclusion of a promising one-shanten flush before value comparison, multiplication of defense weight by 0.3 whenever ready, and pre-discard plans displayed after contradictory actions. Preserve phase/legality protections. Audit the user's wait concerns separately against actual state transitions.

Alternatives considered: a larger fixed flush bonus cannot reach excluded candidates; unrestricted shanten regression previously broke efficient hands; full four-player RL requires unavailable validated rules and data. Use a small, explicit public-information comparison, without presenting it as a calibrated win probability or monetary expected value.

Create `srv/strategy_value.py` for finite-window ready value, one-draw flush continuations and per-opponent loss pressure. Enumerate all nine main-suit draws for a candidate with one remaining off-suit tile, real melds and legal live waits. Known discarded tiles stay unavailable; hypothetical draws consume one copy; omitted outcomes retain their denominator mass and zero value. Compare the same 3- and 4-own-draw windows against every ready baseline, using hypergeometric hit probability and actual completed-hand fan. Require a documented 10% relative attack margin in both windows; never relax shanten outside this narrow audited case. Skip late (<18 tiles), high threat (>=0.7), insufficient draw horizon or timeout. Missing main-suit availability cannot manufacture progress. Report opponents' declared lack as evidence without treating it as a measured extra probability.

For actual ready candidates under threat >=0.35, compare four-draw attack value minus additive per-opponent relative loss pressure, with flush severity 1+3*main_conf only for supported matching suits. The pressure is explicitly an uncalibrated conservative score, not summed probability or actual payout; no rule claim about multiple winners is needed. Do not use hidden final hands or the known result. Keep original same-shanten selection elsewhere and keep legal hu mandatory.

`route.plan_after_discard` rebuilds plans from the actual remaining hand and validated waits, including a selected flush goal or defensive retreat. No stale target/milestone labels or claims of absolute river safety.

## Tasks

- [x] Add failing real-state and counterexample tests: actual flush case, late/high-threat/dead-wait/timeout rejection, copy conservation, probability denominator, safe versus high-value ready hands, 5条/2条 threat case and disappearance of the suspected-flush signal.
- [x] Implement pure value helpers and integrate attack comparison and loss pressure with candidate explanations and bounded work.
- [x] Rebuild post-discard route output and forced-lack route output with isolated tests.
- [x] Complete independent wait audit; no demonstrated wait blocker, retain legality protections.
- [x] Validate 132 tests, 21 engine selftests, 1425 archived requests and cold runtime; independent review passed.
- [x] Hash the new modules, load while idle, verify 22 tagged live responses and matching journals; document comparison and limitations.
- [x] Additional 01:23 real case: equally flexible one-shanten continuations for both sides; separate pure-flush and full policy values, retain values for non-admitted candidates.
- [x] Add native AI explanation below the original suggestion, test archived transport/widget bridge, preserve executable backup, install and verify native startup plus read-only replay layout through CUA.

## Limits

Three/four draws, a 10% margin and the pressure weights are explicit conservative heuristics. They are not learned from these logs, and passing these cases proves neither optimal play nor a win-rate increase. The first-draw flush branch is a limited policy approximation; no actual future draws are used. Earlier logs lack revision identities and some final settlements, so no unsupported rollback or causal version-strength claim.
