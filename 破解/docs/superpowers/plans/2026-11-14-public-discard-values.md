# Public discard action values before the first win

The complete-game baseline accepts every offered win yet reaches75%hu/32.5%dealin on the current independent simulation batch. Changing only accept/pass cannot increase the win indicator in episodes where that baseline already wins; progress toward80% also needs earlier actions. Net+250 over29 and30%dealin remain explicit gates.

## Data and scope

`public_discard_search` compares up to3publicly ranked alternatives plus the rule baseline in each of16shared conditional worlds. Candidates are legal under dingque; no world's private best action is selected. Public root provenance, source and conditioned hashes, known lack-clearance constraints and branch net/hu/dealin labels after the root are recorded. Fixed baseline continuation means a model is assessed at one root, not recursively throughout a game.

The first collector precommits first/last eligible nonwinning states per historical train hand, before seeing world results.26roots/14hands are distinct from final held-out roots. Single-action roots may train a value estimator, but cannot count as a strategy comparison. The interruptedv1bookkeeping run is retained; v2 is the actual completed dataset once its live process terminates.

Separately collect the F03 validation roots using the independently audited F03 provenance catalog. Never grant training-catalog clearance to a different public input or menu. Do not inspect the73final test roots. Keep hand/session grouping; repeated hidden worlds are not additional historical games.

## Learner and checks

New standalone `public_discard_q.py` reads only public root/action features and root-aggregated labels. Learn a linear net/32head and separate event heads, using RMS-normalized hidden features to prevent the measured semantic-Q saturation. Verify gradients, save/load, source/rule contracts, invariance to injected private/outcome fields and group-split rejection. Root equal weighting and actual candidate coverage must be reported.

Evaluate a fixed net/32+lambda_hu*hu-lambda_dealin*dealin root choice against the same baseline branch; report net-only as an explicitly separate diagnostic if useful. The scalar score is not evidence of80/30compliance. Report held-out net error, eventBrier, action differences and paired-label return/event changes with grouping and sample limits. Do not select a separate action per hidden world or count its oracle return as policy performance.

This is experimental value distillation. No deployment until source review, full tests, actual full-game policy validation with appropriate updated-continuation labels, room-rule correspondence and actual performance evidence support the original targets. Keep the current production service and manual control paths intact.
