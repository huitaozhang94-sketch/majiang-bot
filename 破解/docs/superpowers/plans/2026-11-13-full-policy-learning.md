# Whole-round actor/critic experiment

User has authorized direct implementation/updates. Work in the current non-Git workspace. This experiment is offline and cannot be activated by the existing production model registry.

Goal stays hu>=90%, deal-in<=25% per complete round against three frozen live-rule opponents, followed by real-room verification. Last turn was progress: corrected public history and completed regression/diagnostic verification. No current training/evaluation process is live.

Design choice: a small NumPy actor/critic, not another seven-feature linear ranker. Public state includes own hand, physical river, relative-seat exposed melds, ordered last-four discards and full discard histograms, lack declarations, won seats, scores, wall count, pending tile/source and stage. Each legal action includes type, affected tile counts, chosen lack/kong kind, resulting concealed hand and structural shape. All legal opening/call/discard choices remain representable; legal hu/zimo is accepted. No hidden hand or future wall input. Actor scores tanh(state projection + candidate projection), critic estimates terminal goal reward from public state. Rule teacher provides a fixed prior; zero residual preserves it in deterministic inference. Training samples alternatives under that prior and uses frozen-batch episodic advantage updates. Terminal reward2*hu-2*dealin+.05*clip(net/64) matches the existing goal, with a learned baseline to reduce variance. This is actor/critic REINFORCE, not PPO.

Files:
- training/full_policy.py: explicit whitelist encoder, NumPy model, legal-action distribution, exact gradients, JSON persistence.
- training/full_runner.py: complete offline games, batched on-policy training, paired-seat evaluation and provenance.
- tests/test_full_policy.py: public isolation/order/seat invariance; action coverage and legality; teacher-preserving init; policy/critic learning; numerical gradient; artifact validation.
- tests/test_full_runner.py: full-round conservation, train/eval seed separation and source matching, frozen batches and failure handling.

Execution sequence:
1. Write failing behavioral tests for encoder/model; implement and run them.
2. Write failing integration tests for full-round collection/training/evaluation; implement them.
3. Run full suite and independent code review. Fix important findings before experiments.
4. Freeze source; train an initial batch on fresh development seeds52000+, track changed actions by stage. Evaluate fresh paired seeds1001200+ against unchanged live rules, keeping failures and confidence intervals visible.
5. Record actual metrics and limitations. A working training run, reward increase or simulator success cannot establish the real goal; no automatic activation or real gameplay.

Ledger:
- Public encoder/model and complete-round runner implemented, failing tests observed before implementation. Whole suite316 tests+77 subtests passed after optimizer addition. Independent reviewer checked29 finite-difference coordinates (max error5.63e-11), hidden-input isolation and frozen-batch data flow.
- SGD256 games52000-52255 completed with no errors. Its neural pairwise-logit upper bound0.42415 is below every branching teacher-prior gap (minimum2.44235), proving no deterministic non-win decision could change. The183 sampled training changes are not strength evidence. Saved source snapshot in backups/20261113-full-policy-sgd and diagnostic in diagnostics/20261113-goal90/full_policy_sgd_report.json.
- Ruling: use Adam rather than keep extending small SGD updates — actual parameter bound showed the first method could not change behavior. Added first/second moments, bias correction, clipped gradients, checkpoint roundtrip; independent three-step reference update error0. Kept SGD option for reproduction, and explicit source fingerprints prevent silently resuming old-source artifacts.
- Fresh Adam256 games53000-53255 completed with no errors. Formal100pairs1001200-1001299 completed: hu72%, dealin35.5%, equal to control;2919 decisions,0 deterministic changes, net delta0CI[0,0]. Not an improvement or goal achievement. Whole-policy artifacts remain an offline format rejected by the production registry.
- Resume the unchanged-source Adam checkpoint for1024 new games54000-55023 (cumulative1280). Before spending another formal paired batch, audit deterministic action changes on development/training seeds. If still0, change learning signals/prior conditioning rather than repeatedly evaluate the same behavior. Next untouched formal seed1001300.
- Completed that1024-game continuation without errors (1280 total). Development replay changed1/210 gang→peng. New formal100pairs1001300-1001399: hu69.5% vs69.5%, dealin35.5% vs36.5%, net delta+.07CI[-.26,.41],8/2941 real changes, not achievement or stable improvement. Next work is docs/superpowers/plans/2026-11-13-constrained-whole-policy.md; standalone dual-objective helper implemented and5 tests pass, whole suite321+77. Next untouched test seed1001400; new training development seeds56000+.
