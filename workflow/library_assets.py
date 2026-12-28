"""按夸克原目录和文件用途识别组件集。原页内容另由已经封存的检索字段提供。"""
from pathlib import Path
import json
import re


def reviewed_pages(path, decks, snapshot):
    """对已核实的低质页面只保存完整页摘要。换稿或换图时不继承排除理由。"""
    from library_reexports import digest,code
    from library_visual import check
    if not path.is_file():
        return {}
    data = json.loads(path.read_bytes())
    if data['snapshot']!=snapshot:
        return {}
    check(data['method']=='asset-page-review/1' and data['digest']==digest(data['entries']),
          '原页质量记录不完整')
    problems = {}
    for row in data['entries']:
        d = decks.get(row['source'])
        p = row['page']
        if (d and code(d)==row['code'] and 1<=p<=d['count'] and d['pages'][p-1][2]==row['pixels']
                and any(s['hash']==row['sheet'] and s['first']<=p<s['first']+len(s['boxes']) for s in d['sheets'])):
            problems[row['pixels']] = row['issue']
    return problems


def source_category(info):
    """Only dedicated collections. A store name containing 素材 or a topic of 图表与组件 is insufficient."""
    path = (info['path'] or '').replace('\\','/')
    stem = Path(info['filename']).stem.strip()
    if re.search('模板修改注意事项|PPT常见问题使用说明|买家指南.+教程',stem,re.I):
        return 'reference','随附使用说明'
    folders = (
        ('/图标系列/','图标与图示系列'),
        ('/Elements/','插画和图标组件'),
        ('/赠送高级数据图表/','数据看板与图表'),
        ('/领导中意的PPT逻辑图模板/','逻辑图组件集'),
        ('/（定制PPT案例）数据图表页-','单页数据图表'),
        ('/商务图标-','商务图标'),
        ('/配色方案-','配色示例'),
    )
    for token,reason in folders:
        if token in path:
            return 'collection',reason
    names = (
        (r'(?:^|[\s._-])Infographics$','信息图组件集'),
        ('(?:赠送|（送）|商务PPT小|实用商务|个小)图标|麦穗橄榄枝素材|奖杯&证书边框','图标与装饰组件'),
        ('^（送）(?:3D)?信息图|^单独图形$|架构图PPT(?:模板)?-*$|道路时间轴发展历程','架构、信息图或时间轴组件'),
        (r'^(?:SS\d+\s*(?:PPT(?:过渡|自动旋转目录|结尾|旋转目录|转盘旋转过渡)|目录页|时间轴平滑移动|多文字分点展示)|\d+点平滑目录页|过渡页专用版本|21圖片輪播)','单项版式组件'),
        (r'(?:销售分析汇报模版|活动复盘汇报模版|数据图表分析职场汇报|数据图表年中总结汇报).+-\d+P$','独立数据分析页'),
    )
    for pattern,reason in names:
        if re.search(pattern,stem,re.I):
            return 'collection',reason
    return 'template',''
