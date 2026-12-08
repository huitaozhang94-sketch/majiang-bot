# Blood-battle learning pipeline

User requests actual implementation of reinforcement learning, building on the previously discussed simulator -> training -> paired evaluation -> gated deployment flow. User authorized autonomous updates. Python 3.12; no git, use backups. Do not execute real game actions for training. Do not call an untested model stronger. Unknown room rules must be explicit and prevent certified deployment, not silently guessed.

Architecture: first-party training package using existing engine hand validation. Four-player event state machine; exchange three, dingque, draw/discard, simultaneous hu priority, pung/kongs/robkong, winners exit, end settlement. Public observation only. Lightweight linear softmax episodic policy-gradient candidate ranker stored as validated JSON (no pickle), terminal net score reward; frozen opponents and seeded paired-seat benchmark. Preserve legal hu acceptance. Learned discard policy is trained while opening/reaction actions use documented deterministic baseline; do not claim end-to-end learned actions.

Shared contract for independent workers:
- `training.environment.BloodBattleEnv(seed=0, rules=None)` initializes a game; `reset(seed)` resets. Public properties `current_player: int`, `terminal: bool`, `scores: list[float]`, `winners: list[int]`, `stage: str`, `rules_fingerprint: str`, `events: list[dict]`.
- `legal_actions()` returns a deterministic list of JSON dict actions: `{'type':'discard','tile':0..26}`, `{'type':'huanpai','tiles':[c,c,c]}`, `{'type':'dingque','suit':0..2}`, `{'type':'hu'|'zimo'|'guo'}`, `{'type':'peng','tile':c}`, `{'type':'gang','tile':c,'kind':'an'|'bu'|'ming'}`.
- `observe(seat=None)` returns existing server request format `{'state': {...}, 'available': [...]}`: own hand/meld tile dicts using 0万1筒2条, current pending tile, public discards/opponent_melds/dingque_suits/won_players, remaining_tiles/is_my_turn/my_index. Never opponent concealed hands or wall order. Can include `legal_actions` in outer object. Full declared own melds count 3 or4.
- `step(action)` validates exact membership before mutating and advances to the next decision. Illegal action raises ValueError without state mutation. Terminal no further mutation. Simultaneous response order hu first; all hu offers resolved before pung/kong. `assert_invariants()` verifies physical 108 tiles and zero-sum score ledger.
- `training.policy`: candidate feature extraction/public observation, deterministic baseline and seeded policy action selection, JSON model schema and fingerprint validation. `training.runner`: train/evaluate CLI, artifacts local, promotion report. Training can use policy methods while environment worker completes implementation; integration is later.

Tasks:
- [x] Implement environment + rules + independent rule/event tests.
- [x] Audit available actual room evidence; produce supported/unknown rule table and gating metadata.
- [x] Implement linear policy-gradient training, resumeable JSON weights, public-only features, deterministic seeded benchmark + tests.
- [x] Root integrate server RL flag with approved compatible model only, honest fallback status in explanation, no automatic promotion without verification.
- [x] Run complete simulator games/invariants, actual training and paired held-out eval; inspect errors and runtime; tests + independent review.
- [x] Deploy integration at idle, verify server version and RL on/off/fallback behavior, document exact trained/evaluated/promoted status and commands.

Implementation verification: 235 tests + 42 subtests passed; independent review findings corrected. Service revision 4fa2b8f38477e4cd passed 27 HTTP diagnostic cases. Native display-only component check confirmed RL explanation survives action consumption. Two 8-game cycles verified resume to 16 total games and fresh evaluation seeds. Feature v2 candidate trained on 512 complete games; formal live hybrid evaluation completed 100 pairs / 200 games without errors. Paired net difference -2.1, 95% bootstrap CI [-3.125, -1.075]; candidate hu rate 60% vs baseline 72.5%. No improvement established. Actual room certification remains unavailable and no active model is promoted. See diagnostics/20261113-rl/完成说明.md for exact scope and limitations.
