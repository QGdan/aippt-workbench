"""Local PDF extraction and explicit, hash-bound OCR imports in original page coordinates."""
from hashlib import sha256 as digest
from pathlib import Path
import re
import fitz
from lxml import html
from ..runtime import read_json,write_json,sha256
from .models import PdfSelection


def region(rect):
    return dict(x=round(rect.x0,4),y=round(rect.y0,4),w=round(rect.width,4),h=round(rect.height,4))


def pdf_extract(path,source_id,dest,selection=None,provider=None,provider_pdf=None):
    doc=fitz.open(path)
    try:
        if doc.needs_pass: raise ValueError('Encrypted PDF requires an explicitly decrypted working copy')
        if selection:
            selection=PdfSelection.model_validate(selection)
            if selection.sourceSha256!=sha256(path): raise ValueError('PDF selection source hash mismatch')
            chosen=selection.pages
        else:
            from .models import PdfPage
            chosen=[PdfPage(pageIndex=i) for i in range(len(doc))]
        if any(p.pageIndex>=len(doc) for p in chosen):raise ValueError('Original pageIndex outside PDF')
        selected={p.pageIndex:p for p in chosen}
        for p in chosen:
            if doc[p.pageIndex].rotation: raise ValueError('Rotated PDF pages need explicit coordinate normalization before import')
        raw=None
        if provider:
            if not selection or not provider_pdf or not selection.inputPdfSha256 or not selection.resultSha256:
                raise ValueError('OCR import requires a selection binding source, excerpt and result hashes')
            if sha256(provider)!=selection.resultSha256 or sha256(provider_pdf)!=selection.inputPdfSha256:
                raise ValueError('OCR result/excerpt hash mismatch')
            with fitz.open(provider_pdf) as excerpt:
                if len(excerpt)!=len(chosen): raise ValueError('OCR excerpt page count differs from selection')
                for i,p in enumerate(chosen):
                    a=doc[p.pageIndex];b=excerpt[i]
                    if a.rect!=b.rect or digest(a.get_pixmap(matrix=fitz.Matrix(.5,.5)).samples).digest()!=digest(b.get_pixmap(matrix=fitz.Matrix(.5,.5)).samples).digest():
                        raise ValueError(f'OCR excerpt page {i+1} differs from original pageIndex {p.pageIndex}')
            response=read_json(provider)
            if str(response.get('code'))!='200':raise ValueError('OCR response did not succeed')
            raw=response.get('data',{})
            if raw.get('schema_version')!='1.4.0':raise ValueError('Unsupported xparse result schema; expected 1.4.0')
            provider_pages=raw.get('pages',[])
            if len(provider_pages)!=len(chosen) or {p.get('page_number') for p in provider_pages}!=set(range(1,len(chosen)+1)):
                raise ValueError('OCR result page numbers differ from excerpt')
            if any(p.get('status')!='Success' for p in provider_pages):raise ValueError('OCR has incomplete pages; resolve them before publication')
            content_pages={e.get('page_number') for e in raw.get('elements',[]) if e.get('text','').strip() or e.get('type')=='Image'}
            if content_pages!=set(range(1,len(chosen)+1)):raise ValueError('OCR page has no recognized content; inspect original before publication')
        blocks=[];assets=[];pages=[];tables=[];issues=[]
        image_dir=dest/'assets';image_dir.mkdir()
        def locator(index,box,**extra):
            return dict(sourceId=source_id,pageIndex=index,printedPage=selected[index].printedPage,region=region(box),**extra)
        def save_crop(page,box,id,loc,caption):
            file=image_dir/(id+'.png');page.get_pixmap(matrix=fitz.Matrix(2,2),clip=box,alpha=False).save(file)
            assets.append(dict(assetId=id,kind='image',path=file.relative_to(dest).as_posix(),sourceId=source_id,
                provenance=caption,locator=loc,sha256=sha256(file)))
            return id
        for choice in chosen:
            i=choice.pageIndex;page=doc[i];preview=image_dir/f'page-{i:04}.png'
            page.get_pixmap(matrix=fitz.Matrix(1.25,1.25),alpha=False).save(preview)
            text_chars=len(page.get_text().strip())
            pages.append(dict(pageIndex=i,physicalPage=i+1,printedPage=choice.printedPage,widthPt=page.rect.width,heightPt=page.rect.height,
                coordinateSpace='original-page-pt-top-left',nativeTextCharacters=text_chars,
                preview=preview.relative_to(dest).as_posix(),status='ocr' if raw else 'native' if text_chars else 'needs_ocr'))
            if not raw and not text_chars:issues.append(dict(pageIndex=i,code='needs_ocr',message='可见内容可能为轮廓字或扫描图；提取为空不能视为空白页'))
        if raw:
            elements=raw.get('elements',[]);by_id={e['element_id']:e for e in elements}
            if len(by_id)!=len(elements):raise ValueError('Duplicate provider element IDs')
            for n,e in enumerate(elements,1):
                number=e.get('page_number')
                if number not in range(1,len(chosen)+1):raise ValueError('OCR element points outside excerpt')
                i=chosen[number-1].pageIndex;page=doc[i];coords=e.get('coordinates',[])
                if len(coords)!=8 or any(not isinstance(v,(int,float)) or not 0<=v<=1 for v in coords):raise ValueError('Expected normalized quadrilateral OCR coordinates')
                box=fitz.Rect(min(coords[::2])*page.rect.width,min(coords[1::2])*page.rect.height,max(coords[::2])*page.rect.width,max(coords[1::2])*page.rect.height)
                if box.is_empty:continue
                loc=locator(i,box,paragraph=e['element_id']);id=f'{source_id}-p{i:04}-b{n:04}';kind=e.get('type');text=e.get('text','')
                if kind=='Header' and not text.strip():continue
                block=dict(blockId=id,kind='text',text=text,locator=loc,issues=['OCR 识别，使用前核对原页'])
                if kind=='Image':
                    caption=by_id.get(e.get('metadata',{}).get('ref_element_id'),{}).get('text','')
                    block.update(kind='image',text=caption or '未关联图注的原页图像',assetRef=save_crop(page,box,id,loc,caption or 'OCR 定位的原页证据图'))
                    # Chart OCR text is kept in raw provider output, never promoted to numeric data.
                elif kind=='Table':
                    try:
                        table=html.fromstring(e.get('text',''))
                        rows=[[c.text_content().strip() for c in row.xpath('./th|./td')] for row in table.xpath('.//tr')]
                    except (ValueError,TypeError): rows=[]
                    block.update(kind='table',rows=rows or None,assetRef=save_crop(page,box,id,loc,'原页表格证据'))
                    if not rows:block['issues'].append('OCR 未返回可用表格结构，保留原图等待校对')
                    tables.append(dict(blockId=id,rows=rows,locator=loc,cellCoordinates='not supplied; use original table region'))
                elif kind=='Formula':
                    block.update(kind='formula',assetRef=save_crop(page,box,id,loc,'公式原页裁片'))
                    block['issues'].append('公式识别未作数学等价性验证')
                elif e.get('metadata',{}).get('has_inline_objects'):
                    block['issues'].append('含行内公式；上下标与化学符号需核对')
                blocks.append(block)
        else:
            for choice in chosen:
                i=choice.pageIndex;page=doc[i]
                found=page.find_tables().tables if len(page.get_text().strip()) else []
                table_boxes=[]
                for n,t in enumerate(found,1):
                    box=fitz.Rect(t.bbox);id=f'{source_id}-p{i:04}-table{n:03}';loc=locator(i,box)
                    rows=t.extract();cell_locations=[]
                    for ri,row in enumerate(t.rows):
                        for ci,cell in enumerate(row.cells):
                            if cell:cell_locations.append(dict(rowIndex=ri,columnIndex=ci,locator=locator(i,fitz.Rect(cell))))
                    tables.append(dict(blockId=id,rows=rows,locator=loc,cells=cell_locations))
                    blocks.append(dict(blockId=id,kind='table',rows=rows,text='\n'.join('\t'.join(v or '' for v in row) for row in rows),locator=loc))
                    table_boxes.append(box)
                for n,item in enumerate(page.get_text('blocks',sort=True),1):
                    if item[6]!=0 or not item[4].strip():continue
                    box=fitz.Rect(item[:4])
                    if any((box&t).get_area()>=box.get_area()*.8 for t in table_boxes):continue
                    blocks.append(dict(blockId=f'{source_id}-p{i:04}-text{n:03}',kind='text',text=item[4].strip(),locator=locator(i,box,paragraph=f'block-{n}')))
                for n,image in enumerate(page.get_image_info(),1):
                    box=fitz.Rect(image['bbox'])&page.rect
                    if box.is_empty:continue
                    id=f'{source_id}-p{i:04}-image{n:03}';loc=locator(i,box)
                    blocks.append(dict(blockId=id,kind='image',text='原页图片；图注未自动关联',locator=loc,assetRef=save_crop(page,box,id,loc,'本地 PDF 图片区域')))
        return dict(document=dict(schemaVersion=1,sourceId=source_id,parser='xparse-1.4.0' if raw else f'PyMuPDF-{fitz.VersionBind}',blocks=blocks),
            assets=assets,pages=pages,tables=tables,issues=issues,pageCount=len(doc),
            status='needs_ocr' if issues else 'parsed',limitations=['PDF 中只有图时保留证据图，不从图内 OCR 数字自动构造数据集。',
            'OCR 公式、行内上下标和跨页续句保留原文及区域，使用前需核对；未作自动语义合并。'])
    finally:doc.close()
