"""Private mechanics. No displacement command or automatic positioning."""
from math import exp,expm1,log
def constants(p,gain):
    return (p['arm_inertia_kg_m2']+p['payload_kg']*p['arm_m']**2,
            p['lever_m']*p['force_N_per_A']*gain)

def pulse(p,gain,state,cmd):
    # Signed velocity for a horizontal pivot. Only one bank powered at a time.
    th,w=state
    side,n,mv,ticks=cmd
    J,k=constants(p,gain)
    R=p['ohm_per_group']
    b=p['viscous_Nm_s']
    T=ticks/p['hz']
    V=mv/1000
    lam=(b+n*k*k/R)/J
    steady=side*n*k*V/(R*J*lam)
    tail=w-steady
    dw=-expm1(-lam*T)
    end=w-tail*dw
    turn=steady*T+tail*dw/lam
    # i(t) = a + c exp(-lam t) for each parallel group.
    a=(V-side*k*steady)/R
    c=-side*k*tail/R
    def charge(t):return a*t-c*expm1(-lam*t)/lam
    def amp(t):return a+c*exp(-lam*t)
    i0,i1=amp(0),amp(T)
    signed=n*V*charge(T)
    # No recharge. Returned electrical energy goes to a dump resistor.
    drawn=max(0,signed)
    if i0*i1<0:
        zero=-log(-a/c)/lam
        prefix=n*V*charge(zero)
        drawn=max(0,prefix)+max(0,signed-prefix)
    dump=drawn-signed
    driver=n*T*p['driver_W_per_enabled_group']
    copper=n*R*(a*a*T+2*a*c*dw/lam+c*c*(-expm1(-2*lam*T))/(2*lam))
    drag=b*(steady*steady*T+2*steady*tail*dw/lam+tail*tail*(-expm1(-2*lam*T))/(2*lam))
    kinetic=J*(end**2-w**2)/2
    if abs(signed-copper-drag-kinetic)>1e-10:raise ArithmeticError('energy balance')
    return (th+turn,end),dict(battery_J=drawn+driver,copper_J=copper,driver_J=driver,
        dump_J=dump,drag_J=drag,delta_kinetic_J=kinetic,peak_total_A=n*max(abs(i0),abs(i1)),
        start_torque_Nm=side*n*k*i0,end_torque_Nm=side*n*k*i1)

class Axis:
    def __init__(self,p,gain):
        if not p['coupling_bounds'][0]<=gain<=p['coupling_bounds'][1]:raise ValueError('coupling')
        self.p=dict(p)
        self.gain=gain
        self.states=[(0.,0.)]
        self.log=[]
    @property
    def tick(self):return len(self.states)-1
    def run(self,program):
        if type(program) not in (list,tuple) or not 1<=len(program)<=self.p['max_segments']:
            raise ValueError('invalid program')
        for q in program:
            if type(q) not in (list,tuple) or len(q)!=4 or not all(type(v)==int for v in q):
                raise ValueError('expected direction, groups, mV, ticks')
            side,n,mv,t=q
            if not (1<=t<=self.p['max_ticks_segment'] and ((side,n,mv)==(0,0,0) or
               (side in (-1,1) and 1<=n<=self.p['groups_per_motor'] and 0<=mv<=self.p['max_mV']))):
                raise ValueError('command outside ratings')
        for side,n,mv,t in program:
            start=self.tick
            cmd=(side,n,mv,t)
            end,info=pulse(self.p,self.gain,self.states[-1],cmd)
            for i in range(1,t):
                x,_=pulse(self.p,self.gain,self.states[start],(side,n,mv,i))
                self.states.append(x)
            self.states.append(end)
            self.log.append(dict(start=start,finish=self.tick,command=cmd,**info))
    def sample(self):
        at=self.tick-self.p['lag_ticks']
        if at<0:return None
        x,v=self.states[at]
        def rounded(z,r):return round(z*1000*self.p['arm_m']/r)*r
        return dict(acquired=at,read=self.tick,arc_mm=rounded(x,self.p['position_resolution_mm']),
                    speed_mm_s=rounded(v,self.p['speed_resolution_mm_s']))
    def audit(self):
        x,v=[a*1000*self.p['arm_m'] for a in self.states[-1]]
        miss=x-self.p['target_arc_mm']
        return dict(tick=self.tick,error_mm=miss,speed_mm_s=v,
            accepted=abs(miss)<=self.p['position_tol_mm'] and abs(v)<=self.p['speed_tol_mm_s'],
            battery_J=sum(s['battery_J'] for s in self.log))
