# Broad reached-state training, frozen before label inspection

2026-11-15 03:28 Asia/Shanghai. No pair outcome metrics have been inspected.
The saved root000 pair has run once (55/58 steps); its integrity checker is
being completed. The root000 metrics must not influence this protocol.

## Data and estimand

Plan SHA: `377a89ad3f23cc4be4aa91610bc69975133c5b70218539483964278057392edc`.
Execution SHA: `584405443004cd681aa81e75031c0773eec37435ed9d6ee950f2920284841c0e`.
48 original TRAIN source games, 342 public roots, 684 complete continuations.
264 roots from sources 78300..78335 train; 78 roots from 78336..78347 are an
EXPOSED internal development check, never independent final validation.
Every root uses one original reached private world for two fixed first
discards. These are correlated labels, not 684 independent games or a public
conditional expected-value estimate. Candidate selection deliberately explores
a nonbaseline action, including inferior actions. No negative case is dropped.
All later actions use the same frozen native policy, cold four-LRU caches per
native call, fresh wait caches, and legal-Hu retention through true terminal.

The three targets are candidate minus baseline: remaining net / 32, future
own Hu indicator, and future own ever-dealin indicator. Net begins BEFORE
the fixed first discard and includes all remaining terminal payments. It is
not gross fan, immediate Ron probability, or the full hand's historical score.
44 strictly public features were frozen before private roots were decoded.

## Learner fixed before outcomes

Use NumPy only. Fit three separate heads for each of two fixed families:

* Weighted ridge, lambda 1, weighted training standardization, unpenalized intercept.
* Squared-loss gradient boosting, depth 2, 64 trees, learning rate 0.05,
  source-weighted empirical-CDF training-feature 25/50/75 percentile thresholds
  only (first training value attaining the requested cumulative weight).
  Each child leaf needs
  at least three distinct source groups and total training weight at least
  0.025. Break equal split gains by ascending feature and threshold. A node
  without an admissible improving split is a weighted-mean leaf.

Each source has the same total weight, irrespective of its number of roots.
Use four source-disjoint folds, sorted source ID index modulo four. Choose
the family by held-out source-weighted NET MSE only; a tie selects ridge.
Fit that family once on all 36 training sources. The 12 internal development
sources cannot select families, thresholds, rounds, features or regularization.
Save all head losses against a train-fitted constant, including failures.

The boosting family follows Friedman's squared-error stagewise residual
fitting, with the above small fixed tree/leaf limits chosen for this dataset:
[original paper](https://doi.org/10.1214/aos/1013203451).
This is an implementation choice, not a claim of reproducing a Mahjong RL system.

## Fixed offline policy gate and later acceptance

At a qualified public discard root, propose the selected nonbaseline candidate
only when predicted net difference is strictly positive, predicted future Hu
difference is at least -0.05, and predicted future dealin difference is at
most +0.05. Preserve every currently legal Hu. Do not introduce automatic
Guo, new route forcing, or change legal Gang logic in this experiment.

Before any fresh complete-game experiment, the internal check must have net
MSE no worse than its train-fitted constant, at least one accepted candidate,
and strictly positive source-equal realized net difference for the frozen
gate, with no increase in realized future ever-dealin. Include all 12 source
denominators, even sources without accepted actions. Failure means rejection
without tuning this batch or deploying it. Component improvement alone does
not establish policy strength.

A passing internal check only permits a separately precommitted NEW full-game
development experiment against an identical-profile baseline. It does not
permit deployment. Independent final samples, both unresolved clear8/clear16
rule hypotheses, real friend-room settlements, and native visual acceptance
remain separate required work. User targets remain Hu >=80%, ever-dealin
<=30%, and net >=+250 per comparable 29 hands, with explicit uncertainty;
none has passed. Historical incomplete or unknown rules cannot be silently
certified. The actual production policy and manual-Hu setting remain unchanged.
