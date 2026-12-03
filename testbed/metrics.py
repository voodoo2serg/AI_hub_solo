"""Freeze denominators and never turn missing or blocked evidence into PASS."""
import math
THRESHOLDS={'routing':98,'workflow':95,'operations':99,'schema':100}
VALID={'PASS','FAIL','BLOCKED','NOT_RUN'}

def summarize(scenarios,results):
    ids=[s['id'] for s in scenarios]
    if len(set(ids))!=len(ids):raise ValueError('Duplicate scenario ID')
    if set(results)-set(ids):raise ValueError('Unknown scenario result')
    if any(v.get('status') not in VALID for v in results.values()):raise ValueError('Unknown status')
    metrics={}
    for metric,threshold in THRESHOLDS.items():
        eligible=[s['id'] for s in scenarios if metric in s['metrics']]
        evaluated=[k for k in eligible if results.get(k,{}).get('status') in {'PASS','FAIL'}]
        passed=sum(results.get(k,{}).get('status')=='PASS' for k in eligible)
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
