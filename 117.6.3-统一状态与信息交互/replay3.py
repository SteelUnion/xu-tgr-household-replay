"""Physical replay with stable same-tick ordering. Requires only world/, never DSH."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'117.6.1-持续感知与控制'))
import exam_clock as old
import replay_clock as ui
from types import FunctionType

def events(world):
    base=old.events(world)
    tail=old.read(world/'interruption.json')['observed_tick']
    # Preserve raw account sequence, including zero-duration changes on the same tick.
    for e in base:
        if e['kind']=='account':e['account_seq']=e['ref']
    for x in old.lines(world/'projection.jsonl'):
        if tail is not None and x['tick']>tail:continue
        row=dict(x,ref=x['order'],source_order=len(base))
        base.append(row)
        if x['kind']=='subtitle':
            for kind,t in [('fade',x['fade']),('expiry',x['until'])]:
                if tail is None or t<=tail:
                    base.append(dict(kind=kind,tick=t,ref=x['order'],speaker=x['speaker'],source_order=len(base)))
    def key(e):
        # Raw movements precede the user-facing outcome and visible receipt at that tick.
        priority={'account':1,'kitchen_meter':1,'outcome':2,'subtitle':3,'navigation':3,
                  'bag_view':3,'ready':4,'interaction_ready':4,'ack':5,'end':9}.get(e['kind'],0)
        return e['tick'],priority,e['source_order']
    result=sorted(base,key=key)
    for i,item in enumerate(result):item['source_order']=i
    return result

HTML=ui.HTML.replace('labels={request:',"labels={outcome:'任务结果',subtitle:'字幕出现',fade:'开始淡出',expiry:'字幕结束',query:'查阅请求',navigation:'查阅页面',bag_view:'物品读数',request:")
export=FunctionType(ui.export.__code__,dict(vars(ui),events=events,HTML=HTML))
if __name__=='__main__':
    source,target=map(Path,sys.argv[1:])
    if (source/'timeline.jsonl').is_file() and (source/'interruption.json').is_file():
        target.parent.mkdir(exist_ok=True,parents=True)
        print(export(source,target))
