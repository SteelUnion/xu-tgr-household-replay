"""Build a host-only physical replay solely from the exam world directory."""
import argparse,json,sys,gzip
from pathlib import Path
from collections import Counter
from exam_clock import events,interactions,read,lines,play,require

def export(world,target):
    rows=events(world)
    effects=Counter(x['kind'] for x in rows)
    by_turn=interactions(world)
    packets={}
    if by_turn:
        packets={f"interaction/{i}":v['receipt'] for i,v in by_turn.items()}
    else:
        for x in rows:
            if x['kind']!='ready':continue
            i=x['ref']
            with gzip.open(world/f'{i:04}.raw.gz') as f:packet=json.load(f)
            png=packet.pop('_png',None)
            payload=[dict(type='text',text=json.dumps(packet,ensure_ascii=False))]
            if png:payload.append(dict(type='image',mimeType='image/png',data=png))
            packets['request/'+str(i)]=dict(content=payload)
    start=lines(world/'timeline.jsonl')[0]
    result=dict(first=start['tick'],hz=start['hz'],mode=start['mode'],events=rows,packets=packets)
    body=json.dumps(result,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<',r'\u003c')
    raw=HTML.replace('DATA_HERE',body).encode()
    if target.exists():require(target.read_bytes()==raw,'replay changed')
    else:
        with target.open('xb') as f:f.write(raw)
    return dict(records=len(rows),kinds=dict(effects),native_interactions=len(by_turn))

HTML="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>家庭连续卷 · 物理时间轴</title>
<style>*{box-sizing:border-box}body{background:#edf3f2;color:#15383e;font:15px/1.65 "Segoe UI","Microsoft YaHei",sans-serif;margin:0}main{max-width:1240px;margin:auto;padding:20px}
h1{font-size:24px;margin:0}p{color:#486068;margin:6px 0 12px}header{display:flex;align-items:center;gap:8px;flex-wrap:wrap}button,select,input{font:inherit;padding:6px 10px;background:white;border:1px solid #c4d5d5;border-radius:6px;color:inherit}button{cursor:pointer}button:hover,.active{background:#d4eeea}
#slider{width:100%;accent-color:#0b766c;margin:12px 0}section{display:grid;grid-template-columns:minmax(310px,34%) 1fr;gap:14px}article,aside{min-width:0;padding:14px;background:white;border-radius:9px}aside{height:65vh;overflow:auto}aside button{display:block;text-align:left;width:100%;margin:0;border:0;padding:5px;font-size:14px}strong{color:#ffd866;background:#133b44;padding:6px 14px;border-radius:6px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.55 Consolas,monospace;max-height:35vh;overflow:auto;background:#f0f5f5;padding:12px}img{max-width:100%}@media(max-width:780px){section{display:block}aside{height:26vh}}</style>
<main><h1>家庭连续卷 · 物理时间轴</h1><p id="summary"></p>
<header><button id="prev">上一事件</button><button id="next">下一事件</button><select id="kind" aria-label="事件类别"></select><input id="search" placeholder="搜任务、操作、行程号"><strong id="clock"></strong></header>
<input id="slider" type="range" min="0" aria-label="物理时间"><section><aside id="items"></aside><article><b id="heading"></b><pre id="fact"></pre><div id="response"></div></article></section>
<p>按物理步排列。同一步中的多条事实保留各自记录，展示顺序不推断因果。重传不重算动作。原始回执在就绪时刻才可查看。管控端回放只读，不触发交易、能耗和二次计分。</p></main>
<script>
const doc=DATA_HERE, $=s=>document.getElementById(s), rows=doc.events, labels={request:'世界请求',effect:'动作判定',ready:'回执就绪',ack:'确认',control:'在途控制',account:'资源账',kitchen_meter:'厨房电表',view:'取景',checkpoint:'检查点',campus:'校园',handover:'交接',available:'开放',clock_advance:'时间推进',interaction:'考试交互',interaction_ready:'交互回执',end:'收卷'};
const counts=k=>rows.filter(e=>e.kind===k).length;
$('summary').textContent=doc.hz+' 步/秒 · '+(doc.mode==='injected'?'注入时钟':'实时时钟')+' · '+counts('request')+' 次世界请求 · '+(counts('interaction')?counts('interaction')+' 次考试交互':'旧档只含世界事实，未补造界面操作。')+' 时间从 13:00 起算。';
const opts=['所有事件',...new Set(rows.map(e=>e.kind))];opts.forEach(k=>{const o=document.createElement('option');o.textContent=labels[k]||k;o.value=k;$('kind').append(o)});
let shown=[],cur=0;
function time(t){return new Date((13*3600+t/doc.hz)*1000).toISOString().slice(11,23)}
function title(e){return time(e.tick)+'　'+labels[e.kind]+' '+(e.args?.action||e.step||e.op||e.job||e.tool||e.ref)}
function draw(i){if(!shown.length)return;cur=Math.max(0,Math.min(i,shown.length-1));let e=shown[cur];$('slider').value=e.tick;$('clock').textContent=time(e.tick)+' · '+e.tick+' 步';
$('heading').textContent=title(e);$('fact').textContent=JSON.stringify(e,null,2);$('response').replaceChildren();
const p=doc.packets[({interaction_ready:'interaction',ready:'request'}[e.kind]||'-')+'/'+e.ref];
for(const b of p?.content||[]){let n=document.createElement(b.type==='image'?'img':'pre');if(b.type==='image'&&b.mimeType==='image/png')n.src='data:image/png;base64,'+b.data;else n.textContent=b.text||'';$('response').append(n)}
const list=$('items');list.querySelector('.active')?.classList.remove('active');list.children[cur].classList.add('active');list.children[cur].scrollIntoView({block:'nearest'})}
function filter(){const k=$('kind').value,q=$('search').value.toLowerCase().trim();shown=rows.filter(e=>(k===opts[0]||k===e.kind)&&JSON.stringify(e).toLowerCase().includes(q));$('items').replaceChildren();$('response').replaceChildren();$('heading').textContent='没有匹配的事件';$('fact').textContent='';$('clock').textContent='';shown.forEach((e,i)=>{const b=document.createElement('button');b.textContent=title(e);b.onclick=()=>draw(i);$('items').append(b)});$('slider').disabled=!shown.length;if(shown.length){$('slider').min=shown[0].tick;$('slider').max=shown[shown.length-1].tick;draw(0)}}
$('kind').onchange=filter;$('search').oninput=filter;$('prev').onclick=()=>draw(cur-1);$('next').onclick=()=>draw(cur+1);
$('slider').oninput=()=>{let i=shown.findIndex(e=>e.tick>Number($('slider').value));draw((i<0?shown.length:i)-1)};filter()
</script></html>"""
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('world',type=Path)
    p.add_argument('target',type=Path)
    args=p.parse_args()
    if (args.world/'timeline.jsonl').is_file() and (args.world/'interruption.json').is_file():
        args.target.parent.mkdir(exist_ok=True)
        print(export(args.world,args.target))
