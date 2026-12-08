"""Native gameplay decisions with public-board, route and call comparisons."""
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from live_advice import service_v5 as previous
from live_advice import complete_flush_candidates as complete
from live_advice import river_policy
from live_advice import public_wall
from live_advice import late_discard_advice, room_rule_sync_advice, hu_call_guard, ron_followup
from live_advice import three_draw_advice
from live_advice import friend_pattern_scoring
from live_advice import public_board_review, ready_review, meld_review, wait_availability
from live_advice import lack_stock_advice, lack_stock_bounds, legal_progress, ron_outcome_advice, study_advice
from training import ron_outcome_forecast
from live_advice import profit_route_policy, ron_table_advice, route_fan_values, route_material, single_wait_payment, stock_evidence
from live_advice import clear_triplet_waits, exchange_pair_advice, exchange_stock, opening_visibility, opponent_selfdraw_payment
from live_advice.public_wall import snapshot_wall


def with_public_board(core, decider, compare):
    first_ron = ron_outcome_advice.FirstRonAdvice()
    exchange = exchange_stock.ConfirmedExchange()
    claim_guard = hu_call_guard.ClaimGuard()
    three_draw = three_draw_advice.BackgroundComparison(compare)

    def decide(body):
        body = room_rule_sync_advice.normalize(body)
        body, hold = claim_guard.prepare(body, decider)
        if hold is not None:
            return hold
        state = body.get('state')
        pure_discard = (isinstance(state, dict) and body.get('ruleset') == 'sichuan'
                        and body.get('available') == ['discard']
                        and not any(state.get(k) and state[k] != ['discard']
                                    for k in ('pending_actions', 'pending', 'actions')))
        wall = snapshot_wall(state) if pure_discard else None
        observation = body
        if wall and wall['tiles'] != wall['reported_tiles']:
            observation = dict(body, state=dict(state, remaining_tiles=wall['tiles']))
        response = core(observation)
        late = None
        if pure_discard:
            response = river_policy.review_discard(observation, response, decider, compare)
            response = late_discard_advice.review(observation, response, decider, compare)
            late = (response.get('analysis') or {}).get('late_discard_comparison')
        if isinstance(state, dict) and body.get('ruleset') == 'sichuan':
            swap = exchange.observe(observation)
            response = public_board_review.review(observation, response, decider, swap)
            if pure_discard:
                response = profit_route_policy.compare_for_panel(observation, response, decider)
                response = legal_progress.annotate(observation, response, decider)
            response = route_material.annotate(observation, response, decider)
            response = route_fan_values.annotate(observation, response, decider)
            if pure_discard:
                response = clear_triplet_waits.annotate(observation, response, decider, swap)
            response = exchange_pair_advice.review(observation, response)
            response = ron_table_advice.review(observation, response, decider)
            response = first_ron.review(observation, response)
        if response.get('action_type') == 'discard' and wall:
            analysis = response.setdefault('analysis', {})
            analysis['wall_inventory'] = wall
            if wall['reported_tiles'] is not None and wall['reported_tiles'] != wall['tiles']:
                line = '按四家手牌张数、副露和牌河核算余牌 %d 张（上报 %s 张）。' % (
                    wall['tiles'], wall['reported_tiles'])
                analysis['explanation'] = (line + '\n' + analysis.get('explanation', ''))[:480]
            response = single_wait_payment.annotate(observation, response, decider)
        if pure_discard:
            response = opponent_selfdraw_payment.annotate(observation, response, decider)
            if response.get('action_type') == 'discard' and state.get('won_players'):
                note = public_wall.retired_wall_bounds(body)
                if note:
                    analysis = dict(response.get('analysis') or {}, retired_wall_bounds=note)
                    analysis['explanation'] = (note['display_text'] + '\n' + analysis.get('explanation', ''))[:480]
                    response = dict(response, analysis=analysis)
            response = lack_stock_advice.review(observation, response, decider)
            response = study_advice.annotate(observation, response, decider)
            response = late_discard_advice.annotate(response, late)
        preview = compare if body.get('diagnostic') is True else three_draw
        response = three_draw_advice.review(observation, response, decider, preview)
        return ron_followup.annotate(body, room_rule_sync_advice.review(body, response))
    return opening_visibility.wrap(decide)


def install():
    from live_advice import river_horizon, ron_opening
    status = ron_opening.install_with_opening_tracker(previous.install)
    server=previous.previous.server
    previous.previous.decider.BH=complete
    decider = previous.previous.decider
    friend_pattern_scoring.install_live(decider.V)
    decider.decide_state=with_public_board(decider.decide_state, decider, river_horizon.compare)
    digest = hashlib.sha256()
    for path in (__file__, complete.__file__, river_horizon.__file__, river_policy.__file__, public_wall.__file__, friend_pattern_scoring.__file__,
                 public_board_review.__file__, ready_review.__file__, meld_review.__file__, wait_availability.__file__):
        digest.update(Path(path).read_bytes())
    for path in (route_material.__file__, route_fan_values.__file__, ron_table_advice.__file__, profit_route_policy.__file__,
                 profit_route_policy.profit_route_experiment.__file__, ROOT/'srv/public_feasibility.py',
                 ROOT/'training/ron_table_context.py', stock_evidence.__file__, lack_stock_bounds.__file__, lack_stock_advice.__file__,
                 stock_evidence.allocation.__file__, single_wait_payment.__file__, legal_progress.__file__, study_advice.__file__,
                 ron_outcome_advice.__file__, ron_outcome_forecast.__file__, opponent_selfdraw_payment.__file__,
                 late_discard_advice.__file__, room_rule_sync_advice.__file__, hu_call_guard.__file__, ron_followup.__file__,
                 ron_opening.__file__, three_draw_advice.__file__,
                 exchange_stock.__file__, opening_visibility.__file__, clear_triplet_waits.__file__, exchange_pair_advice.__file__,
                 exchange_pair_advice.projection.__file__, exchange_pair_advice.fast_shanten.__file__):
        digest.update(Path(path).read_bytes())
    try:
        digest.update(exchange_pair_advice.MODEL.read_bytes())
    except OSError:
        digest.update(b'exchange-pair-model-unavailable')
    revision=digest.hexdigest()[:16]
    server.REVISION+='+flush-pool-'+revision
    original=server.Handler._send
    def send(handler,obj,code=200):
        if isinstance(obj,dict) and obj.get('status')=='healthy':
            obj=dict(obj,public_wait_review=dict(enabled=True, calibrated_profit=False,revision=revision),
                wait_stock_model=dict(enabled=stock_evidence.coefficients() is not None,
                    model=stock_evidence.MODEL_SHA,mode='display',calibrated_on_simulation=True),
                single_wait_payment=dict(mode='display',unit='base_multiplier'),
                opponent_selfdraw_payment=dict(mode='display',unit='base_multiplier'),
                retired_wall_bounds=dict(mode='display_only', scope='confirmed_friend_room_discard'),
                room_rule_sync=dict(version=room_rule_sync_advice.VERSION, mode='display_only'),
                room_options_variant=dict(enabled=True, scope='exact_observed_voice_metadata_variant'),
                hu_call_guard=dict(version=hu_call_guard.VERSION, enabled=True),
                ron_followup=dict(version=ron_followup.VERSION, mode='display_only'),
                late_discard_comparison=dict(version=late_discard_advice.VERSION, mode='guarded_auto',
                    automatic_override=True, scope='confirmed_friend_room_late_one_away_four_active'),
                lack_stock_bounds=dict(mode='display_only', scope='confirmed_friend_room_discard'),
                opening_lack_visibility=dict(enabled=True,mode='public_only'),
                clear_triplet_continuation=dict(mode='display_only',ordinary_ron=True),
                exchange_pair_preview=dict(enabled=exchange_pair_advice.available(),mode='display_only',
                    model=exchange_pair_advice.MODEL_SHA,policy=exchange_pair_advice.POLICY_SHA,
                    automatic_override=False),
                exchange_wall_bounds=dict(mode='display',scope='confirmed_own_exchange'),
                legal_progress=dict(scope='forced_lack_remaining_after_discard',mode='display'),
                ron_outcome_model=dict(enabled=ron_outcome_advice.available(), model=ron_outcome_advice.MODEL_SHA,
                    mode='scenario_only', human_confirmation_required=True),
                study_comparisons=dict(version=study_advice.VERSION,discard_level=2,
                    mode='advice_only',automatic_override=False,human_confirmation_required=True),
                profit_route_policy=dict(enabled=True,profile=profit_route_policy.PROFILE,
                    revision=revision,scope='matching_room_unready_automatic_discard',
                    mode='advice_only',automatic_override=False,
                    evidence='diagnostics/20261119-production-policy-check',calibrated_profit=False),
                river_horizon=dict(enabled=True,public_board=True,calibrated_profit=False,
                scope='automatic_discard_ready_and_one_shanten'),automatic_flush_candidates=dict(enabled=True,version=complete.VERSION,
                revision=revision,direct_clearance_compared=True,
                complete_terminal_ev=False,profit_improvement_proven=False))
        return original(handler,obj,code)
    server.Handler._send=send;return status


if __name__=='__main__':
    print(json.dumps(dict(own_turn_cash_model=install(),automatic_flush_candidates=complete.VERSION),ensure_ascii=False),flush=True)
    previous.previous.server.main()
