"""One immutable parse run; publish a fully validated project in one file replacement."""
from datetime import datetime, timezone
from pathlib import Path
import shutil
import uuid
from PIL import Image
from pydantic import TypeAdapter
from openpyxl.utils.cell import get_column_letter
from ..contracts import Project, Id, load_project, contained
from ..runtime import read_json, write_json, sha256
from ..agent.mutation import project_write, commit_project, encoded
from hashlib import sha256 as hash_bytes
from .models import DataSelections
from .tabular import read_tables, dataset_from_selection


@project_write
def ingest_project(project, file, source_id, origin, selection=None, xparse_json=None, provider_pdf=None):
    root=Path(project).resolve(); file=Path(file).resolve()
    TypeAdapter(Id).validate_python(source_id)
    if not origin.strip(): raise ValueError('Source origin is required')
    spec=load_project(root)
    if any(s.sourceId==source_id for s in spec.sources):
        raise ValueError('Source ID already published; use a new version ID: '+source_id)
    before=(root/'project.json').read_bytes()
    run_id=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'-'+uuid.uuid4().hex[:8]
    dest=root/'docir'/source_id/run_id;dest.mkdir(parents=True)
    report=dict(schemaVersion=1,runId=run_id,sourceId=source_id,status='running',published=False)
    publishing=False
    try:
        extension=file.suffix.lower()
        if extension not in ('.pdf','.csv','.xlsx','.png','.jpg','.jpeg','.webp','.txt','.md','.docx','.pptx'):
            raise ValueError('支持 PDF、Word DOCX、PPTX、TXT/Markdown、CSV/XLSX 和常见图片')
        if bool(xparse_json)!=bool(provider_pdf):raise ValueError('OCR JSON and its input PDF must be supplied together')
        if xparse_json and extension!='.pdf':raise ValueError('OCR import is currently supported for PDF only')
        digest=sha256(file)
        # Reuse a project-local original; external files are copied by content hash.
        if file.is_relative_to(root):
            source_path=file
        else:
            source_path=root/'sources'/source_id/digest/file.name
            source_path.parent.mkdir(parents=True,exist_ok=True)
            if not source_path.exists():shutil.copy2(file,source_path)
        if sha256(source_path)!=digest:raise ValueError('Source changed during copy')
        source=dict(sourceId=source_id,path=source_path.relative_to(root).as_posix(),origin=origin,sha256=digest)
        write_json(dest/'project.before.json',read_json(root/'project.json'))
        selected=read_json(selection) if selection else None
        if selected:write_json(dest/'selection.json',selected)
        if xparse_json:
            shutil.copy2(xparse_json,dest/'provider.json');shutil.copy2(provider_pdf,dest/'provider-input.pdf')
        write_json(dest/'input.json',dict(source=source,selection=bool(selection),provider=bool(xparse_json)))
        if extension=='.pdf':
            try:from .pdf import pdf_extract
            except ModuleNotFoundError as exc:
                if exc.name!='fitz':raise
                raise ValueError('PDF import requires PyMuPDF; install pip install -e "./app[ingest]"') from exc
            parsed=pdf_extract(source_path,source_id,dest,selected,
                dest/'provider.json' if xparse_json else None,dest/'provider-input.pdf' if provider_pdf else None)
            datasets=[]
        elif extension in ('.csv','.xlsx'):
            tables=read_tables(source_path);blocks=[]
            for i,table in enumerate(tables,1):
                columns=max(map(len,table['rows']),default=0)
                if not columns:raise ValueError('Empty worksheet: '+str(table['sheet']))
                block=dict(blockId=f'{source_id}-table{i}',kind='table',rows=table['rows'],
                    text='\n'.join('\t'.join(v or '' for v in row) for row in table['rows']),
                    locator=dict(sourceId=source_id,sheet=table['sheet'],cell=f'A1:{get_column_letter(columns)}{len(table["rows"])}'),
                    issues=[])
                if table['formulas']:block['issues'].append('公式保留为表达式；映射到数值集前需另行计算并导出纯值')
                if table['mergedCells']:block['issues'].append('合并范围已记录；不能直接作为数据选区')
                blocks.append(block)
            datasets=[dataset_from_selection(tables,s,source_id) for s in DataSelections.model_validate(selected).datasets] if selected else []
            parsed=dict(document=dict(schemaVersion=1,sourceId=source_id,parser='csv-utf8' if extension=='.csv' else 'openpyxl-3.1.5',blocks=blocks),
                        assets=[],tables=tables,pages=[],issues=[],status='parsed',limitations=['不计算工作簿公式；数据映射只接受同一行范围的单列数值，单位和单一报告期需对应原单元格。'])
        elif extension in ('.txt','.md','.docx','.pptx'):
            from .documents import extract_document
            parsed=extract_document(source_path,source_id,dest);datasets=[]
        else:
            if selected:raise ValueError('Image input does not accept a table/PDF selection')
            with Image.open(source_path) as picture:
                picture.load();width,height=picture.size
            loc=dict(sourceId=source_id,region=dict(x=0,y=0,w=width,h=height))
            parsed=dict(document=dict(schemaVersion=1,sourceId=source_id,parser='image-original',blocks=[
                dict(blockId=source_id+'-image',kind='image',text=origin,locator=loc,assetRef=source_id+'-image')]),
                assets=[dict(assetId=source_id+'-image',kind='image',path=source['path'],sourceId=source_id,
                    provenance=origin,sha256=digest,locator=loc)],tables=[],pages=[],issues=[],status='parsed',
                coordinateSpace='original-image-pixels',limitations=['原图作为图片对象导入；未声称像素内部元素可编辑。'])
            datasets=[]
        if extension in ('.pdf','.docx'):
            for asset in parsed['assets']:asset['path']=(dest/asset['path']).relative_to(root).as_posix()
        report.update(parsed);report['datasets']=datasets;report['source']=source
        write_json(dest/'document.json',parsed['document']);write_json(dest/'tables.json',parsed['tables'])
        write_json(dest/'datasets.json',datasets)
        if parsed['status']!='parsed':
            write_json(dest/'report.json',report)
            return dict(status=parsed['status'],published=False,report=str(dest/'report.json'))
        updated=spec.model_dump(mode='json');updated['sources'].append(source)
        updated['documents'].append(parsed['document']);updated['datasets'].extend(datasets)
        updated['assetManifest']['assets'].extend(parsed['assets'])
        # Source IDs are immutable; upstream references must point to already imported blocks.
        upstream={s.sourceId for s in spec.sources}
        for dataset in datasets:
            for loc in dataset['sourceRefs']:
                if loc['sourceId']==source_id:continue
                if loc['sourceId'] not in upstream:raise ValueError('Unknown upstream source: '+loc['sourceId'])
                if loc.get('paragraph') and not any(b.locator.model_dump(exclude_none=True)==loc
                    for d in spec.documents for b in d.blocks):
                    raise ValueError('Upstream paragraph/region does not match an imported block')
        validated=Project.model_validate(updated)
        for item in [*validated.sources,*validated.assetManifest.assets]:
            resource=contained(root,item.path)
            if item.sha256 and sha256(resource)!=item.sha256.lower():raise ValueError('Resource hash mismatch: '+item.path)
        write_json(dest/'project.after.json',validated.model_dump(mode='json'))
        if before!=(root/'project.json').read_bytes():raise ValueError('Project changed during import; retry against current version')
        candidate=validated.model_dump(mode='json')
        report['published']=True;report['projectSha256']=hash_bytes(encoded(candidate)).hexdigest()
        result=dict(status='parsed',published=True,sourceId=source_id,blocks=len(parsed['document']['blocks']),
                    assets=len(parsed['assets']),datasets=len(datasets),report=str(dest/'report.json'))
        publishing=True
        commit_project(root,hash_bytes(before).hexdigest(),candidate,
            {str((dest/'report.json').relative_to(root)):report},result)
        return result
    except Exception as exc:
        report.update(status='failed',error=str(exc));write_json(dest/('failure.json' if publishing else 'report.json'),report)
        raise
