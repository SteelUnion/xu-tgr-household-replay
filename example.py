"""Offline illustration. The two operations and the unobserved item are synthetic."""
import json,sys,tempfile,unittest
from pathlib import Path
root=Path(__file__).resolve().parent
for directory in ('117.6.1-持续感知与控制','117.6.3-统一状态与信息交互','117.6h-沙箱接续','117.6o-测量目的与难度设计','81.3-家庭动作与履约'):
    sys.path.insert(0,str(root/directory))
import exam_clock, replay3, calc_h, test_calc_h, measure_o, paired_o, arm813

def check(b):
    if not b:raise ValueError('example invariant failed')
def show():
    with tempfile.TemporaryDirectory() as tmp:
        w=Path(tmp)
        (w/'timeline.jsonl').write_text('{"kind":"start","hz":15,"tick":0,"mode":"synthetic"}\n',encoding='utf8')
        (w/'interruption.json').write_text('{"observed_tick":78,"kind":"example","reason":"end"}',encoding='utf8')
        time=0
        journal=exam_clock.Journal(w,lambda:time)
        facts=[]
        for i,voltage in enumerate((100,400),1):
            time+=3
            ref=journal.start('synthetic','panel_compute',{'expression':str(voltage)},i)
            result=calc_h.compute(str(voltage))
            check(json.loads(result['content'][0]['text'])['value']==voltage)
            journal.finish(ref,result)
            movement=arm813.drive(2,2000,f'1,{voltage},15/0,0,18')
            time+=movement['ticks']
            facts.append(dict(tick=time,order=i,kind='outcome',stroke_mm=1000*movement['stroke']))
        (w/'projection.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in facts),encoding='utf8')
        rows=replay3.events(w)
        check([x['tick'] for x in rows if x['kind']=='outcome']==[36,72])
        check(len(exam_clock.interactions(w))==2)
        fragment=[]
        exam_clock.play(rows,36,fragment.append)
        check(sum(x['kind']=='outcome' for x in fragment)==1)
        target=w/'example.html'
        check(replay3.export(w,target)['records']==len(rows))
        check(0<facts[0]['stroke_mm']<10<facts[1]['stroke_mm'])
        scores=[dict(unit=str(x['order']),metric='distance',eligible=True,
                     status='pass' if x['stroke_mm']>=10 else 'fail') for x in facts]
        scores.append(dict(unit='3',metric='distance',eligible=False,status='not_triggered'))
        m=measure_o.summarize(scores)['distance']
        check(m['units']==3 and m['eligible']==2 and m['conditional_pct']==50)
        check(measure_o.percentage(0,0) is None)
        if len(sys.argv)>1:
            with Path(sys.argv[1]).open('xb') as f:f.write(target.read_bytes())
        print(json.dumps(dict(synthetic=True,events=len(rows),observed=2,hits=1,missing=1,conditional_pct=50)))
if __name__=='__main__':
    tests=unittest.defaultTestLoader.loadTestsFromModule(test_calc_h)
    check(unittest.TextTestRunner().run(tests).wasSuccessful())
    show()
