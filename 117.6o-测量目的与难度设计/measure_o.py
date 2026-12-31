"""Offline diagnostics only. No candidate identity, response times or cohort extrema set anchors."""
from fractions import Fraction
from collections import Counter
from math import isfinite

def percentage(hits,opportunities):
    if type(hits)!=int or type(opportunities)!=int or not 0<=hits<=opportunities:
        raise ValueError('invalid evidence counts')
    return None if not opportunities else float(Fraction(100*hits,opportunities))

def score_cost(actual,lower,upper,*,eligible,certified):
    """All quantities in a declared lowest integer unit, lower is better."""
    if not eligible:return dict(score=None,reason='unmatched_or_ineligible')
    if not certified:return dict(score=None,reason='unproven_bounds')
    if not all(type(v) is int for v in (actual,lower,upper)) or not lower<=actual<=upper:
        raise ValueError('review domain and units, never clip')
    if lower==upper:return dict(score=None,reason='constant')
    return dict(score=percentage(upper-actual,upper-lower),reason='within_domain')

def summarize(rows):
    result={}
    keys=set()
    for r in rows:
        key=r['unit'],r['metric']
        if key in keys:raise ValueError('duplicate opportunity')
        keys.add(key)
        allowed=('pass','fail','not_offered','not_triggered','technical','unknown','alternative')
        if r['status'] not in allowed or (r['status'] in ('pass','fail')) is not r['eligible']:
            raise ValueError('eligibility mismatch')
        result.setdefault(r['metric'],Counter())[r['status']]+=1
    report={}
    for k,c in result.items():
        n=c.total()
        count=c['pass']+c['fail']
        report[k]=dict(statuses=dict(c),units=n,hits=c['pass'],eligible=count,
                     opportunity_share_pct=percentage(count,n),conditional_pct=percentage(c['pass'],count))
    return report

def dimensions(records,policy):
    """A single autonomous system in one prespecified stratum. No crossing sessions or policies."""
    if not records:raise ValueError('no records')
    for field in ('system_id','stratum','version','channel','deployment'):
        if len({r[field] for r in records})!=1 or not records[0][field]:
            raise ValueError('unmatched '+field)
    if not all(r['source']=='autonomous' for r in records):raise ValueError('controls are separate')
    if not set(r['metric'] for r in records)<=set(policy['controls']['dimensions']):
        raise ValueError('undeclared metric')
    summaries=summarize(records)
    panel={}
    for dim,metrics in policy['dimensions'].items():
        values=[summaries.get(name,{}).get('conditional_pct') for name in metrics]
        panel[dim]=None if None in values else sum(values)/len(values)
    return dict(observed=summaries,diagnostic_0_100=panel,admission=None)

def dominant(a,b):
    """Comparable groups only. Lower costs preferred. No implicit weights."""
    if set(a)!=set(b) or not a or any(type(x) not in (int,float) or not isfinite(x) for x in (*a.values(),*b.values())):
        raise ValueError('incomparable cost vectors')
    return all(a[k]<=b[k] for k in a) and any(a[k]<b[k] for k in a)

def common(rows):
    if not rows:raise ValueError('no tested conditions')
    return sorted(set.intersection(*(set(x) for x in rows)))

def online_possible(info_sets):
    """Single irrevocable choice after the last allowed observation, not an arbitrary planner."""
    if not info_sets:raise ValueError('no alternatives')
    return all(common(feasible) for feasible in info_sets.values())
