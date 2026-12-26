"""Allocate a measured headline metric, native evidence, grouped copy and scene together."""
from math import ceil
from .art_direction import spotlight
from .type_scale import advance


def allocate(area, rows, recipe, data, book, fit, split, ink, accent, aspect):
    if (recipe.structure!='asymmetric' or not recipe.emphasis or not recipe.focusPhrase
            or not recipe.sceneAnchor or len(rows)<3 or recipe.emphasis in recipe.clusters
            or recipe.plate or recipe.badge or recipe.imageLinks or recipe.bands
            or recipe.sceneSide or recipe.wrapContour or recipe.freeScene):
        raise ValueError('组合页需要独立重点短语、至少两条说明、asymmetric 与场景，组合图形只绑定说明')
    if not data:
        raise ValueError('evidenceRef 必须来自已映射的数据集')
    focus = next(r for r in rows if r['id']==recipe.emphasis)
    rest = [r for r in rows if r!=focus]
    gap = book['spacing']['group']
    gutter = book['spacing']['gutter']
    series = len(data['series'])
    labels = [advance(str(c),15,book['family'],False) for c in data['categories']]
    if not labels or None in labels:
        raise ValueError('缺少可测量的图表分类')
    chart_min = max(320,ceil(62+len(labels)*max(max(labels)+10,series*32)))
    chart_height = 186+24*series
    pair_chart = recipe.pairWith=='chart'
    options = []
    for ratio in range(28,71,2):
        first,second = split(area,[ratio,100-ratio],True,gutter)
        chart_col,scene_col = (first,second) if pair_chart else (second,first)
        if chart_col[2]<chart_min:
            continue
        try:
            metric_h = 12+spotlight(None,focus,recipe.focusPhrase,[0,0,first[2]-24,first[3]],
                                    book,fit,None,ink,accent)
        except ValueError:
            continue
        copy_h = (len(rest)-1)*gap
        for row in rest:
            component = row['id'] in recipe.clusters
            available = second[2]-32-(80 if component else 0)
            measured = fit(row['text'],'body',available)
            copy_h += max(56 if component else 0,ceil(measured['height'])+16)
        chart_h = area[3]-gap-(metric_h if pair_chart else copy_h)
        scene_h = area[3]-gap-(copy_h if pair_chart else metric_h)
        if chart_h<chart_height or scene_h<110:
            continue
        # Protect categorical labels and avoid a narrow scene where much of the
        # allotted rectangle would be transparent after proportional containment.
        scene_w = scene_col[2]
        used = min(scene_w,scene_h*aspect)*min(scene_h,scene_w/aspect)
        score = (min(chart_h/chart_height,chart_col[2]/chart_min,used/(.12*area[2]*area[3])),
                 used/(scene_h*scene_w),-copy_h)
        preference = abs(round(scene_w*100/(area[2]-gutter))-recipe.share) if recipe.share else 0
        if recipe.focusWidth:
            preference += abs(ratio-recipe.focusWidth)
        metric = first[:3]+[metric_h]
        copy = [second[0],second[1]+second[3]-copy_h,second[2],copy_h]
        below = [first[0],first[1]+metric_h+gap,first[2],first[3]-metric_h-gap]
        above = second[:3]+[second[3]-copy_h-gap]
        chart,scene = (below,above) if pair_chart else (above,below)
        options.append(((-preference,*score),dict(metric=metric,copy=copy,chart=chart,scene=scene)))
    if not options:
        raise ValueError('图表标签、组件和关键数字无法同时放下，请换配对或分开呈现')
    boxes = max(options,key=lambda pair:pair[0])[1]
    book['jointPlan'] = dict(boxes=boxes,pairedWith=recipe.pairWith,dataset=data['datasetId'],
                             chartMin=[chart_min,chart_height],unit=data.get('unit'),options=len(options))
    return boxes,focus,rest
