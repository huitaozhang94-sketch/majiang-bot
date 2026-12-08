# Teacher-free net-profit PPO Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans inline, followed by one independent review. User has authorized direct implementation and training; no repeated approval.

**Goal:** Train the existing standalone student on complete financial outcomes, then test its deterministic policy. Final independent net/29>200 and same-source firing nonincrease remain unproved until separately evaluated.

**Architecture:** Frozen public879/action121 encoder and pretrained64-hidden actor. Add a public-state linear critic with three future heads (net/32, first-Hu, first-fire), no teacher prior or hidden input. Three opponents retain the audited native cold4/fresh-waits policy. Teacher-free hero samples its own full legal menu, Hu/Guo included.

**Tech Stack:** Existing Python3.12/NumPy only. Sidecars in diagnostics/20261115-public-student/. Production52 and UI untouched.

**Spec:** docs/superpowers/specs/2026-11-15-net200-current-goal.md. The preceding eight smoke games establish legality/throughput, not profit: four hero games at two correlated exposed sources produced +2 vs native+14.

## Fixed experiment before new source use

- Initial actor SHA45f4cff097cd36387ae909fa373201931e7fc1ed97c5abca9ce2d23b6168ab79. Preserve original model/features byte-for-byte.
- Eight updates, each16 distinct sources5354000..5354127 allocated consecutively16/update, each scenario0/3 (Qingdui8/16, cap32, passed-none); total256 complete training games. This is TRAIN, not validation. Source IDs were not reserved by an earlier experiment. All relative seats balanced per update: dealer=source%4, hero=(dealer+(local_source_index//4)%4)%4.
- Frozen actor/critic for all32 episodes of one update. Separate sampling RNG random.Random(71900000+source*8+scenario); source never in actor/critic input. All trajectories and ledger kept; no retries/replacements or midrun hyperparameter changes. Num threads1.
- All reward intervals between hero decisions plus full terminal tail, via existing audited C.reward_buckets; assert sums equal terminal[net/32,Hu,ever-fire]. First-Hu/fire are binary, not event counts. γ1, GAEλ.95; Monte Carlo critic targets.
- Actor advantage GAE_net+.25*GAE_Hu−GAE_fire. This values actual net primarily while rewarding winning8 points and penalizing first firing32 points in the training surrogate. These are fixed soft training coefficients, not changed acceptance thresholds.
- PPOclip.2; four full-batch epochs/update, stop remaining epochs if mean legal distribution KL>.02 after an epoch. Adam.0003, β.9/.999, eps1e-8, joint gradient norm cap5; optimizer state carries between updates. No teacher index, forced-Hu mask, rescaling native prior, or greedy fallback.
- Critic logits x@C+d; net linear, Hu/fire sigmoid. Initial critic all0; independent of actor representation/params. Critic coefficient.5; MSE net and BCE event heads. Episode weights correspond to relative seats[6,8,8,7]/29, equally divided within seat/rule. Critic and entropy each normalize states within episode; actor uses sum of decision advantages per episode. Entropy bonus.01.
- Keep fixed final update8; no picking profitable intermediate checkpoint. Training metrics never establish independent profitability. After final SHA frozen, evaluate on all64 already-exposed sources5353000..63, scenarios0/3 and original matching native controls, with same hero formula. This is a component rejection gate, not independent acceptance. No reads of F03/F04/test73/final sets. A later genuinely independent cohort requires a separate fixed protocol.

## Tasks

1. `student_profit_ppo.py` and `test_student_profit_ppo.py`: TDD gradients (actor and critic, entropy, clipping), ragged legal menus, GAE/MC tail and binary outcomes, exact behavior replay, no teacher inputs, parameter updates/frozen-source validation. Run pure suite before training. Initial RED must be missing implementation; GREEN must include finite differences and signed learning direction.
2. `train_profit_student.py`: same audited runtime/public interface as whole_game_smoke; no native call for hero. Precommit binds plan/actor/module/test/driver/native collector/52 production files, allocation and optimizer config. Stream public trajectory and terminal ledger to unique per-game files; persist failures without retry. End each update with checkpoint and metrics; verify all source/model pins before and after. Import/help/preparation never run games.
3. Review before actual fit, then execute uniquely frozen run; retain all episodes/failures. Independently reconstruct financial labels and numerical update checks from saved episodes. Frozen final deterministic policy must actually change decisions; if it does not, mechanism failed despite nonzero parameter changes. Report raw-net/firing/Hu and caveats, not merely optimization loss.

## Review focus

Public retirement inventory and rob-kong pending copies must retain the same original encoder behavior; late money after hero wins belongs to terminal tail; actual per-source/rule episode correlation cannot inflate independent n; a refused small Hu must receive eventual full ledger credit rather than a fabricated point bonus; old source rules are partly experimental and cannot certify room profitability. Existing pure tests cover the original encoder; full-game journals and independent recalculation cover the rest.

Git metadata is read-only here: retain source hashes and reviewable sidecar files rather than attempting commits. This is an explicit workspace constraint, not permission to skip actual execution checks.
