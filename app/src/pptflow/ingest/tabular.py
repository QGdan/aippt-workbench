"""Read strings and cell addresses first; numeric interpretation requires an explicit mapping."""
import csv
import math
import re
from pathlib import Path
from openpyxl import load_workbook
from openpyxl.utils.cell import range_boundaries, get_column_letter


def read_tables(path):
    path=Path(path)
    if path.suffix.lower()=='.csv':
        raw=path.read_bytes()
        try: text=raw.decode('utf-8-sig')
        except UnicodeDecodeError as exc: raise ValueError('CSV must be UTF-8; convert explicitly before import') from exc
        rows=list(csv.reader(text.splitlines(keepends=True)))
        if not rows: raise ValueError('Empty CSV')
        if len({len(r) for r in rows})!=1: raise ValueError('CSV rows must have equal column counts')
        return [dict(sheet=None,rows=rows,formulas=[],mergedCells=[],format='csv')]
    if path.suffix.lower()!='.xlsx': raise ValueError('Expected .csv or .xlsx')
    workbook=load_workbook(path,data_only=False,read_only=False)
    try:
        tables=[]
        for sheet in workbook:
            if sheet.max_row*sheet.max_column>1000000: raise ValueError('Worksheet exceeds one million cells; select a smaller workbook')
            rows=[];formulas=[]
            for row in sheet.iter_rows():
                values=[]
                for cell in row:
                    if cell.data_type=='f': formulas.append(cell.coordinate)
                    # Preserve missing and error cells rather than coercing them to zero.
                    values.append(None if cell.value is None else str(cell.value))
                rows.append(values)
            tables.append(dict(sheet=sheet.title,rows=rows,formulas=formulas,
                mergedCells=[str(r) for r in sheet.merged_cells.ranges],format='xlsx'))
        return tables
    finally:workbook.close()


def numeric(value, at):
    if value is None or not str(value).strip(): raise ValueError(at+': missing value; no zero imputation')
    value=str(value).strip()
    if not re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?',value):
        raise ValueError(at+': expected a plain numeric cell; formulas, %, thousands separators and unit strings require explicit normalization')
    result=float(value)
    if not math.isfinite(result): raise ValueError(at+': non-finite value')
    return result


def dataset_from_selection(tables, selection, source_id):
    table=next((t for t in tables if t['sheet']==selection.sheet),None)
    if table is None: raise ValueError('Selected sheet not found: '+str(selection.sheet))
    rows=table['rows']
    def cells(address):
        left,top,right,bottom=range_boundaries(address)
        if left!=right: raise ValueError('Dataset ranges must select a single column: '+address)
        if bottom>len(rows) or right>max(map(len,rows),default=0): raise ValueError('Range outside table: '+address)
        coords=[f'{get_column_letter(left)}{r}' for r in range(top,bottom+1)]
        if any(c in table['formulas'] for c in coords): raise ValueError('Formula cells require recalculation and an explicit values-only export: '+address)
        if any(not (right<a or left>c or bottom<b or top>d) for a,b,c,d in map(range_boundaries,table['mergedCells'])):
            raise ValueError('Selected range intersects merged cells: '+address)
        return [(coords[i],rows[r-1][left-1] if left<=len(rows[r-1]) else None) for i,r in enumerate(range(top,bottom+1))]
    categories=cells(selection.categories)
    if any(v is None or not str(v).strip() for _,v in categories): raise ValueError('Missing category label')
    if len({v for _,v in categories})!=len(categories): raise ValueError('Duplicate category labels require an explicit aggregation')
    series=[];locators=[]
    for item in selection.series:
        values=cells(item.cells)
        if len(values)!=len(categories): raise ValueError('Category and value ranges have different lengths')
        if range_boundaries(item.cells)[1::2]!=range_boundaries(selection.categories)[1::2]:
            raise ValueError('Category and value ranges must use the same rows')
        series.append(dict(name=item.name,values=[numeric(v,f'{selection.sheet or "CSV"}!{c}') for c,v in values]))
        locators.append(dict(sourceId=source_id,sheet=selection.sheet,cell=item.cells))
    locators.append(dict(sourceId=source_id,sheet=selection.sheet,cell=selection.categories))
    unit_value=cells(selection.unitCell)[0][1]
    label=str(unit_value or '').strip().replace('（','(').replace('）',')')
    if label!=selection.unit and not label.endswith('('+selection.unit+')'):
        raise ValueError('Unit cell disagrees with declared unit')
    locators.append(dict(sourceId=source_id,sheet=selection.sheet,cell=selection.unitCell))
    if selection.periodCells:
        years=cells(selection.periodCells)
        if len(years)!=len(categories) or any(str(y).strip()!=selection.period for _,y in years): raise ValueError('Period cells disagree with declared period')
        locators.append(dict(sourceId=source_id,sheet=selection.sheet,cell=selection.periodCells))
    locators.extend(loc.model_dump(mode='json',exclude_none=True) for loc in selection.upstreamRefs)
    return dict(datasetId=selection.datasetId,categories=[str(v) for _,v in categories],series=series,
                unit=selection.unit,period=selection.period,synthetic=False,sourceRefs=locators)
