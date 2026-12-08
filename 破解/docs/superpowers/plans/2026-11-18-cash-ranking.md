# Cash-cost action ranking implementation plan

> **For agentic workers:** Use superpowers:executing-plans inline; no delegation is authorized for this task. Steps use checkbox syntax.

**Goal:** Improve evening-room full-game net above 100 per 29 games, measured on a fresh complete 128-game paired cohort; this experiment tests a different training objective toward that unchanged goal.

**Architecture:** Keep the exact installed policy as the action anchor and continuation actor. Reuse the declared 64 training / 16 calibration hands collected under that actor. Fit cash-cost-weighted pairwise action rankings instead of squared return predictions. Ranking outputs are logits, never points or win probabilities.

**Tech Stack:** Python, NumPy, existing complete-terminal collector and whole-hand folds.

**Spec:** `diagnostics/20261118-incumbent-ranking/research-recipe.json`

## Global constraints

- Preserve all prior frozen models, sources, cohorts and failed results.
- Reused data is explicitly reused, not fresh independent evidence.
- Whole-hand training-only 4-fold selection; calibration is diagnostic only.
- Regularization candidates 3, 30, 300; include unchanged incumbent with selection score zero, prefer it on ties.
- Complete legal pools, matched three-world terminal cash and exact installed model SHA are mandatory.
- No installation without full-game improvement, audited native parity and existing release checks. Goal remains complete128 normalized29 net strictly above100.

## Review focus

- One large loss must outweigh multiple small wins when aggregate cash favors retaining the incumbent.
- Ordered matched-world cash, pool completeness and policy binding must be validated before fitting.
- Zero costs / ties retain the installed policy, including where it differs from Native1.
- Ranking outputs cannot be accepted by cash-regression loaders or described as cash estimates.
- Training and validation membership, source hashes and optimizer convergence must be auditable.

## Task 1: Cost-weighted ranker

- [x] Write and run failing tests in `tests/test_incumbent_cash_ranking.py`.
- [x] Implement `training/incumbent_cash_ranking.py`: validated pairs, regularized convex logistic loss, deterministic Newton/backtracking, model binding, prediction and own-turn policy.
- [x] Verify tests, numerical derivatives, nonmutation and policy boundaries.

## Task 2: Source-bound fitting

- [x] Test train-only selection including retained incumbent and rank score summaries.
- [x] Implement `diagnostics/20261118-incumbent-ranking/fit_ranking.py`, reusing immutable input replay and whole-hand fold helpers with explicit new model/scoring functions.
- [x] Freeze source/protocol before fitting. Refit every fold/final model independently and recompute all OOF/calibration outputs.
- [x] Inspect actual OOF cash choices, calibration diagnostics, failure concentration and optimizer convergence. Do not call these whole-game profit.

## Task 3: Full-game decision

- [ ] If a learned candidate wins training-only selection, freeze the evaluator and reserve distinct dev32/held128 seeds before generation.
- [ ] Run full-game paired evaluation, replay all ledgers/decisions and publish both successes and failures.
- [ ] If profitable, verify positive native action paths and package/install during idle; preserve manual takeover and human Hu confirmation.
- [ ] Keep goal active until the complete requirement is actually satisfied.

No Git repository is present; preserve immutable manifests instead of fabricating commits.

## Execution evidence

- Ranking fitting source: `56b863d950244b8565f9392dbb2b515910037e1e139afdc7d379d3cb270b2e0b`.
- Complete80 reused hands and3993 terminal branches replayed;15 fold/final models independently refitted.
- OOF root cash deltas: l2-3 −1.1605903, l2-30 −1.1289063, l2-300 −1.2698785. Retained incumbent selected; no new full-game cohort was generated for this failed candidate.
- Three-wall diagnostic: training-root hindsight best mean+5.2248264 versus two-slot selection tested on the third slot −0.4396701; neither is a whole-game profit.
- Follow-up: registered first8 training roots with32 matched wall slots each. Original import failure and first-wall exposure preserved in `variance-probe/exposure-correction.json`; repaired source `bdceaa2099c661598ccbcf41f5c91eef8144e925ffeadd2f381a66ce4faeae88` reuses exactly the original reservation.
- Installed policy and manual-control executable hashes verified unchanged. Goal remains active.
