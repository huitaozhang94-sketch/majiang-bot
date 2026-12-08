# Ebony offline discard adapter audit

Frozen upstream: [ebony72/Mahjong at 2d46ffa0ba84f486c336935d8f3e105f4e39e5a2](https://github.com/ebony72/Mahjong/tree/2d46ffa0ba84f486c336935d8f3e105f4e39e5a2).
License: MIT, Copyright (c) 2022 Sanjiang Li; complete notice retained at `.vendor/ebony/source/license.md`.
Pinned source and SHA-256/byte counts/canonical raw URLs: `.vendor/ebony/source_manifest.json`.
Main strategy SHA-256: `ddb00bba5dad82cfc538856d067f9027b0a4db796dde5d498c8d5c4a67be25f4`.
All nine files were retrieved through the public GitHub connector using this exact commit. Original UTF-8 bytes, including the CRLF endings of hutype/xzscore, are retained. No package installation or live-game integration occurred.

## Execution audit and transformations

Audited imports, dynamic execution, file/network/process access before execution. The vendored files import only their own helpers and copy, plus optional time/Card utilities and dealer random. The only file writer in this source subset is xzutils.save_state, unused by discard selection. No eval, subprocess, network client, socket, pickle, or model/weight loading appears in this subset. Main/example blocks are not executed.

`ebony_adapter.py` verifies every pinned file hash before compiling any source, then makes these AST transformations entirely in memory:

1. Remove all upstream `if __name__ == '__main__'` blocks.
2. Remove xzutils.save_state, init_deck, cards2list, tile2card and its time/Card imports. No file writer or optional card-class dependency enters the runtime.
3. Keep only MahjongDealer.n_hu, extract_player_history, proceed_color_distribution and guess_color_distribution. Its constructor, shuffle/deck/draw operations and random import are excluded. A public-only instance is populated by the adapter.
4. Rewrite vendor imports into `_offline_ebony_2d46ffa0.*`, preloading only the reviewed modules; vendor paths are never added to sys.path. Only copy.deepcopy remains a normal imported helper. An import/capability AST check fails closed for anything outside the reviewed list.
5. Compile and execute those verified transformed ASTs using the trusted local loader. This loader execution is not an upstream exec/eval feature. No original source files are rewritten.

The main discard algorithm and all deficiency/hand-scoring calculations are unchanged. Upstream hyval's bounded 400,000-entry cache is preserved. The thin public player proxy reproduces xzplayer.kgbase, get_dominant_color and get_pure_color_index; kgbase additionally rejects negative unknown-copy counts. Relevant audited xzplayer source already exists at `research/vendor-reviews/ebony72-Mahjong/xzplayer.py.txt` (SHA-256 `b4fa2d725a4a259dd390889a3cf2ae7356a846705c9edfd876ed2a18dfbe231d`).

## Public information contract

`EbonyCandidate().choose(observation, legal_actions, seed=0)` returns one legal discard. It returns None outside discard decisions, when the actor already won, or if there are no legal discards. The parent calls it only if its baseline already selected a discard; all hu/zimo/kong/peng/exchange/dingque decisions stay with that baseline. Illegal upstream output raises an explicit error, never a silent replacement. Complete ordered `observation['public_history']` and public state.dealer_index are required. This run supports observed dealer14 profiles; generic all13-before-draw initialization is intentionally outside its contract.

Only own hand, all public melds, physical river, public lack suits, winner seats, remaining wall count and public action history enter the upstream view. Opponent hand arrays are always empty. Upstream computes an unused GPhi from those empty arrays; Oracle is forced False on every choice, so GPhi never enters selection. Unknown state fields (including hands, wall and opponent_hands) are ignored. Inputs are copied and not mutated. The seed parameter is accepted but unused: upstream discard tie behavior is deterministic and the adapter does not touch global random state.

Seat IDs rotate around public dealer_index so upstream's initial seat0=14, other seats=13 prior remains correct. All subsequent Phi inference uses the unchanged upstream dealer methods, rather than a new suit heuristic. Initial suit priors remain the upstream model assumptions; exchange-three and the local room rules have not been re-trained or calibrated.

Public_history consists only of chronological public event dictionaries with integer tile IDs 0..26:

- draw: player only, no concealed drawn tile;
- discard: player, tile; use the explicit discard event once, not its duplicate action record;
- gang: player, tile, kind ming/an/bu;
- action for peng: player, action {type: peng, tile};
- action for an added-kong offer: player, action {type: gang, kind: bu, tile};
- hu: winner, from, zimo. No concealed winning tile is supplied.

For hu/zimo, an internal non-lack sentinel satisfies upstream's preliminary last_card[0] access; its win branch depends only on daque suit and ignores tile identity. The sentinel neither enters table/piles/KB nor claims a real visible tile. Robbed added-kong winners map to robkong. The source's jiakong is recorded at offer time, exactly as upstream xzplayer.jiakong does; a later successful gang bu record is suppressed. Cancellation in upstream intentionally has no compensating history record. Thus robbed multi-ron removes one source tile total, not one per winner. An unresolved offer at a later draw fails clearly.

KB subtracts own concealed hand, all four seats' melds and state.river. It never subtracts state.discards, which includes historical tiles later claimed into melds. A physical winning discard or robbed added-kong tile remains in the river exactly once. Winning players cannot act; n_hu changes the remaining-player denominator. Their public piles remain counted, and their inferred frozen concealed Phi remains included, preserving upstream behavior because those hidden physical tiles are still outside the wall. No real winning hand becomes visible.

## Verification and runtime evidence

Tests were written before implementation: the initial contract suite failed because the adapter did not exist. The added successful/robbed-kong tests likewise failed before history support was added. Final command:

```
python -m unittest discover -s diagnostics/20261117-open-source-benchmark -p test_ebony_adapter.py -v
```

Result: 17 tests passed in 10.506 s (CPython 3.12.10 on this machine). Cases cover legal forced/normal discards; all non-discard stages; zero through four exposed melds in 15 seeded public states; physical river versus claimed history; frozen winners; deterministic ties across action ordering and seeds; input/global RNG preservation; hidden extras independence; forced Oracle=False; exact public-history inference and dealer-seat rotation; three kong forms; robbed added-kong multi-ron; successful offer deduplication; missing history; rejected private exchange payloads; and explicit illegal-result failure.

Small five-repeat microbenchmark, not a general latency claim: constructor/hash/AST setup 190.411 ms; forced lack 0.057–0.144 ms; six-pairs special case 0.105–0.137 ms; one mixed hand 201.098 ms cold then 2.577–5.159 ms with upstream cache warm. The varied-state suite has taken 10–17 s, so expensive unseen hands and cache memory need measurement in the parent benchmark. No speed or strength conclusion follows from these contract tests.

## Scope limits

This is an offline adapted discard candidate, not a reproduction or evaluation of Ebony's complete game policy. Local settlement/fan definitions, exchange-three, win-decline, kong and defensive decisions can differ. The local environment and score functions are not modified or imported by the unit tests. No changes were made to srv, engine, training, live services or EXE files. Benchmark comparative strength, uncertainty and integration value must be established by the parent's frozen matched-seed run.
