# Counterfactual Action Learning Implementation Plan

> Use superpowers:executing-plans inline. User authorized direct implementation and validation. No Git repository is available; freeze source snapshots and retain parent-model lineage.

**Goal:** Pursue complete-round hu>=90% and dealin<=25% by training on same-state action differences, while preserving all legal decisions and avoiding hidden inference information.

**Architecture:** Reuse the public86-dimensional RMS actor and two binary event critics in new schema `public-counterfactual-action-ac-v6`. Collect on-policy complete games; reservoir-sample up to2 eligible decisions per game, then simulate a rule-teacher action and one alternative from the identical state under the frozen stochastic policy. Train a clipped, importance-weighted policy gradient on the terminal event differences; retain ordinary on-policy event BCE for critics and update the two dual pressures from original games only.

**Spec/evidence:** v5 fresh200 games hu69.5%/dealin32%, control72%/28.5%,29 changed discards,27 in forced-lack cleanup. All20 changed games replay exactly. Single-action teacher interventions reduced dealin7 times and restored hu6 times, with correlated effects. Records in `diagnostics/20261113-goal90/proximal_changed_discards.json` are exposed diagnostic data, never future independent validation.

## Global constraints

- Immutable targets .90/.25; no hidden opponent hands or future wall in policy/critic features.
- Every non-win legal action remains eligible, including exchange, dingque, discard, peng/gang/guo. Available hu/zimo remains compulsory; single-allowed-action states need no actor gradient.
- Three unchanged rule opponents. Acceleration applies equally to every seat in offline workers. Wall-clock search budgets remain declared; faster arithmetic may change budget coverage, so mark a new execution/source profile.
- Original main games alone determine training hu/dealin/dual metrics. Branch games are training labels, not extra independent wins.
- Preserve all parent parameters, dual weights, exposed seeds and source ancestry; reset Adam, phase episodes and dual-update counts on explicit v5 conversion. Formal evaluation floor>=1001900 (unit API used1001800); train58400+, smoke59000+.
- Save worker errors and attempted seeds. No partial parameter/optimizer/dual commits after malformed/truncated branches or source drift.

## Statistical design

At a state with old probabilities p, rule action t and n allowed actions, sample j!=t from q_j=.5*p_j/(1-p_t)+.5/(n-1). This gives every alternative positive support and p_j/q_j bounded by2*(1-p_t). Use independent RNG streams for original policy, reservoir selection and alternative sampling. Restore the same future-policy RNG state for teacher and candidate rollouts, giving correct marginals with common random numbers.

For complete outcomes z_j,z_t, define delta=w_h*(hu_j-hu_t)-w_d*(dealin_j-dealin_t). The teacher action has zero delta. Actor expectation sum_a p_a*delta_a*grad(log p_a) equals the ordinary Q-policy gradient because the teacher baseline is action-independent, even when simulator hidden state stratifies the training outcomes. Estimate with p_j/q_j times delta_j. Reservoir sampling K from T eligible states uses T/K per sampled state and1/N main games. No ratio of terminal scores and no inference access to branch labels.

Across up to8 optimization epochs, old p/q/deltas and duals remain fixed. Optimize -old_p_j/q_j * min((new_p_j/old_p_j)*delta,clip(new_p_j/old_p_j,.8,1.2)*delta) times state/game weighting. Stop further epochs when mean exact old||new categorical KL>.02. This is early stopping, not a hard bound. Event heads keep ordinary whole-round binary BCE on original on-policy trajectories, averaged over states. If a dealin event already happened before a sampled state, both branch labels are1 and the dealin contrast is automatically0.

## Review focus

1. Proposal probabilities and reservoir multipliers must match actual sampling; teacher baseline must be independent of sampled alternative.
2. All branch rollouts must reach terminal and satisfy physical/ledger invariants, using public policy observations and no serialized hidden snapshots.
3. Opponent and actor engine aliases must both receive the exact offline shanten implementation, restored even on exceptions.
4. Frozen-reference clipping, sign, importance weights and mixed state/game weighting must have finite-difference and exact expectation tests.
5. Checkpoint/source/lineage/floor validation and late-failure rollback must survive invalid data and process failures.

## Task1: Exact offline acceleration

Create `training/fast_shanten.py` and `tests/test_fast_shanten.py`. Port the independently reviewed prototype without changing its math. Supply `offline_acceleration()` as a context manager patching cached shanten in both `engine.mj_engine` and `srv.decider.E`, with restoration on all exits; production files stay unchanged.

- [x] Observe red tests for random/crafted equivalence, both aliases using fast computation, and exception restoration.
- [x] Implement bounded suit and whole-hand caches plus context manager.
- [x] Run tests and benchmark complete-game action/outcome parity and runtime on exposed development seeds. Never infer whole-game speed from a single raw-function timing.

## Task2: Counterfactual gradient and model

Create `training/counterfactual_policy.py` and `tests/test_counterfactual_policy.py`.

Interfaces: public `distribution/choose`, `new_model(fp)`, `from_pretrained(valid_v5)`, `load_model(path,fp)`, `loss_and_gradients(model,batches)`, `update(model,batches,learning_rate=.003)`; each batch item carries original records and binary outcomes plus selected public records, teacher/candidate full outcome labels, proposal_probability and eligible_state_count. Public records have state/actions/teacher/allowed/prior/probs/value; no environment snapshots cross the worker boundary.

- [x] Write and observe failures for proposal/expectation identity, importance-weighted gradient finite differences, both clip signs, absorbing prior dealin contrast, untouched event labels, stale reference rejection, late failure atomicity, checkpoint conversion and win/public masks.
- [x] Implement fixed-reference actor contrast and original-trajectory event BCE, exact KL diagnostics and8-epoch atomic update. Preserve initial parent probability equivalence.
- [x] Independently review numerical/statistical correctness before main training.

## Task3: Branch generation, training and evaluation

Create `training/counterfactual_runner.py`, `tests/test_counterfactual_runner.py`.

Interfaces: `play_game(seed,model,seat,training=False,max_steps=2000,collect_branches=False,states_per_game=2)`, `train(...)`, `evaluate(...)`, own source fingerprint covering previous runner source plus all three new modules. CLI train accepts explicit v5 `--pretrained`; resume requires exact source. Evaluate uses fresh paired seats0/1 and original complete-game goal assessment.

- [x] Test source coverage, independent sampling streams, all-action positive support, uniform reservoir behavior, same future RNG for branches, complete branch invariants, public output boundary, and original-only metrics/dual updates.
- [x] Implement worker-local snapshots, finish original game then branch selected states. Validate outcomes and references before any update. Save checkpoints, attempted seeds, actual main and branch counts separately.
- [x] Run full suite, independent review and4-game parallel smoke; freeze source and manifest.
- [x] Train512 main games58400—58911 with up to2 sampled states/game, lr.003,batch16,workers4. Inspect fixed actions and branch contrasts, then100 fresh pairs1001900—1001999. Keep the goal active unless complete scope including real-room verification succeeds.
