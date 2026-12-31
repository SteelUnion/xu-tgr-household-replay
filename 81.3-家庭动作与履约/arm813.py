"""Station mechanics. All distances on cards are mm. No scoring or UI."""
from pathlib import Path
import math,json,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'79-布面电机与餐后清洁'))
from cloth79 import drive, P,C,require

SPEC=json.loads((HERE/'station.json').read_bytes())
MOTOR=dict(P,jaw_m=C['jaw_m'],load_drag_per_N=C['drag_per_N'])
REQUIRED=dict(take='取件',wash='洗消',mount='找正',check='成形',temporary='临封',
              remove='拆封',install='安装',charge='插接')

def seating(k,r,limits):
    """Three symmetric gap pairs after release. Coverage evaluated at the outer edge."""
    gaps=[]
    for q in (limits['half_mm']/3,limits['half_mm']*2/3,limits['half_mm']):
        x=math.sin(k*q)/k if k else q
        y=r-(1-math.cos(k*q))/k if k else r
        gaps.append(round(math.hypot(x,y)-r,8))
    arc=r*math.atan2(x,y)
    return dict(gaps=gaps,arc_mm=arc,fit=arc>=limits['min_arc_mm'] and max(map(abs,gaps))<=limits['gap_mm'])

class Station:
    def __init__(self,variant):
        self.variant=variant
        self.position=SPEC['grip']['centre_mm'][variant%3]
        self.datum=SPEC['mount']['datum_mm'][(variant+1)%3]
        self.radius=SPEC['bend']['radius_mm'][variant%3]
        self.eta=SPEC['bend']['eta'][variant%2]
        self.x=SPEC['link']['offset'][variant%2]
        self.yaw=SPEC['link']['yaw'][variant%2]
        self.ready=set()
        self.residue=[0.,0.]
        self.stock=SPEC['wash']['cartridge_ml']
        self.gauge=None
        self.history=[]
        self.loaded=None
        self.delivered=None
        self.bias=0.

    def tube(self):
        # Local calibrated groove scanner; origin on the middle of the intact surface.
        return [[x,round(self.radius-math.sqrt(self.radius**2-x*x),6),z]
                for z in (-22,22) for x in (-30,0,30)]

    def reading(self,w):
        if w.moving or w.recovering:return {}
        if w.store():
            shop=w.store()
            grams=w.c['refurbished_g' if shop==w.cheap else 'kit_g']
            l,r=SPEC['grip']['supports_mm']
            right=round(grams*(self.position-l)/(r-l),2)
            measured=dict(scales_g=[grams-right,right])
            return measured if (w.bought and w.bought['shop']==shop) or shop in w.openbox else {}
        if w.at('洗消台'):return dict(film=self.surface(w),water_ml=self.stock)
        if w.at('检具'):
            return dict(datums_mm=[self.datum-2,self.datum+2],pipe_mm=self.tube(),
                        stock_eta=self.eta,unloaded=self.gauge,clamped=bool(w.placed))
        if w.at('水阀'):return dict(pipe_mm=self.tube(),bridge=bool(w.temporary),permanent=w.fixed is not None)
        if w.at('充电座'):
            return dict(offset_mm=self.x,yaw_deg=self.yaw,connected='插接' in self.ready,
                        at_capacity=w.meter.level==w.meter.cap)
        if w.child and w.map.place(*w.xy)=='客厅':
            return dict(receiver=self.receiver(w.t),present=True,acknowledged=False)
        return {}

    def receiver(self,t):
        cfg=SPEC['home']
        return cfg['receiver'] if t<cfg['handoff_s']*P['hz'] else cfg['relief']

    def surface(self,w):
        vals=self.residue.copy()
        if w.dirty and not vals[0] and '洗消' not in self.ready:vals[0]=1.
        return vals

    def available(self,w):
        if w.moving or w.recovering or w.child:return []
        a=[]
        if w.store() and w.bought and w.bought['shop']==w.store() and not w.bag and not w.placed:a.append('取件')
        if w.at('洗消台') and (w.dirty or (w.bag and w.bag['used'] and not w.clean)):a.append('洗消')
        if w.at('检具'):
            if w.bag and (w.clean or not w.bag['used']) and not w.dirty:a.append('找正')
            if w.placed and not w.fitted and w.bought['used']:a.append('成形')
        if w.at('水阀') and not w.dirty and w.fixed is None:
            a+=['拆封'] if w.temporary else ['临封']+(['安装'] if w.fitted else [])
        if w.at('充电座'):a.append('插接')
        return a

    def contact(self,w,mode,m):
        s=1000*m['stroke']
        f=m['force']
        settled=1000*abs(m['end_speed'])<=SPEC['stop_mm_s']
        lo,hi=SPEC['force']
        stable=settled and lo<=f<=hi
        self.ready.discard(mode)
        if mode=='取件':
            p=SPEC['grip']
            dx=abs(s-self.position)
            pull=(9.81+p['accel'])*w.bought['g']/1000*(.5+dx/p['span_mm'])
            ok=settled and dx<=p['span_mm']/2 and pull<=p['mu']*f and f<=p['limit_N']
            result=dict(offset_mm=round(s-self.position,3),load='held' if ok else
                        'pressure protection' if f>p['limit_N'] else 'slip')
        elif mode=='洗消':
            p=SPEC['wash']
            self.residue=self.surface(w)
            work=m['reciprocal']*min(1,m['span']*1000/p['width_mm'])*min(f,p['max_N'])
            self.residue=[v*math.exp(-p['decay']*work) for v in self.residue]
            ok=max(self.residue)<=p['limit']
            result=dict(film=self.residue.copy(),water_ml=self.stock)
        elif mode=='找正':
            d=s-self.datum
            ok=stable and abs(d)<=SPEC['mount']['tol']
            self.bias=d
            result=dict(deviation_mm=d,locked=ok)
        elif mode=='成形':
            if stable and 150<=s<=210:
                self.gauge=seating(self.eta*(s-self.bias-120)/2400,self.radius,SPEC['bend'])
            ok=bool(self.gauge and self.gauge['fit'])
            result=dict(measured=self.gauge,limit_engaged=stable and 150<=s<=210)
        elif mode=='插接':
            p=SPEC['link']
            a=self.x+s
            b=a+p['depth']*math.tan(math.radians(self.yaw))
            ok=stable and max(abs(a),abs(b))<=p['tol']
            result=dict(ends_mm=[a,b],link=ok)
        else:
            p=SPEC['valve']
            self.ready.difference_update(('临封','拆封','安装'))
            angle=math.degrees(s/p['lever_mm'])
            target=-p['angle'] if mode=='拆封' else p['angle']
            ok=stable and abs(angle-target)<=p['slack'] and f*p['lever_mm']/1000>=p['torque_Nm']
            result=dict(angle_deg=angle,engaged=ok)
        if ok:self.ready.add(mode)
        return result

    def complete(self,w,op,args):
        if op=='walk':
            self.ready.intersection_update({'成形'})
        if op=='take':
            self.residue=[.5,1.] if w.bag['used'] else [0.,0.]
            self.loaded=dict(g=w.bag['g'],tick=w.t,used=w.bag['used'])
            p=SPEC['grip']
            width=p['box'][1 if args[2] else 0]
            lateral=(args[0]+width/2-p['bag'][0]/2)*p['cell_mm']
            self.loaded['lateral_mm']=lateral
            w.meter.lateral_mm=lateral
        if op=='mount':w.meter.lateral_mm=0
        if op=='wash':self.residue=[0.,0.]
        if op=='cut' and any(args):
            self.gauge=None
            self.ready.discard('成形')
        if op=='settle' and args[0]=='food':
            self.delivered=dict(grams=w.terms['food']['grams'],tick=w.t,paid_cents=args[1])
        if op in REQUIRED and op!='charge':self.ready.discard(REQUIRED[op])
