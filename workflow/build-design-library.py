"""Publish honest previews from the same editable recipes used by production."""
from pathlib import Path
import sys,shutil,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app/src'))
from PIL import Image,ImageDraw,ImageFont
from pptflow.design_library import STYLES,resources
from pptflow.workbench import start_project
from pptflow.layouts import compose
from pptflow.contracts import Project
from pptflow.runtime import read_json,write_json,runtime
from pptflow.compiler import build_project,render_project


def main():
    root=Path(__file__).resolve().parents[1];out=root/'app/web/design-library';out.mkdir(exist_ok=True);config=runtime();checks=[]
    for key in STYLES:
        folder=root/'work/design-library'/key
        if not (folder/'project.json').exists():start_project(folder)
        spec=read_json(folder/'project.json');theme,catalog=resources(key)
        spec.update(sources=[],documents=[],ledger=dict(claims=[]),datasets=[dict(datasetId='sample',categories=['A','B','C'],series=[dict(name='合成示例',values=[40,65,85])],unit='示例',synthetic=True)])
        slides=[]
        for name,layout in catalog['layouts'].items():
            if name in ('photo-story','freeform'):continue
            values={};reserved={'headline','label','footer','page'}
            for slot,s in layout['slots'].items():
                if slot in reserved:continue
                if 'chart' in s['types']:value=dict(type='chart',chartType='bar',dataRef='sample')
                elif 'table' in s['types']:value=dict(type='table',rows=[['维度','当前','方向'],['阅读路径','分散','清晰'],['信息层级','平铺','主次分明'],['编辑方式','截图','原生对象']])
                else:
                    sample={'subtitle':'让主张先被看见，让证据更容易理解。','domain':'DESIGN\nWITH\nPURPOSE','takeaway':'用清晰层级、真实关系与克制的色彩，帮助听众理解。','lead':'从页面要解决的问题开始设计','body':'明确这一页的核心主张。\n选择能解释内容的构图。\n把细节留给讲解与证据。','leftTitle':'信息平铺','rightTitle':'层级清晰','leftBody':'所有要点同等突出。\n听众需要自己寻找重点。','rightBody':'主张、证据和解释各有位置。\n阅读路径帮助理解。','hub':'核心服务','input1':'需求\n明确问题与目标','input2':'资料\n保留证据与边界','output1':'表达\n原生可编辑页面','output2':'改进\n看图、精修与复查','value':'65','context':'合成示例，不作事实结论','interpretation':'强调数字之前，先交代单位、口径与适用范围。','summary':'同一维度，才能形成有效比较','insight':'用图形呈现差异，结论说明差异意味着什么。','nextStep':'确定需求，选择合适表达，再根据真实页面效果改善。','commitment':'MAKE\nIT\nCLEAR'}
                    text=sample.get(slot,('理解 → 表达 → 改善' if slot.startswith('title') else '先明确内容，再安排视觉。'))
                    if slot.startswith('when'):text=['需求','设计','制作','精修'][int(slot[-1])-1]
                    if slot.startswith('event'):text=['收集素材与目标','确定视觉方向','完成原生页面','看图修改与复查'][int(slot[-1])-1]
                    if slot.startswith('title'):text=(['理解需求','组织表达','迭代改进'] if name=='process' else ['明确主张','看见关系','保留证据','检查效果'])[int(slot[-1])-1]
                    if slot.startswith('body') and slot[-1:].isdigit():text=(['听众、目标与资料，决定这一页要解决什么。','让主张、图形和证据形成阅读路径。','依据真实页面，定位问题并修正。'] if name=='process' else ['最关键的一句话应先被看见。','结构帮助说明关系，而非只作装饰。','数字与结论保留来源和条件。','根据渲染结果修改，而非仅检查文件。'])[int(slot[-1])-1]
                    value=dict(type='text',text=text[:s['capacity'].get('maxChars',100)])
                values[slot]=value
            title={'cover-signal':'把复杂内容，变成清晰表达','statement':'一页，只解决一个核心问题','closing':'让每一次表达，都更清楚'}.get(name,layout['description'].split('：')[0]+'，服务这一页的主张')
            slides.append(dict(slideId=name,layoutId=name,headline=title,label='AIPPT / '+STYLES[key]['title'],footer='原生可编辑版式示例 · 图表为合成数据',slots=values))
        content=dict(schemaVersion=1,catalogRef=catalog['catalogId']+'@1',slides=slides)
        result=compose(spec,content,theme,catalog);write_json(folder/'project.json',Project.model_validate(result).model_dump(mode='json'));write_json(folder/'layouts.json',catalog)
        built=build_project(folder,config);rendered=render_project(folder,config,built['buildId']);render=Path(rendered['render'])
        shutil.copyfile(Path(built['file']),out/(key+'.pptx'))
        chosen=['cover-signal','split-editorial','comparison','process','architecture','closing'];sheet=Image.new('RGB',(1440,606),'#E9EDF2');draw=ImageDraw.Draw(sheet);font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',14)
        for index,name in enumerate(chosen):
            n=next(i for i,p in enumerate(slides,1) if p['slideId']==name);image=Image.open(render/f'slide-{n:03d}.png').convert('RGB');image.thumbnail((472,266));x=4+(index%3)*480;y=4+(index//3)*302;sheet.paste(image,(x,y));draw.text((x+8,y+272),['封面','主张与解释','双侧对比','连续流程','输入与输出','结束页'][index],font=font,fill='#24334C')
        sheet.save(out/(key+'.png'));checks.append(dict(style=key,pages=len(slides),buildId=built['buildId'],renderer='Microsoft PowerPoint'))
    write_json(out/'previews.json',dict(status='rendered',styles=checks));print(json.dumps(checks))


if __name__=='__main__':main()
