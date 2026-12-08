# Proximal Candidate Learning Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans inline. The user authorized direct implementation and updates without another approval round. No Git repository is available; preserve frozen source snapshots instead of commits.

**Goal:** Improve complete-round hu>=90% and dealin<=25% by reusing each expensive training batch through a clipped policy-ratio objective, without weakening opponents or relabeling unchanged behavior as learning.

**Architecture:** Keep v4 public encoders, normalized actor, fixed public priors, legal-win mask and binary event critics. A new v5 policy performs up to8 full-batch Adam epochs with frozen old probabilities, event advantages and duals. The existing complete-game coordinator commits the new model and then updates dual pressures once per accepted batch.

**Tech Stack:** Python3.12, NumPy, existing simulator; no new runtime dependency.

**Spec:** Evidence and method rationale in `diagnostics/20261113-goal90/四川麻将强化学习仓库再核查.md` and completed v4 report. V4 changed0/3000 fresh decisions; hu73.5%/dealin32%, identical control. Geometry was repaired but strength was not. This is a new experiment, not a promise PPO achieves the goal.

## Global Constraints

- Immutable whole-round targets .90/.25; event labels remain binary, value critics retain fixed BCE targets.
- Only public features in actor/critics; all legal actions represented, available hu/zimo must be accepted.
- Three unchanged live-rule opponents; max2000 environment steps; complete physical/ledger assertions.
- V5 schema `public-candidate-proximal-ac-v5`, actor core `rms_centered_v1`,86 action dimensions.
- Conversion accepts validated v4 only, preserves all parameters/duals/seed exposure and ancestor sources, resets Adam and phase/dual-update counts. Initial deterministic behavior must match parent exactly.
- Evaluation floor>=1001700; training seeds57700+, smoke58300+. No production activation from simulator results alone.

## Review Focus

- Positive/negative advantages require opposite clipping branches; bad changes must remain penalized.
- Old action probabilities, event baselines and constraints must stay frozen across all8 epochs.
- Masked actions must not enter a chosen ratio or a logarithm at zero probability.
- A late optimizer failure must not partially mutate the caller's model, optimizer or pressures.
- Loading/conversion/resume must reject incompatible schema, source, optimizer, clipping config or exposed seeds.

## Task1: Clipped multi-epoch policy

Files: create `training/proximal_policy.py`, `tests/test_proximal_policy.py`.

Interfaces: `new_model(rules_fingerprint,seed=1729,hidden=32)`, `from_pretrained(valid_v4)`, `load_model(path,rules_fingerprint)`, existing public `distribution/choose`, `loss_and_gradients(model,episodes) -> (loss,gradients,diagnostics)`, `update(model,episodes,learning_rate=.003) -> max_gradient_norm`.

- [x] Write and run failing tests for both clipping signs, bad-change derivatives, all actor/value gradients, first-epoch equivalence to v4, multi-epoch reuse with frozen records, exact categorical KL stopping, rollback on a later failure, legal wins, public-only inputs and checkpoint/conversion provenance.
- [x] Implement loss `-min(r*A,clip(r,1-.2,1+.2)*A)`, r=new chosen probability/old chosen probability; advantage uses OLD two-event values and OLD dual weights. Preserve actor per-game sum and critic per-state mean weighting.
- [x] Reuse existing forward and Adam; compute normalized/centered actor backward. Value loss is stable half-sum BCE per state. Perform all work on a copy, stop after an epoch exceeds mean exact old-to-new categorical KL .02; this is early stopping, not a hard KL guarantee. Report actual epochs/clip fraction/KL. Commit only after all operations validate.
- [x] At update entry verify every record comes from the current frozen policy/critics/duals. Later epochs deliberately allow new probabilities to differ. Return all-masked/invalid actions as errors before mutation.
- [x] Run targeted tests and independently review numeric derivatives and clipping.

## Task2: Complete-game routing and frozen experiment

Files: modify `training/constraint_runner.py`; create `tests/test_proximal_runner.py`.

- [x] Write and observe failing tests for v5 full public game, explicit v4 pretraining, failed-game seed preservation, schema dispatch and resume isolation.
- [x] Add `--proximal` conversion/new/resume routing and source hash coverage; keep default v2/v3/v4 behavior unchanged. Report v5 candidate kind. Persist schema, optimization config and actual per-batch epoch diagnostics.
- [x] Run full suite, independent review,4-game parallel smoke. Freeze source and save manifest.
- [x] Train512 complete games57700—58211, lr .003, batch16,workers4; compare actual fixed decisions, then fresh100pairs1001700—1001799. Keep full goal active until properly verified including real-room scope.
