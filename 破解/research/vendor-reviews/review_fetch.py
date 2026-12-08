import urllib.request,json,hashlib
from pathlib import Path
out=Path(__file__).resolve().parent
repos=[('daydream-wjh/sichuan-mahjong-rl','master'),('zengyangjie/AI-Mahjong','main')]
for repo,branch in repos:
 root=out/repo.split('/')[1];root.mkdir(exist_ok=True)
 req=urllib.request.Request(f'https://api.github.com/repos/{repo}/git/trees/{branch}?recursive=1',headers={'User-Agent':'Read-only-source-review'})
 data=json.load(urllib.request.urlopen(req,timeout=25));(root/'tree.json').write_text(json.dumps(data,indent=2),encoding='utf8')
 print(repo,data['sha']);print('\n'.join(x['path'] for x in data['tree'] if x['type']=='blob'))
 selected={'README.md','LICENSE','mahEnv.py','mahjong.py','mah_player.py','mah_state.py','mah_tool/url_recommend.py','mah_tool/tool2.py','mah_tool/feature_extract_v10.py','test_/model_winRate.py','test_/test_env.py','sbln_learning/training_files/train_with_raw/train_ppo2_with_resnet18.py'}
 for item in data['tree']:
  name=item['path']
  # Only text review, never models/executables. Full AI-Mahjong text is small enough.
  if item['type']!='blob' or not (name in selected or (repo.startswith('zeng') and (name.endswith(('.py','.txt','.md','.json','.yaml','.yml')) or name=='LICENSE'))):continue
  if item.get('size',0)>400000:continue
  dest=root/name;dest.parent.mkdir(parents=True,exist_ok=True)
  content=urllib.request.urlopen(f'https://raw.githubusercontent.com/{repo}/{data["sha"]}/{name}',timeout=25).read()
  dest.write_bytes(content)
