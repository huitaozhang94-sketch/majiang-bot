from copy import deepcopy
import json
from itertools import islice
from pathlib import Path
import sys

import pytest

from live_advice.kong_settlement_advice import annotate
from live_advice.room_rule_sync_advice import normalize


ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'srv'), str(ROOT/'engine')]
import decider


def case(line):
    with (ROOT/'srv/decide_log/decide_20261119.jsonl').open(encoding='utf8') as stream:
        raw = json.loads(next(islice(stream, line-1, line)))
    body = raw['body']
    body.pop('device_id', None)
    return body, raw['response']


@pytest.mark.parametrize(('line','kind','count','per'), [(6833,'bu',3,1),(8795,'an',2,2),(10947,'an',2,2)])
def test_known_own_kong_payment_excludes_retired_players(line, kind, count, per):
    body, response = case(line)
    original = deepcopy((body, response))
    result = annotate(normalize(body), response, decider)
    row = result['analysis']['kong_settlement']
    assert row['kind'] == kind and row['per_payer'] == per
    assert len(row['payers']) == count and row['total'] == per*count
    assert all(p not in body['state']['won_players'] for p in row['payers'])
    assert (body, response) == original
    assert result['action_type'] == response['action_type']


def test_no_quote_if_room_or_action_is_incompatible():
    body, response = case(6833)
    invalid = dict(body['state']['room_options'], byBiHuAtFourCard=1)
    assert annotate(dict(body,state=dict(body['state'],room_options=invalid)), response, decider) is response
    assert annotate(dict(body, available=['gang','hu','pass']), response, decider) is response
