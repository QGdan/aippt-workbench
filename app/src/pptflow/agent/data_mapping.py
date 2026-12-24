"""Let the model select source cells; read every actual value deterministically."""
from copy import deepcopy
from hashlib import sha256 as hash_bytes
import json,re,math
from pathlib import Path
from unicodedata import normalize
from pydantic import Field
from ..contracts import Model,Id,Dataset,load_project,contained
from ..runtime import write_json,read_json,sha256
from ..ingest.tabular import read_tables,numeric
from ..agent.mutation import commit_project


class CellMap(Model):
    sourceId:Id
    sheet:str|None=None
    headerRow:int=Field(default=1,ge=1)
    firstDataRow:int=Field(ge=2)
    lastDataRow:int=Field(ge=2)
    categoryColumn:int=Field(ge=1)
    valueColumns:list[int]=Field(min_length=1,max_length=12)
    unit:str=Field(default='',description='Exact complete source unit from each selected header, e.g. 万元; omit if not explicit.')
    targetUnit:str|None=Field(default=None,exclude_if=lambda value:value is None,description='Optional explicit conversion within supported currency or count units. Values and labels are converted together; % and 百分点 cannot be interchanged.')
    period:str|None=None


class Mappings(Model):
    datasets:list[CellMap]=Field(default_factory=list,max_length=20)


def header_unit(header):
    value = normalize('NFKC',header).strip()
    suffix = re.search(r'\(([^()]+)\)$',value)
    if suffix: return suffix.group(1).strip()
    known = ('人民币万元','亿元','万元','千元','元','百分点','%','万人次','人次','万人','人','万份','千份','份','万件','件')
    for unit in known:
        if value == unit: return unit
        if value.endswith(unit):
            prefix = value[:-len(unit)]
            if prefix.endswith(('金额','预算','费用','成本','额度','支出','收入','数量','人数','计数','/',' ')):
                return unit
    return ''


def resolve_map(selection,source,tables,index,*,strict=True,normalize_label=False):
    from openpyxl.utils.cell import get_column_letter
    table=next((t for t in tables if t['sheet']==selection.sheet),None)
    if table is None:raise ValueError('数据映射引用了不存在的工作表')
    rows=table['rows'];columns=[selection.categoryColumn,*selection.valueColumns]
    if table['formulas'] or table['mergedCells']:raise ValueError('含公式或合并单元格的表先保留原文，不能自动当作纯数值集')
    if selection.lastDataRow>len(rows) or selection.firstDataRow>selection.lastDataRow or selection.headerRow>=selection.firstDataRow:raise ValueError('数据行范围不合法')
    if len(set(columns))!=len(columns) or min(columns)<1 or any(max(columns)>len(row) for row in rows[selection.headerRow-1:selection.lastDataRow]):raise ValueError('数据列范围不合法')
    selected=rows[selection.firstDataRow-1:selection.lastDataRow];headers=rows[selection.headerRow-1]
    categories=[str(row[selection.categoryColumn-1] or '') for row in selected]
    if len(set(categories))!=len(categories) or any(not v.strip() for v in categories):raise ValueError('分类缺失或重复，需要明确的聚合口径')
    if strict:
        # Use the same complete suffix as native-table verification. A whole
        # header supplied as unit is a label, not a reason to rescale values.
        labels=[str(headers[c-1] or '').strip() for c in selection.valueColumns]
        if normalize_label and selection.unit and not selection.targetUnit and all(label==selection.unit for label in labels):
            unit=header_unit(selection.unit)
            if unit:selection=selection.model_copy(update={'unit':unit})
        def header_units(header):
            value=str(header or '').strip().replace('（','(').replace('）',')')
            parts=[x.strip() for x in re.findall(r'\(([^()]*)\)',value)]
            accepted=set(parts)|({value} if value else set())
            # Existing conversions rewrite parenthesized or standalone units only.
            if not selection.targetUnit and (suffix:=header_unit(value)):accepted.add(suffix)
            return accepted
        if selection.unit and any(selection.unit not in header_units(headers[c-1]) for c in selection.valueColumns):
            raise ValueError('单位必须与实际数值列的完整单位完全一致；不得将万元当成元、百分比当成百分点或千份当成份')
        if selection.targetUnit and not selection.unit:raise ValueError('显式换算需要先提供来源列完整单位')
    elif selection.unit and any(selection.unit not in str(headers[c-1] or '') for c in selection.valueColumns):raise ValueError('单位必须来自实际数值列标题且一致；实际列标题：'+', '.join(str(headers[c-1]) for c in selection.valueColumns)+'。标题没有单位时请省略unit，并在图表文字中说明。')
    if selection.period and not any(selection.period==str(v) for row in rows for v in row):raise ValueError('报告期必须来自实际单元格')
    period_column=next((c for c in range(min(map(len,selected))) if all(str(row[c] or '')==selection.period for row in selected)),None) if selection.period else None
    if selection.period and period_column is None:raise ValueError('只有选中行共享同一报告期列时才能设置全局报告期；否则使用null')
    refs=[dict(sourceId=source['sourceId'],sheet=selection.sheet,cell=f'{get_column_letter(c)}{selection.firstDataRow}:{get_column_letter(c)}{selection.lastDataRow}') for c in columns]
    refs.extend(dict(sourceId=source['sourceId'],sheet=selection.sheet,cell=f'{get_column_letter(c)}{selection.headerRow}') for c in selection.valueColumns)
    if period_column is not None:refs.append(dict(sourceId=source['sourceId'],sheet=selection.sheet,cell=f'{get_column_letter(period_column+1)}{selection.firstDataRow}:{get_column_letter(period_column+1)}{selection.lastDataRow}'))
    series=[dict(name=str(headers[c-1]),values=[numeric(row[c-1],get_column_letter(c)+str(selection.firstDataRow+i)) for i,row in enumerate(selected)]) for c in selection.valueColumns]
    output_unit=selection.unit
    if strict and selection.targetUnit and selection.targetUnit!=selection.unit:
        units={'元':('currency',1),'千元':('currency',1000),'万元':('currency',10000),'亿元':('currency',100000000),
               '份':('count',1),'千份':('count',1000),'万份':('count',10000)}
        old=units.get(selection.unit);new=units.get(selection.targetUnit)
        if not old or not new or old[0]!=new[0]:raise ValueError('单位口径不支持此显式换算，百分比和百分点不可互换')
        factor=old[1]/new[1]
        for item in series:
            item['values']=[v*factor for v in item['values']]
            if not all(math.isfinite(v) for v in item['values']):raise ValueError('单位换算结果超出可表示范围')
            label=item['name']
            if label.strip()==selection.unit:item['name']=selection.targetUnit
            else:
                pattern=r'([（(])\s*'+re.escape(selection.unit)+r'\s*([）)])'
                item['name']=re.sub(pattern,lambda match:match.group(1)+selection.targetUnit+match.group(2),label)
        output_unit=selection.targetUnit
    synthetic=any(word in source['origin'] for word in ('演示','合成','synthetic'))
    ident='data_'+source['sourceId']+'_'+str(index)
    if strict:
        version=source.get('sha256')
        if not version:raise ValueError('数据源缺少可核验的内容版本')
        selection_key=selection.model_dump(mode='json')
        if selection_key.get('targetUnit')==selection.unit:selection_key.pop('targetUnit')
        key=dict(sourceId=source['sourceId'],sourceSha256=version,selection=selection_key)
        ident='data_'+hash_bytes(json.dumps(key,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:32]
    return Dataset.model_validate(dict(datasetId=ident,categories=categories,categoryLabel=str(headers[selection.categoryColumn-1]),series=series,unit=output_unit,period=selection.period,synthetic=synthetic,sourceRefs=refs)).model_dump(mode='json')


def register(ctx,invoke,folder):
    sources={s['sourceId']:s for s in ctx.spec['sources'] if Path(s['path']).suffix.lower() in ('.csv','.xlsx')}
    existing={r['sourceId'] for d in ctx.spec['datasets'] for r in d['sourceRefs']}
    tables={id:read_tables(contained(ctx.root,s['path'])) for id,s in sources.items() if id not in existing}
    if not tables:return
    def candidate():
        context=dict(goal=ctx.request.goal,tables=tables)
        value=Mappings.model_validate(invoke(ctx,'Return Mappings JSON selecting usable rectangular numeric datasets from the exact source cells. Use 1-based row/column numbers, retain original sheet names (CSV sheet=null). Category cells must be nonempty and unique. Value columns contain pure numeric values. Units must occur in every selected value-column header; use empty unit when unspecified, never infer. Period may be null; if specified it must exist verbatim in a cell. Skip formula/merged-cell/non-numeric tables rather than invent numbers. Do not return actual data values, only source cell selections.',context,Mappings.model_json_schema(),folder/'model'))
        datasets=[]
        for index,mapping in enumerate(value.datasets,1):
            if mapping.sourceId not in tables:raise ValueError('数据映射只能引用当前源表')
            source=sources[mapping.sourceId];actual=sha256(contained(ctx.root,source['path']))
            if source.get('sha256') and source['sha256'].lower()!=actual:raise ValueError('数据源内容与登记版本不一致')
            datasets.append(resolve_map(mapping,{**source,'sha256':actual},tables[mapping.sourceId],index,strict=True))
        write_json(folder/'datasets.json',datasets);return dict(path=str(folder/'datasets.json'))
    saved=ctx.step('native-data-map','识别真实表格数据与来源单元格',candidate,lambda r:[Path(r['path'])])
    datasets=read_json(saved['path'])
    if not datasets:return
    def publish():
        spec=load_project(ctx.root).model_dump(mode='json');value=deepcopy(spec);known={d['datasetId'] for d in value['datasets']}
        value['datasets'].extend(d for d in datasets if d['datasetId'] not in known);value['deck']['revision']+=1
        result=dict(status='data_registered',datasets=[d['datasetId'] for d in datasets]);commit_project(ctx.root,sha256(ctx.root/'project.json'),value,result=result,update_manifest=True);return result
    ctx.step('native-data-publish','登记可编辑图表的数据来源',publish,mutates=True)
