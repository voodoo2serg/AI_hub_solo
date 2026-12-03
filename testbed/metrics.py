"""Freeze denominators and never turn missing or blocked evidence into PASS."""
import math
THRESHOLDS={'routing':98,'workflow':95,'operations':99,'schema':100}
VALID={'PASS','FAIL','BLOCKED','NOT_RUN'}

def summarize(scenarios,results):
    ids=[s['id'] for s in scenarios]
    if len(set(ids))!=len(ids):raise ValueError('Duplicate scenario ID')
    if set(results)-set(ids):raise ValueError('Unknown scenario result')
    if any(v.get('status') not in VALID for v in results.values()):raise ValueError('Unknown status')
    byid={s['id']:s for s in scenarios}
    for key,result in results.items():
        verdicts=result.get('metrics',{})
        if not isinstance(verdicts,dict) or set(verdicts)-set(byid[key]['metrics']):raise ValueError('Unknown or inapplicable metric')
        if any(v not in VALID for v in verdicts.values()):raise ValueError('Unknown metric status')
    metrics={}
    for metric,threshold in THRESHOLDS.items():
        eligible=[s['id'] for s in scenarios if metric in s['metrics']]
        def verdict(key):
            result=results.get(key,{})
            return result.get('metrics',{}).get(metric,'NOT_RUN') if result.get('status') in {'PASS','FAIL'} else 'NOT_RUN'
        evaluated=[k for k in eligible if verdict(k) in {'PASS','FAIL'}]
        passed=sum(verdict(k)=='PASS' for k in eligible)
        complete=bool(eligible) and len(evaluated)==len(eligible)
        metrics[metric]={'denominator':len(eligible),'evaluated':len(evaluated),'passed':passed,
          'min_pass':math.ceil(threshold*len(eligible)/100),'percent':100*passed/len(eligible) if complete else None,
          'status':('PASS' if passed*100>=threshold*len(eligible) else 'FAIL') if complete else 'NOT_RUN'}
    complete=bool(ids) and all(results.get(k,{}).get('status') in {'PASS','FAIL'} for k in ids)
    critical=sum(int(results.get(k,{}).get('critical_violations',0)) for k in ids)
    if critical<0 or any(not isinstance(v.get('critical_violations',0),int) or v.get('critical_violations',0)<0 for v in results.values()):raise ValueError('Invalid violation count')
    return {'metrics':metrics,'critical_violations':critical,'complete':complete,
      'metrics_passed':complete and critical==0 and all(m['status']=='PASS' for m in metrics.values()),
      'release_authorized':False}
