import importlib.util
from pathlib import Path


def selector():
    path=Path('diagnostics/20261118-endgame-curriculum/prepare_roots.py')
    assert path.exists(),'endgame root preselection is missing'
    spec=importlib.util.spec_from_file_location('endgame_selector_test',path)
    M=importlib.util.module_from_spec(spec);spec.loader.exec_module(M)
    return M


def test_last_two_ordinary_own_turns_use_only_public_stage_wall_and_menu():
    M=selector()
    def row(step,wall,legal=None):
        return dict(step=step,remaining_tiles=wall,legal_actions=legal or [dict(type='discard',tile=0),dict(type='discard',tile=1)],
                    stage='discard',is_my_turn=True,terminal_net=-100 if step==8 else 100)
    rows=[row(0,20),row(1,12),row(2,10),row(3,8,[dict(type='zimo'),dict(type='discard',tile=0)]),
          row(4,6,[dict(type='gang',tile=0,kind='an'),dict(type='discard',tile=1)]),row(5,4),row(6,2)]
    assert [r['step'] for r in M.select(rows)]==[5,6]
    for r in rows:r['terminal_net']=-r['terminal_net']
    assert [r['step'] for r in M.select(rows)]==[5,6]


def test_hands_without_two_eligible_roots_are_not_filled_with_fake_samples():
    M=selector()
    assert M.select([])==[]
    row=dict(step=1,remaining_tiles=0,legal_actions=[dict(type='discard',tile=0)],stage='discard',is_my_turn=True)
    assert M.select([row])==[]


def test_recipe_is_parseable_and_added_columns_exist_in_the_public_schema():
    import json
    from training.evening_action_features import FEATURE_NAMES
    recipe=json.loads(Path('diagnostics/20261118-endgame-curriculum/research-recipe.json').read_text(encoding='utf8'))
    assert len(recipe['additional_projection_features'])==6
    assert all(name in FEATURE_NAMES for name in recipe['additional_projection_features'])
    assert recipe['label_collection_started'] is False
