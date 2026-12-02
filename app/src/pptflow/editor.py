"""Native editor history and page operations over the shared project writer."""
from copy import deepcopy
from uuid import uuid4
from .runtime import read_json,sha256
from .agent.mutation import project_lock,commit_project,ProjectConflict


def history_state(root):
    path=root/'.pptflow/editor-history.json'
    value=read_json(path) if path.is_file() else dict(past=[],future=[])
    if value.get('currentToken')!=sha256(root/'project.json'):value=dict(past=[],future=[])
    return dict(canUndo=bool(value['past']),canRedo=bool(value['future']))


def replay_history(root,redo=False):
    with project_lock(root):
        token=sha256(root/'project.json');path=root/'.pptflow/editor-history.json'
        history=read_json(path) if path.is_file() else dict(past=[],future=[])
        if history.get('currentToken')!=token:raise ProjectConflict('现稿已从外部改变，未覆盖当前文稿')
        source='future' if redo else 'past';target='past' if redo else 'future'
        if not history[source]:raise ValueError('没有可重做的编辑' if redo else '没有可撤销的编辑')
        entry=history[source].pop();history[target].append(entry)
        from .contracts import contained
        saved=entry['after' if redo else 'before']
        candidate=read_json(contained(root,saved)) if isinstance(saved,str) else deepcopy(saved)
        candidate['deck']['revision']=read_json(root/'project.json')['deck']['revision']+1
        result=dict(status='revised',published=True,revision=candidate['deck']['revision'],affectedSlides=[s['slideId'] for s in candidate['deck']['slides']])
        commit_project(root,token,candidate,result=result,update_manifest=True,editor_history=history)
        return result


def edit_slides(root,request):
    with project_lock(root):
        before=read_json(root/'project.json');candidate=deepcopy(before);pages=candidate['deck']['slides']
        if before.get('officeSource'):raise ValueError('导入稿的页面结构请在PowerPoint/WPS中调整后再导入')
        action=request.get('action');ident=request.get('slideId')
        index=next((i for i,s in enumerate(pages) if s['slideId']==ident),None)
        if index is None:raise ValueError('请选择当前文稿中的页面')
        if action in ('add','duplicate'):
            if action=='duplicate':page=deepcopy(pages[index])
            else:
                w=candidate['deck']['canvas']['widthPt'];h=candidate['deck']['canvas']['heightPt']
                styles=candidate['theme']['textStyles'];preferred='title' if pages[index]['background']=='dark' else 'heading'
                page=dict(role='custom',headline='新幻灯片',background=pages[index]['background'],notes='',claimIds=[],elements=[dict(id='headline',type='text',textFrom='headline',style=preferred if preferred in styles else next(iter(styles)),boxPt=dict(x=w*.06,y=h*.1,w=w*.88,h=h*.15))])
            page['slideId']='slide_'+uuid4().hex[:10];pages.insert(index+1,page)
        elif action=='delete':
            if len(pages)==1:raise ValueError('文稿至少保留一页')
            pages.pop(index)
        elif action=='move':
            destination=request.get('index')
            if type(destination) is not int or not 0<=destination<len(pages):raise ValueError('页面位置无效')
            pages.insert(destination,pages.pop(index))
        else:raise ValueError('不支持的页面操作')
        selected=page['slideId'] if action in ('add','duplicate') else pages[min(index,len(pages)-1)]['slideId']
        for i,page in enumerate(pages):
            for element in page['elements']:
                if element['id']=='page' and element['type']=='text':element.update(text=f'{i+1:02d} / {len(pages):02d}',textFrom=None)
        candidate['deck']['revision']+=1
        result=dict(status='revised',published=True,revision=candidate['deck']['revision'],affectedSlides=[s['slideId'] for s in pages],selectedSlideId=selected)
        commit_project(root,sha256(root/'project.json'),candidate,result=result,update_manifest=True)
        return result
