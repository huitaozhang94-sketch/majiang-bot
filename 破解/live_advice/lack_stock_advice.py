"""Display only facts proved by declarations and intervening legal discards."""
from live_advice import lack_stock_bounds


def review(body,response,decider):
    if response.get('action_type')!='discard':
        return response
    analysis=response.get('analysis') or {}
    inventory=analysis.get('wait_inventory') or {}
    waits=inventory.get('waits') or []
    if not waits or inventory.get('reference')=='if_peng_then_discard':
        return response
    try:
        exact=lack_stock_bounds.inspect(body)
    except (ArithmeticError, IndexError, KeyError, TypeError, ValueError):
        return response
    if not exact:
        return response
    previous=analysis.get('exchange_wait_bounds') or {}
    availability=inventory.get('availability') or {}
    inspected=availability.get('tiles') or {}
    retained=dict(inspected)
    constraints={}
    notes=[]
    for w in waits:
        code=decider.MS._label_code(w['tile'])
        row=exact['tiles'].get(code)
        if (row is None or not row['excluded'] or row['unseen']<=0 or row['unseen']!=w['unseen']
                or row['min_wall']>(previous.get(code) or {}).get('wall_max',row['unseen'])):
            if code in inspected and inspected[code].get('text'):
                notes.append(inspected[code]['text'])
            continue
        seats='、'.join(f'P{p}' for p in sorted(row['excluded']))
        exclusion=f'{seats}的暗手可排除这门牌。'
        name=decider.A.human(w['tile'])
        line=f'{name}未见{row["unseen"]}张。{exclusion}'
        if row['min_wall']==row['max_wall']:
            line+=f'其中牌墙确定有{row["min_wall"]}张。'
        elif row['min_wall']:
            line+=f'其中牌墙至少{row["min_wall"]}张。'
        elif code in inspected and inspected[code].get('text'):
            # Keep the existing numerical estimate in the absence of a hard
            # wall bound; the new proof only concerns certain players.
            line=inspected[code]['text']+' '+exclusion
        constraints[code]=dict(row,text=line)
        retained[code]=dict(inspected.get(code) or {},text=line,lack_stock_bound=row)
        notes.append(line)
    if not constraints:
        return response
    old_text=inventory.get('display_text') or ''
    header=old_text.split('\n',1)[0] if old_text else ('听口共%d张公开未见。'%inventory.get('total_unseen',0))
    if any(code not in retained or not retained[code].get('text') for code in
           (decider.MS._label_code(w['tile']) for w in waits)):
        # The original explanation can carry wait details that lack per-tile
        # rows. Keep it in full and append the additional verified constraints.
        text='\n'.join([old_text,*(r['text'] for r in constraints.values())]).strip()
    else:
        text='\n'.join([header,*notes])
    updated=dict(inventory,lack_stock_bounds=constraints,display_text=text,
                 availability=dict(availability,tiles=retained,text='\n'.join(notes)))
    return dict(response,analysis=dict(analysis,wait_inventory=updated))
