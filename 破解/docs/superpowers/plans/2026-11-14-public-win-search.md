# Public win-choice search after profit v2 validation

The original80%hu/30%dealin/+250net objectives remain unchanged. V2's100pair validation produced75%/32.5%, aggregate29 estimate39.005, with zero deterministic changes. More identical training is not evidence of progress. New work is offline and experimental until independently verified.

## Evidence and design

The v2 actor strengthened accept-hu; actual historical win roots have very limited diversity. A decline branch's continuation must be explicitly defined: the existing actor-conditioned argmax may pick the first legal discard under a uniform prior. Its measured loss is not the best attainable value of passing.

Implement `training/public_win_search.py` with tests first, keeping the deployed service and v2 models unchanged. Accept a complete public observation and explicit experimental rules. Generate multiple legal unknown assignments from public tile inventory, never reusing the real environment's concealed hands or future wall. Use the same sampled world for each paired comparison. A finite uniform physical prior is an assumption, not a calibrated posterior on opponents' tactics.

Compare legal acceptance against a documented decline executor. For ron, pass legally. For selfdraw, choose a legal discard through fixed public-information discard evaluation; bypass only the automatic hu check, not dingque or hand legality. Do not select each world's best continuation using hidden outcomes. Optional enumeration of alternatives must aggregate per public action across all worlds before choosing. Report omitted kong/other actions and prohibit claiming optimality.

Continue each branch to a real terminal state through existing public observations. Opponent decision code may see that opponent's legitimate hand, never another seat's hand or wall. Record branch score increment, terminal hu/dealin indicators, next available win and counts where available. Validate108physical copies and zero-sum after every transition. Preserve rules/source/adapter/executor hashes and separate world and rollout seeds.

Re-use strict `real_case_curriculum.sample_root` validation. Explicit boolean `has_drawn` can establish the phase without identifying a drawn tile; a conflicting `has_drawn=False` and drawn tile is rejected. Unknown meld provenance, pending source, counts or passed-win memory cannot be invented. Defaultnone passed-win is an explicit sensitivity assumption, not actual room certification.

### Clearance-history correction

An independent diagnostic over100old training roots and8worlds each found687/800worlds assigning lack-suit tiles to active opponents with a recorded non-lack discard. Physical conservation alone is insufficient. A reliable current-hand ordinary non-lack discard, fixed confirmed dingque and stable13-equivalent opponent hand prove that opponent has cleared its lack suit under the declared mandatory-clear rule. No full-history assumption is needed; source/hand identity must be trustworthy. Unknown history/phase must not create hard exclusions. Inactive winners require separate13/14 and winning-shape modeling; this correction does not certify their posterior.

Gate hard restrictions on explicit `discard_history_current_hand_verified` evidence, and store the supporting seat/tile/provenance. Do not blindly mark raw observations trusted. Ask the audit pipeline to certify available cases and reject/leave unknown otherwise.

For constrained sampling, use exact conditional-uniform physical-copy allocation. For restricted seats in order, recurse over allowed suit allocations with weight `product(comb(remaining_suit, allocated_suit)) * ways(next_seat, remaining_after)`. Draw integer weight with`randrange(total)`, then actual tile copies uniformly within each suit; unrestricted seats and wall consume the uniformly shuffled remainder. Terminal ways1 removes a constant free-allocation factor. Zero ways rejects inconsistent public evidence. Include small exact-enumeration tests proving the distribution and a regression where a locally plausible greedy allocation starves a later constrained seat.

Archive old uniform outputs unchanged, identify their sampler version and the history-incompatible-world diagnostic, and rerun new smoke before fitting Q. Do not silently reinterpret old curriculum or validation as corrected-belief results.

## Output and gates

- Public feature whitelist; exclude historical outcomes, actual hidden state, player identities and latent sample values from deployable inputs.
- Show number of independent roots, historical hands, hidden samples and seeds separately. Bootstrap samples are model-world uncertainty; repeated worlds are not independent historical games.
- Give paired net/hu/dealin differences and uncertainty; no point-estimate pass when evidence is weak. Preserve artificial-sampling and scoring caveats.
- Smoke3 certified historical selfdraw roots and generated legal ron roots with4worlds each. Missingpending/source cases must reject. Demonstrate the same public input remains identical when unrelated real hidden state changes.
- This stage generates comparison data. Next train action-conditioned net/event value heads with grouped hand/simulation-seed splits and evaluate on untouched validation roots/games before production consideration. Single-hidden-world oracle labels must not be called public EV.
- Full tests, independent review and measured runtime precede any deployment. The current5second client timeout makes unbounded online rollouts unsuitable; no synchronous production integration in this stage.
