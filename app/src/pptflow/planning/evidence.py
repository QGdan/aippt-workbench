"""Resolve explicit claim bindings, bounded arithmetic, and competing factual values."""
import ast
from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
import math
import operator
import re
from ..contracts import ClaimLedger


def calculate(formula,inputs,values):
    ids=re.findall(r'\{([A-Za-z][A-Za-z0-9_.-]*)\}',formula or '')
    if set(ids)!=set(inputs) or not ids:raise ValueError('Formula references must match declared inputs')
    names={id:f'input_{i}' for i,id in enumerate(inputs)}
    expression=re.sub(r'\{([A-Za-z][A-Za-z0-9_.-]*)\}',lambda m:names[m[1]],formula)
    numbers={names[id]:values[id] for id in inputs}
    def evaluate(node):
        if isinstance(node,ast.Constant) and type(node.value) in (int,float):return node.value
        if isinstance(node,ast.Name) and node.id in numbers:return numbers[node.id]
        if isinstance(node,ast.BinOp) and type(node.op) in (ast.Add,ast.Sub,ast.Mult,ast.Div):
            return {ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv}[type(node.op)](evaluate(node.left),evaluate(node.right))
        if isinstance(node,ast.UnaryOp) and type(node.op) in (ast.USub,ast.UAdd):return (-1 if isinstance(node.op,ast.USub) else 1)*evaluate(node.operand)
        raise ValueError('Formula supports only numeric constants, claim references and + - * /')
    try:result=evaluate(ast.parse(expression,mode='eval').body)
    except (SyntaxError,ZeroDivisionError,OverflowError,RecursionError) as exc:raise ValueError('Invalid calculation: '+str(exc)) from exc
    if not math.isfinite(result):raise ValueError('Calculation must be finite')
    return result


def resolve_ledger(spec,ledger):
    ledger=deepcopy(ledger.model_dump(mode='json'));claims={c['claimId']:c for c in ledger['claims']}
    if len(claims)!=len(ledger['claims']):raise ValueError('Duplicate claim ID')
    datasets={d['datasetId']:d for d in spec['datasets']}
    known=[]
    for doc in spec['documents']:
        known.extend(b['locator'] for b in doc['blocks'])
    for data in spec['datasets']:known.extend(data['sourceRefs'])
    normalize=lambda loc:{k:v for k,v in loc.items() if v is not None}
    known=[normalize(loc) for loc in known]
    def located(loc):
        if normalize(loc) not in known:raise ValueError('Evidence locator does not match an imported block/cell: '+loc['sourceId'])
    def unique(locs):
        result=[]
        for loc in locs:
            if normalize(loc) not in [normalize(x) for x in result]:result.append(loc)
        return result
    visiting=set();done=set()
    def resolve(id):
        if id not in claims:raise ValueError('Unknown claim input: '+id)
        if id in visiting:raise ValueError('Calculation dependency cycle: '+id)
        if id in done:return
        visiting.add(id);c=claims[id]
        if len(set(c['inputs']))!=len(c['inputs']):raise ValueError('Duplicate calculation input: '+id)
        if c['datasetBinding']:
            if c['kind']!='fact':raise ValueError('Only facts can bind directly to a dataset')
            binding=c['datasetBinding'];data=datasets.get(binding['datasetId'])
            if not data:raise ValueError('Unknown claim dataset: '+id)
            try:value=data['series'][binding['seriesIndex']]['values'][binding['categoryIndex']]
            except IndexError as exc:raise ValueError('Claim dataset cell outside range: '+id) from exc
            if c['unit']!=data['unit'] or c['period']!=data.get('period'):raise ValueError('Claim unit/period differs from dataset: '+id)
            if c['value'] is not None and not math.isclose(c['value'],value,rel_tol=0,abs_tol=1e-9):raise ValueError('Claim value differs from dataset: '+id)
            if data['synthetic']:
                c.update(status='synthetic',kind='synthetic')
            c['value']=value;c['evidence']=unique(c['evidence']+data['sourceRefs'])
        if c['kind']=='calculation':
            if not c['inputs'] or not c['formula']:raise ValueError('Calculation requires inputs and formula: '+id)
            for dependency in c['inputs']:resolve(dependency)
            values={i:claims[i]['value'] for i in c['inputs']}
            if any(v is None for v in values.values()):raise ValueError('Calculation input lacks numeric value: '+id)
            value=round(calculate(c['formula'],c['inputs'],values),c['precision'])
            if c['value'] is not None and not math.isclose(c['value'],value,rel_tol=0,abs_tol=1e-9):raise ValueError('Claim value differs from formula: '+id)
            c['value']=value;c['evidence']=unique(c['evidence']+[loc for i in c['inputs'] for loc in claims[i]['evidence']])
            c['status']='verified' if all(claims[i]['status']=='verified' and claims[i]['kind'] in ('fact','calculation') for i in c['inputs']) else 'unverified'
        elif c['inputs'] or c['formula']:
            raise ValueError('Only calculations accept inputs/formula: '+id)
        for loc in c['evidence']:located(loc)
        if c['kind']=='fact' and c['status']=='verified':
            if not c['evidence'] or not c['reviewNote'].strip():raise ValueError('Verified fact requires evidence and reviewNote: '+id)
        if c['kind'] in ('assumption','synthetic') and c['status']=='verified':raise ValueError('Assumption/synthetic cannot be verified facts: '+id)
        if c['kind']=='inference' and not c['evidence']:raise ValueError('Inference requires an evidence basis: '+id)
        visiting.remove(id);done.add(id)
    for id in claims:resolve(id)
    groups=defaultdict(list)
    for c in claims.values():
        if c['kind']=='fact' and c['value'] is not None and all(c[k] for k in ('metric','scope','period','unit')):
            groups[tuple(c[k] for k in ('metric','scope','period','unit'))].append(c)
    conflicts=ledger['conflicts']
    if len({c['conflictId'] for c in conflicts})!=len(conflicts):raise ValueError('Duplicate conflict ID')
    for group in groups.values():
        if len({c['value'] for c in group})<2:continue
        ids={c['claimId'] for c in group}
        if not any(set(c['claimIds'])==ids for c in conflicts):
            conflicts.append(dict(conflictId='conflict-'+sha256('|'.join(sorted(ids)).encode()).hexdigest()[:12],
                claimIds=sorted(ids),reason='同指标、范围、报告期和单位下存在不同数值',adoptedClaimId=None,decisionNote=''))
    for conflict in conflicts:
        if any(id not in claims for id in conflict['claimIds']):raise ValueError('Unknown conflict claim')
        for id in conflict['claimIds']:
            if id!=conflict['adoptedClaimId']:claims[id]['status']='disputed'
    # Recompute confidence transitively after conflict detection, including derived totals.
    def confidence(id,stack):
        c=claims[id]
        if c['kind']!='calculation' or c['status']=='disputed':return c['status']
        if id in stack:raise ValueError('Calculation dependency cycle')
        c['status']='verified' if all(confidence(i,stack|{id})=='verified' and claims[i]['kind'] in ('fact','calculation') for i in c['inputs']) else 'unverified'
        return c['status']
    for id in claims:confidence(id,set())
    return ClaimLedger.model_validate(ledger).model_dump(mode='json')
