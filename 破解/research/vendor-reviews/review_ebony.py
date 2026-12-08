import urllib.request,json
from pathlib import Path
repo='ebony72/Mahjong';sha='2d46ffa0ba84f486c336935d8f3e105f4e39e5a2'
root=Path('research/vendor-reviews/ebony72-Mahjong');root.mkdir(exist_ok=True)
def get(url):
 return urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Read-only-source-review'}),timeout=25).read()
data=json.loads(get(f'https://api.github.com/repos/{repo}/git/trees/{sha}?recursive=1'))
(root/'tree.json').write_text(json.dumps(data,indent=2),encoding='utf8')
for item in data['tree']:
 name=item['path']
 if item['type']=='blob' and any(w in name.lower() for w in ['strategyz','game_core','xzround','rule','license','xzscore','xzutils','xzplayer']):
  print(name,item.get('size'))
  if name.endswith(('.py','.md','.txt')) or name=='LICENSE':
   dest=root/(name+'.txt' if not name.endswith('.txt') else name);dest.parent.mkdir(parents=True,exist_ok=True)
   dest.write_bytes(get(f'https://raw.githubusercontent.com/{repo}/{sha}/{name}'))
