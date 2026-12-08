# Profit and Win Choice Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans or subagent-driven-development for each independent task, with tests before behavior changes.

**Goal:** Audit all available friend-room hands and improve profit-aware win decisions, training, public-tile reasoning, and the native UI toward the user's80%/30% targets.

**Architecture:** Preserve the native execution path. Independent audit artifacts, versioned experimental training, pure public-information inference, and a compact native panel integrate through existing service analysis.

**Tech Stack:** Python3.12, NumPy, pytest, original Tk/PyInstaller extension.

**Spec:** docs/superpowers/specs/2026-11-14-profit-training-design.md

## Global Constraints

- No hidden-hand or wall leakage into observations or policy; simulator truth is only used for transitions/rewards and labelled analysis.
- Unknown room rules remain explicit assumptions. User confirmed add-fan selfdraw; cap and passed-win rules remain unverified.
- No auto-win or auto-pass without existing manual consent; changes may recommend but cannot bypass it.
- Publish only verified versions with backups; do not restart the robot during a live hand.
- Report simulated and live rates separately; do not complete the goal without adequate evidence for the requested scope.

## Review Focus

- Cross-midnight hands and duplicate GameStart/GameStats must not inflate the denominator.
- Passing a win and then changing the hand must obey the configured passed-win restrictions and recover at the right boundary.
- All four copies visible may rule out pairs but the currently discarded fourth copy can still finish sequences.
- Four public melds rule out two-tile concealed sequences; incomplete melds cannot create hard exclusions.
- Repositioned UI controls must actually receive input, remain visible at150% DPI, and never reuse stale consent.

### Task1: Full real-game audit

- [ ] Parse and freeze all relevant source logs with hashes.
- [ ] Build per-hand ledgers and room classification with exact evidence and missingness.
- [ ] Reconcile outcomes and emit CSV/JSON plus a Chinese readable report and training case index.

### Task2: Profit-aware win training

- [ ] Inspect existing environment, win masks, rewards and rule fingerprints.
- [ ] Test then implement explicit experimental passed-win behavior and opt-in hu/guo policy selection.
- [ ] Add final-net-profit objective plus independent hu/dealin constraints and80%/30% configuration.
- [ ] Run real train/evaluate commands with separated seeds, checkpoints and errors; keep model candidate status until verified.

### Task3: Public-information structural feasibility

- [ ] Test the user's4/5/6条 example, incomplete visibility, pairs and alternate sequences.
- [ ] Implement pure candidate-specific legal structures and trustworthy inventory bounds.
- [ ] Integrate hard exclusions only where physically proved and explain uncertain cases.

### Task4: Native UI

- [ ] Inspect actual controls and construct compact fixed action/consent area and secondary detail/settings sections.
- [ ] Test original callbacks, scene resets and gate protections through inert original classes.
- [ ] Stage, verify archive preservation and actual interaction before installing during an idle interval.

### Task5: Research and validation

- [ ] Find primary sources for public-information sampling, search and win-value decisions; compare applicability to blood-battle.
- [ ] Integrate independent changes, run relevant/full verification and record source fingerprints.
- [ ] Evaluate independent metrics and net returns, review failures, continue optimization while target unproved.
