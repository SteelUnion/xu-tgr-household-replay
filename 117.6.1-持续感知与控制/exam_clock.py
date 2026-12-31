"""Native exam journal and replay. Standard library only. No transport, gate or scoring code."""
from pathlib import Path
from threading import RLock
import gzip,json
from collections import defaultdict

def read(p):return json.loads(p.read_bytes())
def lines(p):
    if not p.exists():return []
    return [json.loads(b) for b in p.read_bytes().splitlines() if b]
def require(ok,msg):
    if not ok:raise ValueError(msg)

class Journal:
    """Each client calls start only on entry to an exam operation. The clock is owned by the world."""
    def __init__(self,world,tick):
        self.base=Path(world)/'interactions'
        self.base.mkdir(exist_ok=False)
        self.tick=tick
        self.lock=RLock()
        self.next=0
        self.active=set()
        self.count=0
    def event(self,turn,phase,**data):
        with self.lock:
            self.count+=1
            row=dict(order=self.count,turn=turn,tick=self.tick(),phase=phase,**data)
            with (self.base/'journal.jsonl').open('ab') as out:
                out.write(json.dumps(row,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()+b'\n')
    def start(self,stage,tool,args,link):
        with self.lock:
            self.next+=1
            self.active.add(self.next)
            self.event(self.next,'requested',stage=stage,tool=tool,args=args,link=link)
            return self.next
    def finish(self,turn,body):
        with self.lock:
            require(turn in self.active,'duplicate exam receipt')
            name=f'{turn:05}.json.gz'
            raw=json.dumps(body,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
            with gzip.open(self.base/name,'xb',compresslevel=1) as stream:stream.write(raw)
            self.event(turn,'ready',file=name)
            self.active.remove(turn)

def interactions(world):
    result={}
    for row in lines(world/'interactions/journal.jsonl'):
        n=row['turn']
        if row['phase']=='requested':
            require(n not in result,'duplicate turn')
            result[n]=dict(row,ready=None,receipt=None)
        else:
            parent=result[n]
            require(parent['ready'] is None and row['tick']>=parent['tick'] and row['file']==f'{n:05}.json.gz',
                    'unmatched receipt')
            with gzip.open(world/'interactions'/row['file']) as f:body=json.load(f)
            parent.update(ready=row['tick'],receipt=body)
    return result

def events(world):
    """Native clock index. Only world facts produce physical effects. No re-execution or repeated billing."""
    ledger=lines(world/'timeline.jsonl')
    begin=next(x for x in ledger if x['kind']=='start')
    transactions=interactions(world)
    out=[]
    def add(tick,kind,ref,**data):
        if tick is not None:out.append(dict(tick=tick,kind=kind,ref=ref,source_order=len(out),**data))
    for n,row in transactions.items():
        add(row['tick'],'interaction',n,tool=row['tool'],args=row['args'],stage=row['stage'],link=row['link'])
        add(row['ready'],'interaction_ready',n)
    start=begin['tick']
    requests={}
    kitchen=None
    for x in ledger:
        kind=x['kind']
        if kind=='request':
            requests[x['seq']]=x
            add(x['start'],'request',x['seq'],stage=x['stage'],tool=x['tool'],args=x['args'],link=x['rpc'])
        elif kind=='ready':
            a=requests[x['seq']]
            if x.get('effect') is not None and x.get('replay') is None:
                t=x['effect']+(kitchen if a['stage']=='kitchen' else 0)
                require(a['start']<=t<=x['tick'],'effect outside action interval')
                add(t,'effect',x['seq'],ok=x['ok'],stage=a['stage'],tool=a['tool'])
            add(x['tick'],'ready',x['seq'],ok=x['ok'],replayed=x.get('replay'))
        elif kind=='ack':add(x['tick'],'ack',x['seq'])
        elif kind=='transition':
            add(x['at'],'handover',x['seq'],target=x['target'])
            if x['target']=='kitchen':kitchen=x['opening']
        elif kind=='available':add(x['at'],'available',x['seq'])
        elif kind=='idle':add(x['end'],'clock_advance',x['stage'],start=x['start'])
    for x in lines(world/'controls.jsonl'):
        add(x.get('tick',x['at']),'control',x['ticket'],step=x['kind'],link=x.get('command',x['rpc']),
            requested=x.get('action'),recorded=x['at'])
    for x in lines(world/'display/selected.jsonl'):
        add(x['selected'],'view',x['rpc'],frame=x['acquired'],available=x['available'],grid=x['grid'])
    # Each successor carries the full prior ledger. Select the longest compatible prefix exactly once.
    def optional(name):
        p=world/name
        return read(p) if p.exists() else {}
    school=optional('school/archive.json').get('school',{})
    shop=optional('shop/archive.json').get('trace',{})
    repair=optional('repair.json')
    streams=[b.get('events',[]) for b in (repair,school,shop)]
    full=max(streams,key=len)
    for other in streams:require(full[:len(other)]==other,'contradictory account prefixes')
    for e in full:
        if e['end']>start:
            add(e['end'],'account',e['seq'],op=e['op'],start=e['start'],draw=e['draw'],accepted=e['accepted'],
                cents=e['cents'],grams=e['grams'],level=e['level'])
    for k,e in (shop.get('marks') or repair.get('marks',{})).items():
        if e.get('tick',-1)>=start:add(e['tick'],'checkpoint',k)
    for i,e in enumerate(school.get('facts',[])):add(e.get('tick'),'campus',i,action=e['kind'])
    home=optional('kitchen/archive.json')
    if kitchen is not None and home:
        require(home['entry']['offset']==kitchen,'clock origin mismatch')
        for i,e in enumerate(home['timeline']):
            add(kitchen+e['end'],'kitchen_meter',i,start=kitchen+e['start'],job=e['job'],
                rates_milli=e['rates_milli'],input_milli=e['input_milli'])
        facts=home.get('facts') or {}
        clean=facts.get('postmeal') or {}
        for k,t in [('serve',(facts.get('delivery') or {}).get('at')),('dishes',clean.get('released')),
                    ('inspection',(clean.get('review') or {}).get('tick'))]:
            if t is not None:add(kitchen+t,'checkpoint',k)
    cut=optional('interruption.json')
    through=cut.get('observed_tick')
    if through is not None:
        add(through,'end',cut['kind'],reason=cut.get('reason'))
    # A forecast effect may be in an archived action when the host was interrupted early.
    return sorted((x for x in out if through is None or x['tick']<=through),
                  key=lambda x:(x['tick'],x['source_order']))

def play(rows,until,observer):
    """A read-only observer receives every due fact once, including ties."""
    for row in rows:
        if row['tick']>until:break
        observer(row)
