# Context-dependent terminal-return model, following rejected v1 calibration

The goal remains net profit above100 per equal29 deals, alongside the existing win/deal-in and real-room requirements. Do not lower that goal to a fit metric, a root-level reward, or a favorable control cohort. The live policy remains e81dd878b541d475.

## Authoritative v1 evidence

- Complete factual native-policy games:320; public decision roots1493; complete counterfactual terminal branches3411. All factual baseline continuations and incremental ledgers reconcile.
- Train256 deals1199 roots2731 actions. Held-out calibration64 deals294 roots680 actions. v1 calibration centered MSE49.4750 is worse than zero-advantage48.2664; one-action-then-teacher delta−0.2972, whole-deal CI[-1.2722,+0.6445]. Ready-discard delta−0.9427; ron-offer delta+0.8276. These root averages are not additive whole-game gains.
- Exact zero-control12 fresh paired deals passed. It only proves adapter consistency. The unchanged policy happened to score+85 in both arms; do not use this favorable small control cohort to claim profit or meeting the target.
- Development771000–771047 and final772000–772127 have NOT been used. Keep them uninspected until a frozen eligible candidate exists.

## Next bounded experiment

1. Preserve v1 source, model, feature rows and result files. Reuse the immutable complete-return labels; no need to rerun thousands of unchanged terminal branches merely to try a different estimator.
2. Add a NEW context feature module/model, leaving the fitted v1 feature/fit modules unchanged. Start from its89 public inputs and test a fixed, documented set of interactions: turn horizon and active payers with candidate live stock/fan; opponent threat with candidate discard risk; candidate waiting inventory with opponents' lack/local sequence capacity. No hidden hands, actual wall order, simulator win_offer, or outcomes in X.
3. Root centering correctly cancels shared state constants. v1 still has an explicit finite-window income feature, so it is false to say v1 ignores all context. Test whether additional context×candidate interactions improve generalization; this is a hypothesis, not a proven bug or benefit.
4. Use four deterministic, shuffled WHOLE-DEAL folds inside the256 training deals to select ridge regularization from[1,10,100], or pre-register a clearly specified alternative estimator. Do not split actions from one deal across folds. Do not use seed modulo4 as the fold assignment: the environment's dealer is also seed modulo4.
5. The64 calibration deals have now been examined during model diagnosis. Mark subsequent checks on them as exposed development/calibration evidence, not fresh independent validation. Root calibration must improve against its declared baseline before advancing an estimator with negative/noisy root behavior merely to obtain attractive whole-game numbers.
6. Freeze the resulting model and complete inference behavior. Exact zero-control, then the untouched48 development deals for the three public mixture strengths, then choose once and run the untouched128 final deals. Minimum incremental conditions: positive paired net CI lower bound, no higher deal-in, no lower Hu rate. Absolute targets and real-room followup are separate requirements.

## Consent, rule scope and unfinished work

ResearchSelector remains disabled by default. Enabled ron advice emits action=None by default; only an explicit offline simulate_manual_choices=True mode may outputguo. Bind observed exchange history to(room,round,seat); reconnect/gap must callreset_history even if those IDs stay unchanged. The original native manual-confirmation event integration is not yet certified and must precede any real Hu/pass activation.

The model is currently scoped to the known178644 rule-options fingerprint and explicit experimental passed_win_rule=none. Native missing/unknown pass rules must not be silently changed tonone. Over-Hu restrictions and multi-ron transfer allocation still require native evidence or sensitivity checks.

This first data unit ranks live-ready discards and ron accept/pass. It does NOT finish unready large-hand/fast-win EV or root-levelpeng/gang/guo ranking. After a reliable value model is available, extend the action/feature schema and complete native-policy labels to those roots, including all kong income/refunds, waiting changes, opponent wins and safe legal follow-up discards. Do not present existing future kong payments in a ready-root label as proof that the model already chooses kong correctly.

Native report formatter still hardcodes the earlier200-point target schema. The current100-point work target is documented here and in the goal. Correct that display during the next native report/package update; do not install an incompatible100 JSON into the existing hardcoded formatter or restart the stable app merely to publish an unvalidated policy.
