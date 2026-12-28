"""Non-project examples, deliberately not linked to a real source. Only writes examples/."""
import json
import models
from catalog import HOME
from staging import exclusive
P={k:(v,n) for k,v,n in [
("role","comparison","并排放置三个方案，各列共享同一行标题。"),("relation","comparison","列宽接近、行标签一致，对齐提示横向比较。"),
("visualFootprint","multi-column","一行标题下是等宽的三个内容区。"),("backgroundDependency","plain-appearance","底色较平，不据此判断能否移走。"),
("paletteCompatibility","uses-accent","列标题使用同一种蓝色强调。"),("slots","heading-region","页顶部有横向标题区域。"),
("objects","visible-text","三列各有独立可见的文字段。"),("qualityEvidence","readable-for-role","三列层级清楚，能辨比较关系。")]}
F={k:(v,n) for k,v,n in [
("scene","report","首尾与中段标题均按汇报结构组织，适合作汇报。"),("audience","management","比较和结论版式有助决策，属适用性推断。"),
("style","business","多页均使用克制的蓝白和清晰网格。"),("palette","blue","首、内、尾均有相同蓝色强调。"),
("canvas","landscape","示意图框均宽于高；不推断原件 pt 尺寸。"),("visualGrammar","top-title","代表页将标题置于上沿。"),
("typography","prominent-heading","首、内、尾页均可见字级对比。"),("quality","clear-hierarchy","首尾和内页标题明显大于内容文字。")]}
def ev(p):return dict(source_page=p,sheet_position=1,sheet_sha256="1"*64,bbox_xywh_px=[0,p*20,16,9])
def make(kind):
    page=kind=="page";ns=[2] if page else [1,2,3];pairs=P if page else F
    return dict(schema_version=models.VERSION,protocol=models.PROTOCOL,manifest_id="0"*64,snapshot=1,resource_id="0"*32,source_sha256="0"*64,
        kind=kind,source_page=2 if page else None,reading="crop" if page else "mixed",evidence=[ev(p) for p in ns],
        native=dict(status="not-checked",requested_fields=[],reason=""),
        labels={k:dict(status="inferred" if k in ("scene","audience","role","relation") else "observed",values=[v],pages=ns,reason=r) for k,(v,r) in pairs.items()})
if __name__=="__main__":
    for k in ("page","family"):
        row=models.check(make(k));exclusive(HOME/"examples"/(k+".synthetic.json"),(json.dumps(row,ensure_ascii=False,indent=2)+"\n").encode())
