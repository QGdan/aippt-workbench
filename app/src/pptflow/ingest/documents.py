"""Local text/Markdown, DOCX and PPTX intake with original paragraph/page locations."""
from zipfile import ZipFile
from lxml import etree


def extract_document(path,source_id):
    blocks=[];extension=path.suffix.lower()
    def text(value,locator,rows=None):
        if value.strip():blocks.append(dict(blockId=f'{source_id}-b{len(blocks)+1}',kind='table' if rows else 'text',text=value,locator=dict(sourceId=source_id,**locator),**(dict(rows=rows) if rows else {}),issues=[]))
    if extension in ('.txt','.md'):
        data=path.read_bytes()
        try:value=data.decode('utf-8-sig')
        except UnicodeDecodeError:value=data.decode('gb18030')
        import re
        for i,paragraph in enumerate(re.split(r'\n\s*\n',value),1):text(paragraph,dict(paragraph=f'p{i}'))
        parser='plain-text'
    elif extension=='.docx':
        with ZipFile(path) as archive:root=etree.fromstring(archive.read('word/document.xml'))
        ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
        body=root.find('w:body',ns)
        for i,child in enumerate(body,1):
            if etree.QName(child).localname=='tbl':
                rows=[[''.join(cell.xpath('.//w:t/text()',namespaces=ns)) for cell in row.findall('w:tc',ns)] for row in child.findall('w:tr',ns)]
                text('\n'.join('\t'.join(row) for row in rows),dict(paragraph=f'table{i}'),rows)
            else:text(''.join(child.xpath('.//w:t/text()',namespaces=ns)),dict(paragraph=f'p{i}'))
        parser='docx-xml'
    else:
        from pptx import Presentation
        deck=Presentation(path)
        for index,page in enumerate(deck.slides):
            for shape in page.shapes:
                if shape.has_text_frame:text(shape.text,dict(pageIndex=index,paragraph=shape.name))
                if shape.has_table:
                    rows=[[cell.text for cell in row.cells] for row in shape.table.rows]
                    text('\n'.join('\t'.join(row) for row in rows),dict(pageIndex=index,paragraph=shape.name),rows)
        parser='python-pptx'
    if not blocks:raise ValueError('文档没有可读取文字，请上传含文字的资料或另行提供扫描件识别结果')
    return dict(document=dict(schemaVersion=1,sourceId=source_id,parser=parser,blocks=blocks),assets=[],datasets=[],tables=[],pages=[],issues=[],status='parsed',limitations=['嵌入图片、批注和复杂版式未作为文字资料解析；可单独上传需要的图片。'])
