import urllib.request,json
from pathlib import Path
for owner,name in [('daydream-wjh','sichuan-mahjong-rl'),('zengyangjie','AI-Mahjong')]:
 req=urllib.request.Request(f'https://api.github.com/repos/{owner}/{name}/releases',headers={'User-Agent':'Read-only-source-review'})
 data=json.load(urllib.request.urlopen(req,timeout=20))
 (Path('research/vendor-reviews')/name/'releases.json').write_text(json.dumps(data,indent=2),encoding='utf8')
 print(name,'releases',len(data))
