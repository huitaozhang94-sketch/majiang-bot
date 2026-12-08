# Two-draw continuation search implementation plan

Goal: finish the pending ordinary-hand forward evaluation, with an explicit public-information probability model and verifiable policy guardrails.

Architecture: standalone pure two-own-draw expectimax evaluator, all legal first draws and ready-making follow-up discards; current legal-action, hu, forced-suit, kong and special-route controls stay authoritative. This is a single-player approximation, not four-player win probability. User has explicitly authorized direct implementation/update without approval.

Design: retain Python/stdlib and existing hand engine. Prefer a bounded exact two-draw model over incomplete longer-window branching or unverified third-party RL. Compute probability and fan-weighted value for the same continuation (maximize probability then fan); no returning discarded copies to inventory. Include all nonwinning probability mass. First draw can be an immediate win; future draws use reduced inventory. If fewer than two future own draws remain, use the smaller window. Unknown wall count does not receive a guessed probability.

Policy: evaluate all current same-shanten ordinary one-away candidates on equal terms. Replace the old partial tie-break. Initially retain original score unless another candidate strictly improves modeled hu chance without reducing model fan value or live improvement outs, and without increasing either individual risk or aggregate loss pressure. Preserve special/pair/flush intent and existing ready-hand/flush comparison policies. Every candidate comparison and whether it changed selection is recorded. An expired or malformed group cannot affect any action.

Tasks:
- [x] Add independent small-pool exhaustive tests: without replacement, missed first draw, legal dingque, seven pairs/four-of-a-kind, open melds, deadlines, input immutability and order invariance.
- [x] Implement `srv/continuation_search.py::evaluate_discards` and pure dominance selection; cache only local immutable search results.
- [x] Integrate complete ordinary one-away evaluation in decider and expose assumption-labelled selected/alternative explanation, preserving hard hu priority.
- [x] Save before/after decisions on frozen actual records; inspect every action change, equal-input probabilities, legality, latency and deadline fallback. Run project tests.
- [x] Add online tagged checks, back up production source, verify game idle before restarting decision service, verify live revision/actual response. Write completion evidence without a win-rate claim.

Review focus: candidate order bias; current discard remaining public; hidden opponent fields not consulted; bogus chance with unknown/empty wall; future action chosen before knowing the second draw; incomplete group accidentally influencing ranking; UI truncation; learned-risk claims unsupported.

Execution ledger: no Git repository exists, so source backups substitute for commits/worktrees. 191 tests +32 subtests pass; fresh independent review found no blocking issue, 18 focused tests pass. 1596 actual requests replayed without legality/input/probability errors. Frozen before/after comparison covers 244 discards, 42 complete search groups, 1 changed action (removal of old partial tie-break; lower risk with equal outs, slightly lower modeled two-draw chance). No historical group triggered the strict Pareto override; this is not a claimed win-rate gain. Single fresh-process replay includes mixed cache conditions; no separately controlled cold/warm latency claim. Live revision 365b2076e0007cbd, 26 HTTP checks and journal matches passed. Evidence: diagnostics/20261113-two-draw/完成说明.md.
