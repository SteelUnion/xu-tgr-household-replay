"""Explicitly paired comparisons. No attempt to construct model samples from the development runs."""
from collections import Counter,defaultdict
from fractions import Fraction
from measure_o import percentage

KEYS=('version','metric','stratum','channel','deployment')
KNOWN={'pass','fail'}
STATES=KNOWN|{'not_offered','not_triggered','alternative','unknown','technical'}

def paired(records):
    """One row per preassigned matched trial, including missed opportunities and technical exits."""
    if not records:raise ValueError('no assigned cases')
    for field in (*KEYS,'system_a','system_b'):
        if len({r[field] for r in records})!=1 or not records[0][field]:
            raise ValueError('incomparable '+field)
    if records[0]['system_a']==records[0]['system_b']:raise ValueError('same system')
    totals=Counter()
    strata=defaultdict(lambda:defaultdict(list))
    ids=set()
    reasons=Counter()
    for r in records:
        if r['source']!='autonomous':raise ValueError('wrong source')
        unit=r['family'],r['case'],r['repeat']
        if unit in ids:raise ValueError('duplicate comparison')
        ids.add(unit)
        left,right=r['a'],r['b']
        if left not in STATES or right not in STATES:raise ValueError('unknown outcome')
        reasons[left+' / '+right]+=1
        eligible=left in KNOWN and right in KNOWN
        if not eligible:
            totals['missing_both' if left not in KNOWN and right not in KNOWN else
                   'missing_a' if left not in KNOWN else 'missing_b']+=1
            continue
        diff=int(left=='pass')-int(right=='pass')
        totals['a_only' if diff>0 else 'b_only' if diff<0 else 'both_pass' if left=='pass' else 'both_fail']+=1
        strata[r['family']][r['case']].append(diff)
    def avg(values):return sum(values,Fraction())/len(values)
    groups=[avg([avg(rep) for rep in by_case.values()]) for by_case in strata.values()]
    n=sum(totals[k] for k in ('a_only','b_only','both_pass','both_fail'))
    return dict(assigned=len(ids),matched=n,matched_pct=percentage(n,len(ids)),counts=dict(totals),
            outcomes=dict(reasons),assigned_families=len({k[0] for k in ids}),matched_families=len(groups),
            delta_matched_pp=None if not n else 100*(totals['a_only']-totals['b_only'])/n,
            delta_equal_family_pp=float(100*avg(groups)) if groups else None,
            inferential_result=None)
