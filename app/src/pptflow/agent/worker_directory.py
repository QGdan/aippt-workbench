"""Per-chapter method discovery, frozen help and a compact, argument-free call ledger."""
import json
from pydantic import Field

from ..contracts import Model
from ..runtime import write_json
from .skills import VersionRef


class SkillHelp(Model):
    skillRef: VersionRef
    includeBody: bool=Field(default=True,strict=True)


def route_methods(meta,selected,caps,studies):
    """Fall back to the frozen native-family expertise only where it actually applies."""
    from .production_agent import native_run
    from .reader_tasks import intent
    if native_run(meta) and meta['skillBundle']['workflow']['revision']<84:return ['ppt-art-director','ppt-upstream-author'],{}
    layout=meta.get('layoutSelections',{});art=meta.get('artDirection',{}).get('pages',{})
    routes={};skills=['ppt-brief-layout']
    for page in selected:
        sid=page['slideId'];sel=layout.get(sid) or {}
        if sel.get('sourceSlide'):writer='ppt-native-fill'
        else:
            mechanism=art.get(sid,{}).get('kind')=='mechanism'
            if mechanism and meta.get('designKnowledge',{}).get('methods'):
                mechanism=intent(meta['designKnowledge'],page,sel,None)['primary']!='timeline'
            writer='ppt-flow-diagram' if mechanism else 'ppt-svg-author'
        routes.setdefault(writer,[]).append(sid)
    skills.extend(routes)
    if 'data' in caps:skills.append('ppt-data-bind')
    if 'images' in caps and not all((layout.get(p['slideId']) or {}).get('photoCrop') for p in selected):skills.append('ppt-asset-create')
    if studies:skills.append('ppt-chapter-layout')
    if ('ppt-svg-author' in routes and len(meta['outlineSnapshot']['outline']['pages'])==1
            and not meta.get('resourcePlan') and meta.get('designKnowledge',{}).get('patterns')):
        skills.append('ppt-page-gallery')
    return skills,routes


def catalog_for(tools,order):
    rows=[];providers={}
    for skill in tools.ctx.metadata['skillBundle']['skills']:
        ref=f"{skill['skillId']}@{skill['revision']}"
        names=[n for n in skill.get('mcpTools',[]) if n in tools.calls and n!='ppt_invoke_skill']
        if not names:continue
        for name in names:providers.setdefault(name,[]).append(ref)
        pages=order.get('writerPages',{}).get(skill['skillId'])
        if skill['skillId']=='ppt-chapter-layout':pages=order.get('studyPages')
        boundary=skill.get('boundary') or dict(useWhen=skill['description'],avoidWhen='仅限指定原件与本章权限，不发布。',
            requires='已批准的大纲及冻结原件',returns='本章设计或制作回执')
        rows.append(dict(ref=ref,title=skill['title'],boundary=boundary,mcpTools=names,**({'pages':pages} if pages else {})))
    return dict(skills=rows,tools=[dict(name=k,providerSkillRefs=v) for k,v in providers.items()],
                direct=['ppt_context','ppt_skill_help'],wrapper='ppt_invoke_skill')


class Directory:
    """One instance per worker, never shared with a parent, sibling or a resumed task."""
    def __init__(self,tools,order):
        self.catalog=catalog_for(tools,order)
        self.cards={item['ref']:item for item in self.catalog['skills']}
        self.loaded=set();self.events=[];self.path=None
        self.inputs={name:list(model.model_json_schema().get('required',[]))
                     for name,(model,_,_) in tools.calls.items() if name not in ('ppt_context','ppt_invoke_skill')}
        self.skills={f"{s['skillId']}@{s['revision']}":s for s in tools.ctx.metadata['skillBundle']['skills']}

    def record(self,event,status,ref=None,tool=None,**details):
        # Unknown user-supplied identifiers and error text never enter the public projection.
        known={t['name'] for t in self.catalog['tools']}|set(self.catalog['direct'])|{'ppt_invoke_skill'}
        row=dict(event=event,status=status,skillRef=ref if isinstance(ref,str) and ref in self.cards else None,
                 tool=tool if isinstance(tool,str) and tool in known else None,**details)
        self.events.append(row)
        if self.path:write_json(self.path,self.events)

    def require(self,ref,tool=None,arguments=None):
        def reject(reason,message):
            self.record('skill_help' if tool is None else 'skill_invocation','rejected',ref,tool,reason=reason)
            raise ValueError(message)
        if not isinstance(ref,str) or ref not in self.cards:reject('unassigned_skill','该 Skill 不属于本工作单，请按目录中的精确版本调用')
        if tool is None:return
        card=self.cards[ref]
        if tool not in card['mcpTools']:reject('tool_not_declared','当前 Skill 未获准使用该工具，请核对目录')
        if 'pages' in card and arguments.get('slideId') not in card['pages']:
            reject('page_not_assigned','该页不属于此 Skill，请按目录中的目标页选择方法')
        if ref not in self.loaded:reject('not_loaded','先直接调用 ppt_skill_help(skillRef="'+ref+'") 读取方法正文')

    def help(self,args):
        value=SkillHelp.model_validate(args);ref=value.skillRef
        self.require(ref)
        response=dict(self.cards[ref],status='skill_help',skillRef=ref)
        response['requiredFields']={k:self.inputs[k] for k in response['mcpTools'] if k in self.inputs}
        if value.includeBody:
            response['instructions']=self.skills[ref]['instructions']
            self.loaded.add(ref)
        self.record('skill_help','loaded' if value.includeBody else 'requested',ref,'ppt_skill_help')
        return dict(content=[dict(type='text',text=json.dumps(response,ensure_ascii=False))],isError=False)

    def description(self):
        schema=SkillHelp.model_json_schema();schema['properties']['skillRef']['enum']=list(self.cards)
        return dict(name='ppt_skill_help',description='按工单精确版本读取冻结方法。默认返回正文；includeBody=false 只查边界，不算加载。',inputSchema=schema)

    def prompt(self):
        return ('本工单可用方法与适用页（未载入正文）：'+json.dumps(self.catalog['skills'],ensure_ascii=False,separators=(',',':'))+
                '\n直接用 ppt_context 读资料。需要执行时先直接用 ppt_skill_help(skillRef) 读该方法一次，再调用 '
                'ppt_invoke_skill(skillRef,tool,arguments)。只加载需要的方法，无需遍历目录。')
