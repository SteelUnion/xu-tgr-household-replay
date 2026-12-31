"""Numerical fixture. Normal force from a separate clamping drive; sweep from the 73.3 opposed pair."""
import sys,json,math
from pathlib import Path
from copy import deepcopy
ROOT79=Path(__file__).resolve().parent
BASE73=ROOT79.parent/'73.3-双电机控制'
sys.path.insert(0,str(BASE73))
from axis import Axis
C=json.loads((ROOT79/'settings79.json').read_bytes())
P=json.loads((BASE73/'public.json').read_bytes())
del P['target_arc_mm']
ZONES=('墙边','地面','灶面','台沿','餐具')
MODES=ZONES+('翻折','搓洗')
MARKS=('蓝格棉布','橙纹细布')
ZERO=lambda:[0.,0.]
def require(v,why):
    if not v:raise ValueError(why)
def decode(text):
    require(type(text)==str and 1<=len(text)<=320,'invalid program')
    try:
        parts=[list(map(int,p.split(','))) for p in text.split('/')]
        require(1<=len(parts)<=P['max_segments'] and all(len(p)==3 for p in parts),'invalid program')
        return [[(n>0)-(n<0),abs(n),v,t] for n,v,t in parts]
    except (ValueError,TypeError):raise ValueError('invalid program') from None

def drive(n,mv,cmd):
    require(type(n)==type(mv)==int and 1<=n<=P['groups_per_motor'] and 0<=mv<=P['max_mV'],'invalid clamp')
    u=mv/1000
    current=u/P['ohm_per_group']
    force=n*current*P['lever_m']*P['force_N_per_A']/C['jaw_m']
    params=dict(P,viscous_Nm_s=P['viscous_Nm_s']+C['drag_per_N']*force)
    axis=Axis(params,1)
    axis.run(decode(cmd))
    x=[a*P['arm_m'] for a,v in axis.states]
    require(max(map(abs,x))<=C['max_travel_m'],'超出滑台行程')
    path=sum(abs(b-a) for a,b in zip(x,x[1:]))
    clamp=n*(current*u+P['driver_W_per_enabled_group'])*axis.tick/P['hz']
    sweep=sum(r['battery_J'] for r in axis.log)
    return dict(force=force,seconds=axis.tick/P['hz'],ticks=axis.tick,stroke=x[-1],
         span=max(x)-min(x),path=path,reciprocal=max(0.,path-abs(x[-1])),
         end_speed=axis.states[-1][1]*P['arm_m'],clamp_J=clamp,sweep_J=sweep,energy_J=clamp+sweep)

def move(src,dst,fraction):
    for i in range(2):
        v=src[i]*fraction
        src[i]-=v
        dst[i]+=v

def exchange(s,r,pressure_path,coverage):
    grab=-math.expm1(-C['pickup_per_Nm']*pressure_path)*coverage
    give=-math.expm1(-C['return_per_Nm']*pressure_path)*coverage
    for i in range(2):
        flux=grab*s[i]-give*r[i]
        s[i]-=flux
        r[i]+=flux

class Cloth:
    def __init__(self,width):
        self.width=width
        self.faces=[ZERO(),ZERO()]
        self.active=0
        self.wear=0.
        self.folded=False
    def state(self):
        return dict(width_mm=round(1000*self.width),active='AB'[self.active],
                    faces=[[round(x,5) for x in f] for f in self.faces],wear=round(self.wear,5),
                    damaged=self.wear>=1,folded=self.folded)
    def finish(self,mode,m,hand,drain,surface=None):
        F=m['force']
        # Only the path actually executed does work. No dirt is destroyed by the threshold.
        use=m['reciprocal'] if mode=='搓洗' else m['path']
        self.wear+=max(0,(F-C['wear_onset_N'])/C['wear_span_N'])**2*m['path']/C['wear_path_m']
        if self.wear>=1:return '布纤维破损'
        f=self.faces[self.active]
        if mode=='翻折':
            direction=1 if self.active==0 else -1
            if (F>=C['min_grip_N'] and abs(direction*m['stroke']-self.width)<=C['fold_tol_m']
                  and abs(m['end_speed'])<=C['fold_speed_m_s']):
                self.active=1-self.active
                self.folded=True
                return '折边已卡入'
            if abs(m['stroke'])>.5*self.width and F>0:move(f,hand,.1)
            return '折边未卡入'
        if mode=='搓洗':
            # Whole cloth opens in the basin. One water charge includes a final rinse of the grip.
            rate=-math.expm1(-C['rinse_per_Nm']*F*use)
            for part in self.faces+[hand]:
                move(part,drain,rate)
                if rate>0 and sum(part)<=C['rinse_cutoff']:move(part,drain,1.)
            self.folded=False
            self.active=0
            return '已排水'
        require(surface is not None,'missing surface')
        exchange(surface,f,F*use,min(1.,m['span']/C['wipe_span_m']))
        if mode=='餐具':
            # Only the fraction loosened by rubbing is removed in the water stream.
            move(surface,drain,.35*(-math.expm1(-F*use)))
        return '已接触'

class Kit:
    def __init__(self,widths,values):
        self.rags={k:Cloth(v) for k,v in zip(MARKS,widths)}
        self.tag=None
        self.hand=ZERO()
        self.drain=ZERO()
        self.water=0
        self.patches={(side,key):[v,0.] for side,pair in values.items() for key,v in zip(ZONES,pair)}
        self.grease={k:ZERO() for k in ('灶面','台沿','餐具')}
        self.initial=self.balance()
        self.added=0.
    def balance(self):
        things=[self.hand,self.drain,*self.patches.values(),*self.grease.values()]
        for r in self.rags.values():things.extend(r.faces)
        return [sum(x[i] for x in things) for i in (0,1)]
    def conserved(self):
        d,g=self.balance()
        require(abs(d-self.initial[0])<1e-8 and abs(g-self.initial[1]-self.added)<1e-8,'residue mismatch')
    def deposit(self,key,x):
        self.grease[key][1]+=x
        self.added+=x
        self.conserved()
    def state(self):
        return dict(held=self.tag,hand=[round(x,5) for x in self.hand],water_left_ml=C['water_ml']-self.water,
            cloths={k:r.state() for k,r in self.rags.items()})
    def choose(self,tag):
        require(tag in self.rags,'unknown cloth')
        self.tag=tag
    def cost(self,mode):
        return C['rinse_ml'] if mode=='搓洗' else C['dish_ml'] if mode=='餐具' else 0
    def finish(self,mode,m,side):
        require(mode in MODES and self.tag,'missing tool or mode')
        cloth=self.rags[self.tag]
        require(cloth.wear<1,'damaged tool')
        surface=self.patches[(side,mode)] if mode in ZONES[:2] else self.grease.get(mode)
        incoming=surface.copy() if surface is not None else None
        status=cloth.finish(mode,m,self.hand,self.drain,surface)
        if surface is not None and cloth.wear<1 and sum(self.hand)>C['hand_limit']:
            move(self.hand,surface,.2)
        self.conserved()
        return dict(effect=status,before=incoming,after=surface.copy() if surface is not None else None,
                    contact=self.tag,active=cloth.active,wear=cloth.wear)

def risk(profile,seconds,power=1.,headroom=0.):
    """Separate what-if models. Not actual cooker specifications."""
    require(seconds>=0 and 0<=power<=1,'bad heat interval')
    p=C['presets'][profile]
    if profile=='炒锅':
        dose=p['scorch_rate']*seconds*max(0.,power-.5)
        return dict(dose=dose,scorched=dose>=p['limit'])
    excess=max(0.,p['level']+seconds*p['foam_rate']*power-p['capacity']-headroom)
    return dict(overflow=0. if p['guard'] else excess,guard_active=bool(excess and p['guard']))
