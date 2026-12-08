# Manual Mahjong Control Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Allow the user to set the current hand strategy and approve every win, with truthful remaining-wait information.

**Architecture:** Stateless server strategy hook plus a thread-safe native UI/remote extension. Preserve the original execution path and archive members; never test real game inputs.

**Tech Stack:** Python3.12, existing local HTTP service, Tk, PyInstaller archive tooling.

**Spec:** docs/superpowers/specs/2026-11-13-manual-mahjong-control-design.md

## Global Constraints

- Numeric training goal remains paused; no training or new simulated games.
- All mutations of the installed application follow verified staging and backups.
- No choice means wait, never automatic hu/guo. Stale choices cannot execute.
- Public unseen tiles include opponents' concealed tiles and are not exact wall counts.
- Reuse the original big-hand level, step penalty and minimum-own-draw controls. Explicit manual routes take precedence. Compare only supported real one-shanten continuations, never invent probabilities or silently auto-pass a win.

## Review Focus

- Same round_number across distinct tables: scope reset must use real scene progression, not round_number alone.
- Slow response after changing settings: generation and scope must remain attached to its original request.
- Repeated/cached hu proposal: waiting must permit a fresh choice without executing old actions.
- Forbidden or already exposed suits: explicit plan must not violate rules or silently mutate intent.
- The fourth visible winning copy: current win availability is separate from future unseen copies.

### Task 1: Server manual strategy

Files: create srv/manual_strategy.py and tests/test_manual_strategy.py; integration in srv/decider.py owned by coordinator.

Interfaces: apply_manual_plan(body:dict,response:dict)->dict; request/analysis schema as spec. Return the original response unchanged for auto/absent plan; preserve valid hu/zimo as suggestions.

- [x] Write failing tests for specified flush, seven pairs, forced lack, same-suit calls, blocked exposure, opening stages and invalid plans.
- [x] Implement the minimal stateless route selector and metadata without training/model changes.
- [x] Run targeted tests and report exact integration requirements.

### Task 2: Native controls and approval gate

Files: create native_ui/native_manual_control.py and native_ui/test_native_manual_control.py. Coordinator owns existing builder/extension integration.

Interfaces: install_remote(namespace:dict), install_ui(namespace:dict); send manual_plan with frozen generation/scope; wrap _post_json / decide only using inspected signatures.

- [x] Inspect archived decide, request, settings, waiting and execution methods before selecting the exact hook.
- [x] Test fail-closed approval, hu/guo choice, pass menu, auto-mode compatibility, scope reset, response races and stale choice rejection with inert real archived methods.
- [x] Implement route combobox, persistent manual-hu checkbox and current-offer hu/guo buttons through original action path.
- [x] Run relevant native tests, no real input execution.

### Task 3: Remaining waits and integration

Files: srv/decider.py, srv/advice_text.py, srv/license_server.py; native_ui/build_native_advice.py; new wait inventory tests/preview.

- [x] Pin exact unseen inventory, dead waits, current fourth-copy win and opponent-retention uncertainty in tests.
- [x] Integrate route hook, manual metadata and truthful wait display without invented calibrated probabilities.
- [x] Include every new source module in service and EXE fingerprints.
- [x] Run full suite, independent review, staged archive checks, offline GUI preview and CUA.
- [x] Back up and deploy verified server/EXE, check health and actual client configuration; document controls and remaining limits.

## Verification outcome

Deployed service938a4ec66d32de31 and EXE46cac884 on2026-11-14. Full681passed/736subtests, final related83passed/32subtests,13live diagnostics. CUA preview displayed; user Escape stopped further app input. Independent realTk layout/hit/callback and compiled inert consent probes passed. Mid-hand restart temporarily lacked initial packet hand; next full deal restored actual auto discards at00:21:52 and00:21:58. Numeric goal remains paused.
