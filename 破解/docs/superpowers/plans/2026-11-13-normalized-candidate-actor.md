# Normalize state context and center candidate effects

Objective stays complete-game hu>=90% and dealin<=25%, three unchanged rule opponents, no hidden decision inputs and no simulator-only completion claim.

Evidence: v3 source0aef05dc422b6241e04e2180ab67e984d9ee42cb986abbcf344581df26dd6f73,512 new games, fresh200-game test1001500-1001599 gives hu64.5%/dealin41%, same as rule control,5/3060 decision changes (5/2332 discards), net-.08CI[-.24,0]. Goal failed. Eight development games changed0/113; this was not generalized to all states. Feature intervention on53 branching discards rules out a large teacher-indicator shortcut: mean teacher probability.70023 vs zero-residual prior.69716, removing indicator gives.69885 and0 action changes. Mean tanh saturation65.55%, state-projection RMS4.17 vs candidate RMS.815; mean neural candidate spread.126. This suggests poor conditioning, not missing candidate data or a wrong gradient.

Design choice: keep the86-dimensional feature contract and both event critics, but change actor computation in a new v4 schema:

    raw_context = x @ W_state + bias
    context = raw_context / sqrt(mean(raw_context**2) + 1e-5)
    action_projection = A @ W_action
    centered_actions = action_projection - mean(action_projection, axis=0)
    hidden = tanh(context + centered_actions)

This keeps the state scale from overwhelming action differences and removes candidate-independent common-hand offsets. Centering is algebraically equivalent to removing the shared hand component without changing input data or dimensions. Fixed public priors, all legal actions and hard accept-win remain unchanged. Event value computation stays unchanged to isolate the actor mechanism.

Backward: d_context=sum(d_hidden); with inv_rms=(mean(raw_context**2)+eps)^(-.5), d_raw=d_context*inv_rms-raw_context*mean(d_context*raw_context)*inv_rms**3. Candidate gradient uses d_hidden-mean(d_hidden,axis=0); bias receives d_raw. Add finite-difference tests across all actor parameters and extra fields, with unequal candidates/dual event outcomes. Old plain actor defaults remain numerically unchanged.

Files: extend training/full_policy.py forward only under explicit actor_core; training/constraint_policy.py gradient branch; training/candidate_policy.py v4 new/load/converter; training/constraint_runner.py explicit --normalize-actor and schema dispatch. Newtests/test_normalized_candidate.py covers saturation reduction, sensitivity, gradients, masks, header mismatch, checkpoint and conversion.

Conversion from validated v3: record model fingerprint/source/512 phase episodes and ancestor chain; preserve all exposure seeds, event critics, dual weights and candidate projection parameters. Reset actor output to0 and Adam, restart phase/dual-update counts; preserve original dual count in lineage. Initial zero-residual deterministic behavior remains teacher. New evaluation floor1001600; new development training57000+.

Sequence: red-green tests; full old/new suite; independent code/numeric review; short parallel smoke; frozen512-game train; audit actions; fresh100pairs1001600+ if needed. No activation without evidence, no weakening opponents, no acceptance of changed actions or more tests as target success.

RMS scaling is informed by the primary [RMSNorm paper](https://arxiv.org/abs/1910.07467). Our separate state-path normalization plus centered candidate path is a project-specific architecture, not a claim to reproduce the paper or inherit a win-rate guarantee. Preserve the v3 source snapshot and completed evaluation before modifying shared code.
