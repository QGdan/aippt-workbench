"""Versioned editorial references. Freeze with the job, send only the selected entries."""

SOURCES={
    'CLREQ':('https://www.w3.org/TR/clreq/','检查行首行尾禁则，避免起括号落在行末、句读标点移到行首。'),
    'MS':('https://support.microsoft.com/en-us/powerpoint/tips-for-creating-and-delivering-an-effective-presentation',
          '投影正文尽量不小于18 pt。按距离放大，短句优先单行。'),
    'Duarte':('https://www.duarte.com/blog/techniques-for-using-critique-language-for-more-powerful-and-effective-presentations/',
              '缩略图看首眼，沿阅读路径检查反差、留白、层次和相邻关系。'),
    'AE':('https://www.assertion-evidence.com/','技术论证用一句主张带出可核验的图像或数据证据。'),
    'IBCS':('https://www.ibcs.com/resource/ibcs-standards-book/','对比须同口径，同一含义统一表示，保留时间、单位和事实状态。')
}

# User-supplied contact sheets, numbered in the order of the design review. No images or sample data.
CASES={
    '1':'创赛｜实物与短题名分置，背景页用照片举证。书法不承载长限定。',
    '2':'政务｜天空承托题名，纹样退到页角。正文局部强调关键数。',
    '3':'学术｜题名和署名分层。长答辩才用章节侧栏，问题横向对读。',
    '4':'教学｜回顾页按知识分支，文物场景负责引题，按讲解顺序展开。',
    '5':'中国风｜上题下景，问题靠近相关图片，课堂环节复用顶部导航。',
    '6':'非遗｜实拍配地图说明覆盖，流向讲模式，时间线讲计划。投影时删密框。',
    '7':'器物｜案例照片紧邻成果，同字段横比优势，证书摘要保留出处。',
    '8':'汇报｜中心主体连两侧说明，底列放同口径指标。无共同中心不用环绕。',
    '9':'总结｜先指标再左图右解读，复盘按问题与措施配对，目录突出当前项。',
    '10':'季度｜建筑斜边让题，地图定位、条形比较、折线表示时间。',
    '11':'财务｜城市托底，图与判断同列，节点沿水平线展开。'
}

# Each region is a percentage of the slide [x, y, width, height]. Only for free pages.
GRIDS={
    'leadLeft':{'title':[6,15,53,25],'support':[6,45,50,36],'scene':[61,16,34,72]},
    'skyline':{'title':[9,9,82,22],'support':[12,35,76,18],'scene':[5,57,90,38]},
    'agenda':{'title':[6,6,88,14],'items':[6,25,60,51],'context':[69,25,25,51],'status':[6,81,88,12]},
    'columns':{'title':[5,5,90,14],'items':[5,24,90,53],'takeaway':[5,82,90,12]},
    'evidence':{'title':[5,5,90,14],'visual':[5,24,56,68],'reading':[65,24,30,68]},
    'stack':{'title':[5,5,90,14],'main':[5,24,90,39],'detail':[5,68,90,25]},
    'hub':{'title':[5,5,90,14],'inputs':[5,27,26,60],'core':[34,24,32,66],'outputs':[69,27,26,60]},
    'metric':{'title':[5,5,90,14],'number':[5,24,35,48],'evidence':[44,24,51,48],'scope':[5,77,90,16]}
}

# An alternative changes the grouping and reading order, not just the scale.
RULES={
    'cover':('立题','1 2 3 5 10 11','Duarte MS CLREQ',
             [('leadLeft','长标题左对齐，右侧单一场景；状态紧跟议题'),('skyline','居中短题，下部景物承托；上方纹理复杂时淘汰')]),
    'decision':('待确认','9 11','Duarte IBCS CLREQ',
                [('agenda','按待决问题逐行对应范围、限额或动作，单列审批状态'),('columns','每列一项请求，下方共用限定；长句多时回到逐行')]),
    'allocation':('总分与预算','6 9 10','IBCS MS',
                  [('metric','总额与上限同组，明细直接标金额，保留未批状态'),('evidence','左侧对齐表逐项核算，右侧说明口径与责任；无依据不补比例')]),
    'trend':('时间变化','9 10','IBCS AE',
             [('evidence','左侧按时间画实绩，右侧解释变化，目标单独标识'),('stack','上方趋势，下方列出关键时点及口径，多序列避免混轴')]),
    'timeline':('阶段计划','6 8 11','Duarte MS CLREQ',
                [('columns','节点按时间排列，每列同序给时间、责任、交付'),('stack','上方主线，下方列触发条件和例外，未定日期明确待定')]),
    'process':('流程与回路','4 6 8','AE Duarte',
               [('stack','主链按动作横排，异常支路单独一层标明返回点'),('hub','共享枢纽才用左右输入输出，标清责任与箭头方向')]),
    'comparison':('同维比较','3 7 9 10','IBCS Duarte',
                  [('columns','统一标题和单位基线，同字段横比，比较值共用刻度'),('evidence','类别多时左侧直接标值条形，右侧解释差距；样本不可外推')]),
    'geography':('地域分布','6 10','IBCS AE',
                 [('evidence','左图定位，右侧排序，精确差异用数字'),('columns','无地理边界资料时按地区并列实拍和同口径数据')]),
    'concept':('中心关系','4 5 8 11','Duarte AE',
               [('hub','核心居中，两侧按关系分组，避免无方向辐射'),('stack','上方解释原理，下方用相关例子或问题验证')]),
    'parallel':('并列要点','3 7 8','MS Duarte',
                [('columns','短项等宽，字段对齐，无顺序不用箭头'),('agenda','长项逐行，旁边放共用解释，底部给共同限制')]),
    'evidence':('论点与证据','1 3 7 9','AE Duarte',
                [('evidence','结论带出左侧实证，右侧解释及限定'),('stack','上方一条主张或全宽照片，下方逐条核对，不将示意当证据')])
}

def snapshot():
    from copy import deepcopy
    return deepcopy(dict(revision=1,sources=SOURCES,cases=CASES,rules=RULES,grids=GRIDS,
                         typePt=dict(cover=43,title=32,heading=23,body=19,qualification=18,number=30),
                         basis='项目 cobalt 第1、3、4页及 presentation-core 第1、2页。数字与限定为试排建议，非截图测量。'))
