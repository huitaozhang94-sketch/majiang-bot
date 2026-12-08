"""Audit the unchanged 90% hu / <=25% deal-in target from paired game records."""
import math

def assess(report):
    if report.get('valid') is not True or report.get('errors')!=[]:
        raise ValueError('invalid evaluation cannot establish target')
    pairs=report.get('pairs',[]);wins=deals=0;seeds=[]
    if not pairs:raise ValueError('no completed paired games')
    for pair in pairs:
        games=pair.get('games',[])
        if pair.get('valid') is not True or len(games)!=2:raise ValueError('incomplete pair')
        w=[];d=[];seeds.append(pair['seed'])
        for expected_seat,g in enumerate(games):
            if (g.get('terminal') is not True or g.get('seed')!=pair['seed']
                    or g.get('candidate_seat')!=expected_seat):raise ValueError('inconsistent paired game')
            for key in ('hu','dealin'):
                if len(g.get(key,[]))!=4 or any(type(x) is not int or x<0 for x in g[key]):
                    raise ValueError('invalid outcome counts')
            w.append(g['hu'][expected_seat]>0);d.append(g['dealin'][expected_seat]>0)
        wins+=sum(w);deals+=sum(d)
    if len(set(seeds))!=len(seeds):raise ValueError('repeated paired seeds')
    n=len(pairs);hu=wins/(2*n);dealin=deals/(2*n)
    # Each independent seed supplies two possibly dependent games. Its mean
    # outcome lies in [0,1]. Two one-sided Hoeffding bounds with alpha=.025
    # each provide joint >=95% coverage without assuming seat independence.
    radius=math.sqrt(math.log(40)/(2*n))
    hu_lower=max(0.,hu-radius);dealin_upper=min(1.,dealin+radius)
    return {'scope':'simulation','games':2*n,'paired_seeds':n,
        'target_hu_rate':.9,'target_dealin_rate':.25,'hu_rate':hu,'dealin_rate':dealin,
        'hu_gap':max(0.,.9-hu),'dealin_gap':max(0.,dealin-.25),
        'point_targets_met':hu>=.9 and dealin<=.25,
        'conservative_hu_lower':hu_lower,'conservative_dealin_upper':dealin_upper,
        'conservative_targets_met':hu_lower>=.9 and dealin_upper<=.25,
        'method':'Hoeffding bounds on independent paired-seed means; joint >=95% coverage',
        'real_game_verification':False}
