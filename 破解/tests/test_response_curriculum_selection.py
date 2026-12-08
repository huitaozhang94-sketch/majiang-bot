import importlib.util
from pathlib import Path


def selector():
    path=Path('diagnostics/20261118-response-curriculum/prepare_roots.py')
    assert path.exists(),'complete response-offer inventory is missing'
    spec=importlib.util.spec_from_file_location('response_curriculum_selector_test',path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def test_joint_offer_keeps_all_actions_and_separates_own_kong():
    M=selector()
    public=dict(state=dict(my_index=0,stage='response',is_my_turn=False))
    legal=[dict(type='hu'),dict(type='peng',tile=4),dict(type='gang',tile=4,kind='ming'),dict(type='guo')]
    assert M.offer_kind(public,legal,hero=0)=='joint_win_meld'
    assert M.offer_kind(public,legal,hero=1) is None
    assert M.offer_kind(public,[dict(type='peng',tile=4),dict(type='guo')],hero=0)=='meld_response'
    assert M.offer_kind(public,[dict(type='hu'),dict(type='guo')],hero=0)=='win_response'
    own=dict(state=dict(my_index=0,stage='discard',is_my_turn=True))
    assert M.offer_kind(own,[dict(type='zimo'),dict(type='guo')],hero=0)=='self_draw_win'
    assert M.offer_kind(own,[dict(type='gang',tile=4,kind='an'),dict(type='discard',tile=4)],hero=0) is None
    assert M.offer_kind(public,[dict(type='guo')],hero=0) is None
