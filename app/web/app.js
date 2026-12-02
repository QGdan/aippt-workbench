"use strict";

const el = id => document.getElementById(id);
const overlay = el("overlay");
const exportMenu = el("export-menu");
const prefix = location.pathname.replace(/\/$/, "");
const types = {text: "文字", shape: "形状", image: "图片", svg: "SVG 模块", table: "表格", chart: "图表", connector: "连线"};
let state, selectedPage, selectedObject, gesture;
let mode = "browser", visualKey = "", outlineKey = "", matches = [], busy = false;
let selectedRegion = null, regionMode = false, testingModel = false;
let generationInitialized = false;
const proposalRegions = new Map();
const slide = () => state.deck.slides.find(page => page.slideId === selectedPage);
const currentBuild = () => state.build?.current ? state.build : null;
const textValue = (object, page) => object.textFrom === "headline" ? page.headline : object.text || "";
const objects = () => slide().elements;

function node(tag, text, className) {
  const result = document.createElement(tag);
  if (text !== undefined) result.textContent = text;
  if (className) result.className = className;
  return result;
}

function notice(message, kind = "", detail = null) {
  el("status").dataset.kind = kind;
  el("status").textContent = message;
  el("task-panel").dataset.kind = kind;
  el("status-hint").textContent = detail?.hint || "";
  el("status-hint").hidden = !detail?.hint;
  el("fix-model").hidden = !detail;
  el('fix-model').dataset.modelRole=detail?.providerRole || 'main';
  el('fix-model').textContent=detail?.providerRole==='image'?'配置生图模型':'修改模型连接';
  el("recover-build").hidden = kind !== "failed" || !state || Boolean(currentBuild()?.preview);
  el("task-panel").hidden = !message;
  updateTaskNavigation(message, kind);
  updateRunControls();
  el("restore-proposal").hidden = !state?.proposal?.region;
}

async function json(url, options) {
  const response = await fetch(url, options);
  let data;
  try { data = await response.json(); }
  catch { throw new Error("工作台响应异常，请检查本机服务是否仍在运行。"); }
  if (!response.ok) {
    const error = new Error(data.error || response.statusText);
    error.status = response.status;
    throw error;
  }
  return data;
}

async function refresh() {
  state = await json(prefix + "/api/state");
  if (!slide()) {
    selectedPage = state.deck.slides[0].slideId;
    selectedRegion = null;
  }
  if (!objects().some(object => object.id === selectedObject)) selectedObject = null;
}

function controls() {
  const build = currentBuild();
  el("build").textContent = state.build ? "重建 PPTX 与预览" : "生成 PPTX 与预览";
  el("build").disabled = busy;
  el("build-preview").disabled = busy;
  el("render").disabled = busy || !build;
  el("office").disabled = !build?.office;
  el("export-help").textContent = !build ? "构建当前版本后即可下载。" :
    !build.office ? "运行 PowerPoint 导图后可下载 PDF。" : "";
  el("export-revision").textContent = "当前修订 " + state.deck.revision;
  el("export-state").textContent = !build ? "此修订尚未构建" : build.office ? "PPTX 与 PDF 均可下载" : "PPTX 可下载 · PDF 待导图";
  for (const format of ["pptx", "pdf"]) {
    const link = el(format);
    link.hidden = !build || (format === "pdf" && !build.office);
    if (link.hidden) link.removeAttribute("href");
    else link.href = prefix + "/artifacts/" + build.id + "/deck." + format;
  }
  for (const button of document.querySelectorAll("#ai-edit button, #upload button, #plan button, #ai-generate button, #selection button")) button.disabled = busy;
  el("plan").querySelector("button").disabled = busy || !state.catalog;
  el("open-generate").disabled = busy || !state.catalog;
  el("pick-region").disabled = busy || el("overlay").hidden;
  el("whole-page").disabled = busy;
  el("clear-region").disabled = busy;
  el("jump-to-edit").disabled = busy;
  el("ask-ai").disabled = busy || !selectedRegion;
  for (const id of ['insert-text','insert-shape','insert-image']) el(id).disabled=busy;
  for (const id of ['duplicate-object','delete-object','front-object','back-object']) el(id).disabled=busy || !selectedObject;
  el("recover-build").disabled = busy;
  updateRunControls();
  el("restore-proposal").disabled = busy;
  el("project-panel").inert = busy;
  el("task-panel").setAttribute("aria-busy", String(busy));
  if(typeof outlineControls==='function')outlineControls();
  if(typeof editorControls==='function')editorControls();
  const index = state.deck.slides.indexOf(slide());
  el("previous-slide").disabled = busy || index === 0;
  el("next-slide").disabled = busy || index === state.deck.slides.length - 1;
  for (const button of document.querySelectorAll('[data-workflow]')) button.disabled = busy;
}

function sourceList() {
  el("source-count").textContent = state.sources.length + " 份";
  el("sources-empty").hidden = state.sources.length > 0;
  el("sources").replaceChildren(...state.sources.map(source => {
    const details = node("details", undefined, "source");
    details.append(node("summary", source.name), node("samp", source.id), node("p", source.origin));
    for (const block of source.blocks) {
      const pointer = block.locator;
      const location = pointer.sheet ? [pointer.sheet, pointer.cell].filter(Boolean).join(" · ")
        : pointer.pageIndex !== undefined ? "原件第 " + (pointer.pageIndex + 1) + " 页" : "原件";
      details.append(node("samp", location + " · " + block.id), node("pre", block.text));
      if (block.issues.length) details.append(node("p", block.issues.join(" · "), "muted"));
    }
    if (source.count > source.blocks.length) details.append(node("p", "此处显示前 " + source.blocks.length + " 段，共 " + source.count + " 段。", "muted"));
    return details;
  }));
}

function drawPage() {
  const index = state.deck.slides.indexOf(slide());
  const build = currentBuild();
  const preview = build && (mode === "office" ? build.office : build.preview);
  const url = preview ? (prefix + "/artifacts/" + build.id + (mode === "office" ?
    "/slide-" + String(index + 1).padStart(3, "0") + ".png" : "/preview?slide=" + encodeURIComponent(selectedPage))) : "";
  el("progress").textContent = "第 " + (index + 1) + " 页 / 共 " + state.deck.slides.length + " 页";
  el("slide-title").textContent = slide().headline;
  el("stage").style.aspectRatio = state.deck.canvas.widthPt + " / " + state.deck.canvas.heightPt;
  el("overlay").hidden = !preview;
  el("placeholder").hidden = Boolean(preview);
  el("placeholder-message").textContent = state.build ? "当前修订还没有预览。" : "点击上方「AI 生成」，开始制作初稿。";
  el("build-preview").hidden = !state.build;
  for (const view of ["browser", "office"]) el(view).setAttribute("aria-pressed", String(mode === view));
  el("preview-note").textContent = preview ? (mode === "office" ? "PowerPoint 实际导图 · " + (build.reviewed ? "已有审核记录" : "待目视检查")
    : "浏览器预览 · 放映效果以 PowerPoint 为准") : "";
  el("build-id").textContent = build ? "修订 " + build.revision : "";
  el("build-id").title = build?.id || "";
  el("notes").hidden = !slide().notes;
  el("speaker-notes").textContent = slide().notes;
  if (visualKey !== url) {
    visualKey = url;
    el("visual").replaceChildren();
    if (url) {
      const visual = document.createElement(mode === "office" ? "img" : "iframe");
      if (mode === "office") visual.alt = slide().headline + " · PowerPoint 导图";
      else visual.title = slide().headline + " · 浏览器预览";
      visual.src = url;
      visual.addEventListener("error", () => notice("预览加载失败，请重建当前版本。", "failed"));
      el("visual").append(visual);
    }
  }
  drawBoxes();
}

function draw() {
  modelInfo();
  if (!currentBuild()?.office) mode = "browser";
  el("project-name").textContent = state.brief.purpose;
  el("revision").textContent = "修订 " + state.deck.revision;
  el("workflow-source").textContent = state.sources.length + " 份资料";
  el("workflow-pages").textContent = state.deck.slides.length + " 页幻灯片";
  el("workflow-build").textContent = currentBuild()?.preview ? "当前修订可预览" : "当前修订待构建";
  el("slide-count").textContent = state.deck.slides.length + " 页";
  el("slide-picker").replaceChildren(...state.deck.slides.map((page, index) =>
    option(page.slideId, String(index + 1).padStart(2, "0") + " · " + page.headline)));
  el("slide-picker").value = selectedPage;
  for (const option of el("slide-picker").options) {
    option.textContent = String(option.index + 1).padStart(2, "0");
    option.title = state.deck.slides[option.index].headline;
  }
  el("flow-materials").textContent = state.sources.length ? state.sources.length + " 份" : "待导入";
  el("flow-generate").textContent = state.deck.slides.length + " 页";
  el("flow-edit").textContent = "修订 " + state.deck.revision;
  el("flow-export").textContent = currentBuild()?.office ? "可下载" : currentBuild()?.preview ? "可预览" : "待构建";
  el("plan-help").textContent = state.catalog ? "布局目录：" + state.catalog : "此项目没有匹配的布局目录。";
  const nextOutlineKey = state.deck.revision + ":" + (currentBuild()?.id || "") + ":" + Boolean(currentBuild()?.office);
  if (outlineKey !== nextOutlineKey) {
  outlineKey = nextOutlineKey;
  el("outline").replaceChildren(...state.deck.slides.map((page, index) => {
    const row = node("li"), button = node("button");
    button.type = "button";
    button.dataset.pageId = page.slideId;
    if (page.slideId === selectedPage) button.setAttribute("aria-current", "page");
    button.append(node("span", String(index + 1).padStart(2, "0"), "page-number"));
    if (currentBuild()?.office) {
      const thumbnail = node("img", undefined, "slide-thumbnail");
      thumbnail.alt = "";
      thumbnail.loading = index < 6 ? "eager" : "lazy";
      thumbnail.src = prefix + "/artifacts/" + currentBuild().id + "/slide-" + String(index + 1).padStart(3, "0") + ".png";
      button.append(thumbnail);
      button.classList.add("has-thumbnail");
    } else if (currentBuild()?.preview) {
      const frame = node("span", undefined, "thumbnail-frame");
      frame.setAttribute("aria-hidden", "true");
      const thumbnail = node("iframe");
      thumbnail.tabIndex = -1;
      thumbnail.title = page.headline + " · 缩略图";
      thumbnail.loading = index < 6 ? "eager" : "lazy";
      thumbnail.src = prefix + "/artifacts/" + currentBuild().id + "/preview?slide=" + encodeURIComponent(page.slideId);
      frame.append(thumbnail);
      button.append(frame);
      button.classList.add("has-thumbnail");
    }
    button.append(node("span", page.headline, "page-title"));
    button.addEventListener("click", () => {
      selectPage(page.slideId);
      el("outline").querySelector('[aria-current="page"]').focus();
    });
    row.append(button);
    return row;
  }));
  }
  for (const button of el("outline").querySelectorAll("button")) {
    if (button.dataset.pageId === selectedPage) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  sourceList();
  drawPage();
  drawInspector();
  drawAI();
  controls();
  fitStage();
}

function selectPage(pageId) {
  setWorkflow("edit");
  selectedPage = pageId;
  selectedObject = null;
  matches = [];
  selectedRegion = null;
  draw();
  if (matchMedia("(max-width: 900px)").matches) closeLibrary();
  else el("outline").querySelector('[aria-current="page"]')?.scrollIntoView({block:"nearest"});
}

function fitStage() {
  if (!state) return;
  const viewport = el("viewport");
  const ratio = state.deck.canvas.widthPt / state.deck.canvas.heightPt;
  const desktop = matchMedia("(min-width: 901px)").matches;
  const style = getComputedStyle(viewport);
  const height = viewport.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom);
  el("stage").style.width = (desktop ? Math.min(viewport.clientWidth, Math.max(160, height) * ratio) : viewport.clientWidth) + "px";
}
new ResizeObserver(fitStage).observe(el("viewport"));

function closeLibrary() {
  document.querySelector(".workspace").classList.remove("library-open");
  el("mobile-projects").setAttribute("aria-expanded", "false");
}
function showLibrary(panel) {
  if (panel === "assets") activateView("materials");
  else el("slides-panel").hidden = false;
}
el("mobile-projects").addEventListener("click", () => {
  const open = document.querySelector(".workspace").classList.toggle("library-open");
  el("mobile-projects").setAttribute("aria-expanded", String(open));
});
function setFocus(focus) {
  document.querySelector(".workspace").classList.toggle("focus-mode", focus);
  el("focus-mode").setAttribute("aria-pressed", String(focus));
  el("focus-mode").textContent = focus ? "退出专注" : "专注画布";
}
el("focus-mode").addEventListener("click", () => setFocus(el("focus-mode").getAttribute("aria-pressed") !== "true"));
matchMedia("(max-width: 900px)").addEventListener("change", event => { if (event.matches) setFocus(false); });
for (const [id, step] of [["previous-slide", -1], ["next-slide", 1]]) el(id).addEventListener("click", () => {
  const page = state.deck.slides[state.deck.slides.indexOf(slide()) + step];
  if (page) selectPage(page.slideId);
});
el("clear-region").addEventListener("click", () => {
  selectedRegion = null; selectedObject = null; matches = [];
  drawBoxes(); drawInspector(); drawAI(); controls();
});
el("jump-to-edit").addEventListener("click", () => {
  document.querySelector(".inspector").scrollIntoView({block:"start"});
  el("ai-instruction").focus({preventScroll:true});
});
el("back-to-canvas").addEventListener("click", () => {
  el("canvas").scrollIntoView({block:"start"});
  el("canvas").focus({preventScroll:true});
});
function setWorkflow(target) { document.documentElement.dataset.operation = target; }
function workspaceStep() { return currentView === "materials" ? "materials" : "edit"; }

function box(bounds, sweeping) {
  const {widthPt, heightPt} = state.deck.canvas;
  const outline = node("div", undefined, sweeping ? "box sweep" : "box");
  const percent = (value, full) => 100 * value / full + "%";
  outline.style.left = percent(bounds.x, widthPt);
  outline.style.top = percent(bounds.y, heightPt);
  outline.style.width = percent(bounds.w, widthPt);
  outline.style.height = percent(bounds.h, heightPt);
  if (!sweeping && selectedObject && !regionMode) {
    for (const dir of ['nw','ne','sw','se']) {
      const handle=node('span',undefined,'resize-handle '+dir);handle.dataset.resize=dir;outline.append(handle);
    }
  }
  return outline;
}

function drawBoxes(sweep) {
  const selection = objects().filter(object => (matches.length > 1 ?
    matches.includes(object.id) : object.id === selectedObject) && object.boxPt);
  overlay.replaceChildren(...selection.map(object => box(object.boxPt)));
  if (selectedRegion && !sweep) overlay.append(box(selectedRegion, true));
  if (sweep) overlay.append(box(sweep, true));
}

function option(value, label) {
  const result = node("option", label);
  result.value = value;
  return result;
}

function labeled(label, control) {
  const container = node("label", label);
  container.append(control);
  return container;
}

function drawInspector() {
  const picker = el("objects");
  const candidates = matches.length > 1 ? objects().filter(object => matches.includes(object.id)) : objects();
  picker.replaceChildren(option("", matches.length > 1 ? "框选命中 " + matches.length + " 个，选择一个" : "选择对象"));
  for (const object of candidates) picker.append(option(object.id, object.id + " · " + types[object.type]));
  if (matches.length > 1) picker.append(option("__all", "显示本页全部对象"));
  picker.value = selectedObject || "";
  const panel = el("selection");
  panel.replaceChildren();
  const selected = objects().find(object => object.id === selectedObject);
  if (!selected) return;
  el('manual').open=true;
  panel.append(node("p", selectedPage + " / " + selected.id, "target-id"));
  const form = node("form");
  const fields = {};
  let textField, assetField, dataEditor;
  const styleFields={};
  if (["text", "shape"].includes(selected.type)) {
    textField = document.createElement("textarea");
    textField.value = textValue(selected, slide());
    textField.id = "object-text";
    form.append(labeled("对象文字", textField));
  }
  if (selected.type === "image") {
    assetField = node("select");
    assetField.replaceChildren(...state.assets.map(asset => option(asset.assetId, asset.assetId)));
    assetField.value = selected.assetRef;
    form.append(labeled("替换图片", assetField));
  }
  if(typeof objectDataEditor==='function')dataEditor=objectDataEditor(selected,form);
  if (['text','shape'].includes(selected.type)) {
    const style=state.theme.textStyles[selected.style];
    const grid=node('div',undefined,'coordinates');
    const size=node('input');size.type='number';size.min='1';size.max='400';size.value=style.fontSize;size.id='object-font-size';styleFields.fontSize={input:size,value:style.fontSize};grid.append(labeled('字号',size));
    const color=node('input');color.type='color';color.value='#'+(state.theme.colors[style.color]||style.color);color.id='object-color';styleFields.color={input:color,value:color.value.slice(1)};grid.append(labeled('文字颜色',color));form.append(grid);
    const font=node('select');font.id='object-font-family';
    const fontValue=style.fontFamily||state.theme.fontFamily;
    for (const name of [...new Set([fontValue,'Microsoft YaHei','Arial','Calibri','SimSun','KaiTi'])]) font.append(option(name,name));
    font.value=fontValue;styleFields.fontFamily={input:font,value:fontValue};form.append(labeled('字体',font));
    const align=node('select');align.id='object-align';for (const [value,label] of [['left','左对齐'],['center','居中'],['right','右对齐']]) align.append(option(value,label));align.value=style.align;styleFields.align={input:align,value:style.align};form.append(labeled('文字对齐',align));
    const toggles=node('div',undefined,'object-tools');
    for (const [key,label] of [['bold','加粗'],['italic','斜体'],['underline','下划线']]) {
      const input=node('input');input.type='checkbox';input.checked=Boolean(style[key]);input.id='object-'+key;styleFields[key]={input,value:input.checked};toggles.append(labeled(label,input));
    }
    form.append(toggles);
    if (selected.type==='shape') {
      const fill=node('input');fill.type='color';fill.value='#'+(state.theme.colors[selected.fill]||selected.fill);fill.id='object-fill';styleFields.fill={input:fill,value:fill.value.slice(1)};form.append(labeled('填充颜色',fill));
    }
  }
  if (selected.boxPt) {
    const grid = node("div", undefined, "coordinates");
    for (const [key, label] of Object.entries({x: "X", y: "Y", w: "宽", h: "高"})) {
      const input = node("input");
      input.type = "number";
      input.step = "any";
      input.min = key === "x" || key === "y" ? 0 : 0.01;
      input.required = true;
      input.value = selected.boxPt[key];
      fields[key] = input;
      grid.append(labeled(label + " (pt)", input));
    }
    form.append(grid);
  }
  if (!form.childElementCount) {
    panel.append(node("p", "连线位置随绑定节点更新。", "muted"));
    return;
  }
  const save = node("button", "保存对象修改", "primary");
  save.type = "submit";
  save.disabled = busy;
  form.append(save);
  form.addEventListener("submit", event => {
    event.preventDefault();
    const operations = [];
    const change = (op, value) => operations.push({slideId: selectedPage, elementId: selected.id, op, value});
    if (textField && textField.value !== textValue(selected, slide())) change("setText", textField.value);
    if (assetField && assetField.value !== selected.assetRef) change("replaceAsset", assetField.value);
    const coordinates = Object.fromEntries(Object.entries(fields).filter(([k, input]) =>
      input.valueAsNumber !== selected.boxPt[k]).map(([k, input]) => [k, input.valueAsNumber]));
    if (Object.keys(coordinates).length) change("setBox", coordinates);
    const styling={};
    for (const [key,{input,value}] of Object.entries(styleFields)) {
      const current=input.type==='checkbox'?input.checked:input.type==='number'?input.valueAsNumber:input.type==='color'?input.value.slice(1):input.value;
      if (current!==value) styling[key]=current;
    }
    if (Object.keys(styling).length) change('setStyle',styling);
    if(dataEditor){try{const changeData=dataEditor();if(changeData)change('updateData',changeData);}catch(error){return notice(error.message,'failed');}}
    if (!operations.length) return notice("当前对象没有修改。");
    submit("patch", JSON.stringify({schemaVersion: 1, baseRevision: state.deck.revision, operations}));
  });
  panel.append(form);
}

function point(event) {
  const bounds = overlay.getBoundingClientRect();
  const {widthPt, heightPt} = state.deck.canvas;
  const ratio = (position, start, size) => Math.min(1, Math.max(0, (position - start) / size));
  return {x: widthPt * ratio(event.clientX, bounds.left, bounds.width),
    y: heightPt * ratio(event.clientY, bounds.top, bounds.height)};
}

function region(a, b) {
  return {x: Math.min(a.x, b.x), y: Math.min(a.y, b.y), w: Math.abs(a.x - b.x), h: Math.abs(a.y - b.y)};
}

function contains(box, point) {
  return point.x >= box.x && point.x <= box.x + box.w && point.y >= box.y && point.y <= box.y + box.h;
}

overlay.addEventListener("pointerdown", event => {
  if (!event.isPrimary || event.button !== 0 || busy || event.target.isContentEditable) return;
  gesture = {pointerId: event.pointerId, start: point(event), clientX: event.clientX, clientY: event.clientY};
  if (!regionMode) {
    const hit=event.target.dataset.resize?objects().find(o=>o.id===selectedObject):objects().slice().reverse().find(o=>o.boxPt&&contains(o.boxPt,gesture.start));
    if (hit) {
      if(event.shiftKey&&!event.target.dataset.resize){
        const ids=matches.length?new Set(matches):new Set(selectedObject?[selectedObject]:[]);
        if(ids.has(hit.id))ids.delete(hit.id);else ids.add(hit.id);
        matches=[...ids];selectedObject=matches.length===1?matches[0]:null;
        selectedRegion=typeof selectionBounds==='function'?selectionBounds():null;
        gesture=null;drawBoxes();drawInspector();drawAI();controls();return;
      }
      if(matches.length>1&&matches.includes(hit.id)&&!event.target.dataset.resize){
        Object.assign(gesture,{mode:'group',items:objects().filter(o=>matches.includes(o.id)&&o.boxPt).map(o=>({id:o.id,box:{...o.boxPt}})),bounds:selectionBounds()});
        overlay.setPointerCapture(event.pointerId);return;
      }
      selectedObject=hit.id;matches=[];selectedRegion={...hit.boxPt};
      Object.assign(gesture,{mode:event.target.dataset.resize?'resize':'move',dir:event.target.dataset.resize,object:hit,original:{...hit.boxPt}});
      drawBoxes();drawInspector();drawAI();controls();
    }
  }
  overlay.setPointerCapture(event.pointerId);
});
const dragged = event => Math.hypot(event.clientX - gesture.clientX, event.clientY - gesture.clientY) >= 6;

function gestureBox(event) {
  const now=point(event),dx=now.x-gesture.start.x,dy=now.y-gesture.start.y,b={...gesture.original};
  const {widthPt:w,heightPt:h}=state.deck.canvas;
  if (gesture.mode==='move') {b.x=Math.max(0,Math.min(w-b.w,b.x+dx));b.y=Math.max(0,Math.min(h-b.h,b.y+dy));}
  else {
    const right=b.x+b.w,bottom=b.y+b.h;
    if (gesture.dir.includes('e')) b.w=Math.max(8,Math.min(w-b.x,b.w+dx));
    if (gesture.dir.includes('s')) b.h=Math.max(8,Math.min(h-b.y,b.h+dy));
    if (gesture.dir.includes('w')) {b.x=Math.max(0,Math.min(right-8,b.x+dx));b.w=right-b.x;}
    if (gesture.dir.includes('n')) {b.y=Math.max(0,Math.min(bottom-8,b.y+dy));b.h=bottom-b.y;}
  }
  return b;
}

function liveObjectBox(id,bounds) {
  const object=el('visual').querySelector('iframe')?.contentDocument?.querySelector('[data-element="'+CSS.escape(id)+'"]');
  if (object) for (const [key,property] of [['x','left'],['y','top'],['w','width'],['h','height']]) object.style[property]=bounds[key]+'px';
}
overlay.addEventListener("pointermove", event => {
  if(gesture?.pointerId===event.pointerId&&gesture.mode==='group'&&dragged(event)){
    const delta=groupDelta(event);overlay.replaceChildren(...gesture.items.map(item=>{const b={...item.box,x:item.box.x+delta.x,y:item.box.y+delta.y};liveObjectBox(item.id,b);return box(b);}));return;
  }
  if (gesture?.pointerId===event.pointerId && gesture.mode && dragged(event)) {
    const bounds=gestureBox(event);liveObjectBox(gesture.object.id,bounds);
    overlay.replaceChildren(box(bounds));return;
  }
  if (gesture?.pointerId === event.pointerId && dragged(event)) drawBoxes(region(gesture.start, point(event)));
});
overlay.addEventListener("pointerup", event => {
  if (gesture?.pointerId !== event.pointerId) return;
  if(gesture.mode==='group'){
    const saved=gesture,delta=groupDelta(event),moved=dragged(event);gesture=null;
    for(const item of saved.items)liveObjectBox(item.id,item.box);
    if(moved&&(delta.x||delta.y))editObjects(saved.items.map(item=>objectOperation(item.id,'setBox',{x:item.box.x+delta.x,y:item.box.y+delta.y})));
    return;
  }
  if (gesture.mode) {
    const moving=dragged(event),saved=gesture,next=gestureBox(event);gesture=null;
    liveObjectBox(saved.object.id,saved.original);selectedRegion=next;
    drawBoxes();drawInspector();drawAI();controls();
    if (moving && JSON.stringify(next)!==JSON.stringify(saved.original)) submit('patch',JSON.stringify({baseRevision:state.deck.revision,operations:[{slideId:selectedPage,elementId:saved.object.id,op:'setBox',value:next}]}));
    return;
  }
  const end = point(event);
  if (dragged(event)) {
    const bounds = region(gesture.start, end);
    selectedRegion = bounds.w > 0 && bounds.h > 0 ? bounds : null;
    matches = regionMode ? [] : objects().filter(object => {
      const b = object.boxPt;
      return b && contains(bounds, {x: b.x + b.w / 2, y: b.y + b.h / 2});
    }).map(object => object.id);
    selectedObject = matches.length === 1 ? matches[0] : null;
  } else {
    matches = [];
    selectedObject = objects().slice().reverse().find(object => object.boxPt && contains(object.boxPt, end))?.id || null;
    selectedRegion = objects().find(object => object.id === selectedObject)?.boxPt || null;
  }
  gesture = null;
  drawBoxes();
  drawInspector();
  drawAI();
  controls();
});
overlay.addEventListener("lostpointercapture", () => {
  if (gesture) { gesture = null; drawBoxes(); }
});

el("objects").addEventListener("change", event => {
  selectedObject = event.target.value === "__all" ? null : event.target.value;
  matches = [];
  selectedRegion = objects().find(object => object.id === selectedObject)?.boxPt || null;
  drawBoxes();
  drawInspector();
  drawAI();
  controls();
});
for (const view of ["office", "browser"]) el(view).addEventListener("click", () => { mode = view; drawPage(); });
el("slide-picker").addEventListener("change", event => selectPage(event.target.value));
document.addEventListener("click", event => {
  if (!exportMenu.contains(event.target)) exportMenu.open = false;
});
exportMenu.addEventListener("keydown", event => {
  if (event.key === "Escape") {
    exportMenu.open = false;
    exportMenu.querySelector("summary").focus();
  }
});
function exportAction(action, body) {
  exportMenu.open = false;
  exportMenu.querySelector("summary").focus();
  submit(action, body);
}
el("build").addEventListener("click", () => exportAction("build"));
el("build-preview").addEventListener("click", () => submit("build"));
el("render").addEventListener("click", () => exportAction("render", JSON.stringify({buildId: currentBuild().id})));
el("upload").addEventListener("submit", async event => {
  event.preventDefault();
  const files=[...el('material-file').files],source=el('source-id').value,origin=el('origin').value;
  for(const file of files) {const done=await submit("upload", file, {
    "X-Filename": encodeURIComponent(file.name),
    "X-Source-ID": files.length===1&&source?source:'source_'+crypto.randomUUID().slice(0,12),
    "X-Source-Origin": encodeURIComponent(origin||file.name)
  });if(done?.status!=='completed')break;}
});
el("plan").addEventListener("submit", event => {
  event.preventDefault();
  submit("plan", el("plan-file").files[0]);
});

async function drawTaskHistory() {
  const history = el("task-history");
  history.hidden = !state.job;
  if (!state.job) return;
  const runId = state.job.id;
  if (state.job.action === "agent") {
    try {
      const trace = await json(prefix + "/api/agent/runs/" + runId + "/trace");
      if (state.job?.id === runId) {
        renderTaskTrace(trace, el("task-events"));
        if (trace.pendingQuestion) history.open = true;
      }
    } catch (error) { if (state.job?.id === runId) el("task-events").textContent = "执行记录暂时无法读取：" + error.message; }
    return;
  }
  const target = state.job.lastSeq;
  const events = [];
  let after = 0;
  while (after < target) {
    const result = await json(prefix + "/api/agent/runs/" + runId + "/events?after=" + after);
    if (!result.events.length) break;
    events.push(...result.events);
    after = result.events.at(-1).seq;
  }
  if (state.job?.id !== runId) return;
  const list = node("ol");
  list.append(...events
    .filter(event => state.job.action !== "agent" || event.type.startsWith("agent.") || event.type.startsWith("run."))
    .filter(event => event.payload.stage || event.payload.message)
    .map(event => node("li", event.payload.message || event.payload.stage)));
  el("task-events").replaceChildren(list);
}

async function waitForJob() {
  while (state.job?.status === "running") {
    notice(state.job.stage + "…", "running");
    await new Promise(resolve => setTimeout(resolve, 500));
    const revision = state.job.revision;
    await refresh();
    if (currentView === "tasks" && state.job?.revision !== revision) await drawTaskHistory();
  }
  if (state.job) {
    const job = state.job;
    const gaps = (job.result?.gaps || []).map(gap => typeof gap === "string" ? gap : Object.values(gap).join(" · "));
    notice([job.message, ...gaps].join("\n"), job.status, job.error);
    await drawTaskHistory();
    if (currentView === "tasks") await drawRecentTasks();
    if (job.status === "completed" && job.action === "upload") el("upload").reset();
    if (job.status === "completed" && job.action === "plan") el("plan").reset();
    if (job.status === "completed" && job.action === "render") mode = "office";
    if (job.status==='completed' && job.action.startsWith('outline-') && typeof loadOutlineView==='function') await loadOutlineView();
    if(job.status==='completed' && job.result?.selectedSlideId)selectedPage=job.result.selectedSlideId;
    if (job.status === "completed" && ["ai-plan", "ai-apply", "ai-revise", "agent"].includes(job.action)) {
      mode = "browser";
      selectedRegion = null;
      selectedObject = null;
      matches = [];
      if (["ai-plan", "agent"].includes(job.action)) selectedPage = state.deck.slides[0].slideId;
      showLibrary("slides");
      await updateProjects();
      if (job.action === "agent") activateView("editor");
    }
  } else notice("");
}

async function submit(action, body = "{}", extra = {}) {
  if (busy) return;
  if (action==='patch') body=JSON.stringify({...JSON.parse(body),manual:true});
  busy = true;
  setWorkflow(({upload:"materials",plan:"generate","ai-plan":"generate","ai-revise":"edit",
    "ai-apply":"edit",patch:"edit",build:"export",render:"export"})[action] || workspaceStep());
  controls();
  try {
    state.job = await json(prefix + "/api/" + action, {
      method: "POST", body,
      headers: {"X-Pptflow": "workbench", "X-Project-Token": state.token, "X-Request-ID": crypto.randomUUID(), ...extra}
    });
    await waitForJob();
    if (action === "ai-revise" && state.proposal && state.job?.status === "completed") {
      proposalRegions.set(state.proposal.id, JSON.parse(body).region);
    }
    draw();
    return state.job;
  } catch (error) {
    notice(error.message || "本机工作台连接中断，请检查服务后刷新。", "failed");
    try { await refresh(); draw(); } catch { /* Keep the last project view if the server stopped. */ }
    return null;
  } finally {
    busy = false;
    controls();
  }
}

(async () => {
  try {
    await refresh();
    applyAppearance(state.appearance);
    activateView(viewFromHash(), false);
    modelInfo();
    await updateProjects();
    busy = state.job?.status === "running";
    draw();
    await waitForJob();
    busy = false;
    draw();
  } catch (error) {
    notice(error.message, "failed");
  }
})();

function drawAI() {
  const panel = el("proposal");
  const suggested = state.proposal;
  const suggestedRegion = suggested && (proposalRegions.get(suggested.id) || suggested.region);
  const sameRegion = suggestedRegion && selectedRegion && ["x","y","w","h"].every(
    field => Math.abs(suggestedRegion[field] - selectedRegion[field]) < .01);
  panel.hidden = !suggested || suggested.slideId !== selectedPage || !sameRegion;
  panel.replaceChildren();
  el("pick-region").setAttribute("aria-pressed", String(regionMode));
  overlay.classList.toggle("region-mode", regionMode);
  const all = selectedRegion && selectedRegion.x === 0 && selectedRegion.y === 0 &&
    selectedRegion.w === state.deck.canvas.widthPt && selectedRegion.h === state.deck.canvas.heightPt;
  el("selection-label").textContent = !selectedRegion ? "尚未选择区域" : all ? "已选择整页" : "已选择局部区域";
  el("clear-region").hidden = !selectedRegion;
  document.querySelector(".selection-tools").dataset.selected = String(Boolean(selectedRegion));
  el("selection-bridge").hidden = !selectedRegion;
  el("selection-caption").textContent = el("selection-label").textContent;
  if (selectedRegion) {
    const hits = objects().filter(({boxPt: b}) => b &&
      b.x < selectedRegion.x + selectedRegion.w && b.x + b.w > selectedRegion.x &&
      b.y < selectedRegion.y + selectedRegion.h && b.y + b.h > selectedRegion.y).length;
    el("region-info").textContent = hits ? "选区内有 " + hits + " 个对象。" : "已选中空白区域，可以要求添加内容。";
  } else el("region-info").textContent = "拖出任意区域，可框住对象或空白。";
  if (panel.hidden) return;
  const labels = {setText: "改字", setStyle: "调整样式", setBox: "调整位置或尺寸",
    replaceAsset: "替换图片", addElement: "新增对象", removeElement: "移除对象"};
  const list = node("ul");
  for (const op of suggested.operations) {
    const before = objects().find(object => object.id === op.elementId);
    const detail = op.op === "setText" ? "：" + textValue(before, slide()) + " → " + op.value
      : op.op === "addElement" && op.value.text ? "：" + op.value.text
      : op.op === "setBox" ? "：" + Object.entries(op.value).map(([k,v]) => k + " " + v).join("，") : "";
    list.append(node("li", labels[op.op] + " · " + op.elementId + detail));
  }
  const apply = node("button", "应用并刷新预览", "primary");
  apply.addEventListener("click", () => submit("ai-apply", JSON.stringify({id: suggested.id})));
  apply.classList.add("apply-proposal");
  panel.append(node("strong", "修改建议"), list, apply);
}

async function updateProjects() {
  const projects = await json(prefix + "/api/projects");
  el("projects").replaceChildren(...projects.map(project => option(project.url, project.name)));
  el("projects").value = location.pathname;
}

async function saveSetting(action, payload) {
  return json(prefix + "/api/" + action, {method:"POST", body:JSON.stringify(payload), headers:{"X-Pptflow":"workbench"}});
}

function modelInfo() {
  const model = state.model;
  const check = model.check || {status:"untested",message:"连接尚未测试"};
  el("model-info").textContent = model.model === "REPLACE_WITH_AVAILABLE_MODEL" ? "填写模型服务的接口与模型名。" : model.model + " · " + model.host;
  el("open-model").disabled = false;
  el("open-model").dataset.connection = !model.ready ? "missing" : check.status;
  el("model-label").textContent = !model.ready ? "设置模型" :
    ({passed:"模型已验证",failed:"模型连接异常",testing:"测试连接中"})[check.status] || "模型待测试";
  const result = el("connection-result");
  result.dataset.kind = check.status;
  result.replaceChildren(node("strong", !model.ready ? "请配置模型密钥" : check.message));
  if (check.hint) result.append(node("p", check.hint));
  if (check.latencyMs !== undefined) result.append(node("p", "响应耗时 " + (check.latencyMs / 1000).toFixed(1) + " 秒"));
  drawGenerationContext();
}

function drawGenerationContext() {
  el("generation-source-count").textContent = state.sources.length + " 份";
  const sources = state.sources.slice(0, 5).map(source => node("li", source.name));
  if (!sources.length) sources.push(node("li", "尚未导入资料，可先根据主题起稿。", "context-empty"));
  if (state.sources.length > 5) sources.push(node("li", "另有 " + (state.sources.length - 5) + " 份资料"));
  el("generation-sources").replaceChildren(...sources);
  el("generation-model").textContent = state.model.ready ? state.model.model : "尚未连接";
  el("generation-model").title = state.model.host;
  const check = state.model.check?.status || "untested";
  el("generation-model-status").hidden = !state.model.ready;
  el("generation-model-status").dataset.state = check;
  el("generation-model-status").textContent = ({passed:"连接已验证",failed:"连接测试失败，请检查设置",testing:"正在测试连接",untested:"配置已保存，连接尚未测试"})[check] || "连接尚未测试";
  el("generation-connect").textContent = state.model.ready ? "查看模型设置" : "设置模型";
  el("generate-info").textContent = state.model.ready ? (state.sources.length ? "将使用已导入资料与项目布局生成可编辑初稿。" : "将结合主题与项目布局生成可编辑初稿。") : "可以先填写要求，再连接模型。已填写内容会保留。";
  el("generation-scope").textContent = state.build ? "生成后将更新当前文稿的全部页面，并保存新修订。" : "初稿包含页面、讲稿和可编辑 PPTX。";
}

el("projects").addEventListener("change", event => { if (event.target.value) location.assign(event.target.value); });
el("open-new").addEventListener("click", () => el("new-dialog").showModal());
el("new-project").addEventListener("submit", async event => {
  event.preventDefault();
  const button = event.currentTarget.querySelector('[type="submit"]');
  button.disabled = true;
  try {
    const created = await saveSetting("new-project", {title: el("new-title").value});
    location.assign(created.url);
  } catch (error) {
    el("new-project").querySelector(".dialog-message").textContent = error.message;
    button.disabled = false;
  }
});
for (const button of document.querySelectorAll("[data-close]")) button.addEventListener("click", () => el(button.dataset.close).close());
el("open-model").addEventListener("click", () => {
  modelInfo();
  el("model-protocol").value = state.model.protocol;
  el("model-endpoint").value = state.model.endpoint;
  el("model-name").value = state.model.model === "REPLACE_WITH_AVAILABLE_MODEL" ? "" : state.model.model;
  el("model-connect").querySelector(".dialog-message").textContent = "";
  openSettings("main");
});
function hideKey() {
  el("model-key").type = "password";
  el("toggle-key").textContent = "显示";
  el("toggle-key").setAttribute("aria-label", "显示密钥");
  el("toggle-key").setAttribute("aria-pressed", "false");
}
el("toggle-key").addEventListener("click", () => {
  if (el("model-key").type === "text") hideKey();
  else {
    el("model-key").type = "text";
    el("toggle-key").textContent = "隐藏";
    el("toggle-key").setAttribute("aria-label", "隐藏密钥");
    el("toggle-key").setAttribute("aria-pressed", "true");
  }
});

async function configureModel(test) {
  if (testingModel || !el("model-connect").reportValidity()) return;
  testingModel = true;
  for (const control of el("model-connect").querySelectorAll("input, select, button")) control.disabled = true;
  el("model-connect").querySelector(".dialog-message").textContent = "";
  try {
    state.model = await saveSetting("model", {
      key: el("model-key").value, protocol: el("model-protocol").value,
      endpoint: el("model-endpoint").value, model: el("model-name").value
    });
    el("model-key").value = "";
    hideKey();
    modelInfo();
    if (test) {
      el("connection-result").dataset.kind = "testing";
      el("connection-result").textContent = "正在请求模型并检查 JSON 响应…";
      state.model = await saveSetting("model-test", {});
      modelInfo();
    } else {
      const message = el("model-connect").querySelector(".dialog-message");
      message.dataset.kind = "saved";
      message.textContent = "主模型配置已保存。";
    }
  } catch (error) {
    const message = el("model-connect").querySelector(".dialog-message");
    message.dataset.kind = "failed";
    message.textContent = error.message;
  } finally {
    testingModel = false;
    for (const control of el("model-connect").querySelectorAll("input, select, button")) control.disabled = false;
  }
}
el("model-connect").addEventListener("submit", event => {
  event.preventDefault();
  configureModel(false);
});
el("test-model").addEventListener("click", () => configureModel(true));
el("fix-model").addEventListener("click", () => openSettings(el('fix-model').dataset.modelRole==='image'?'image':'main'));
el("recover-build").addEventListener("click", () => submit("build"));
async function controlTask(action, task = state.job) {
  if (!task || controlInFlight || (['resume','extend','rebase'].includes(action) && busy)) return;
  if (action === 'resume' && retryTime(task) > Date.now()) { updateRunControls(); return; }
  const continuing = ['resume','extend','rebase'].includes(action);
  controlInFlight = true;
  if (continuing) busy = true;
  controls();
  try {
    const updated = await json(prefix + "/api/agent/runs/" + task.id + (action==='rebase'?'/continue':"/control"), {
      method: "POST", body: JSON.stringify(action==='rebase'?{revision:task.revision,projectToken:state.token}:{action, revision: task.revision}),
      headers: {"X-Pptflow": "workbench", "X-Project-Token": state.token,"X-Request-ID":crypto.randomUUID()}
    });
    if (continuing) state.job = updated;
    controlInFlight = false;
    controls();
    if (continuing) {
      await waitForJob();
    }
    await refresh();
    notice(state.job.status === 'running' ? state.job.stage+'…' : state.job.message,state.job.status,state.job.error);
    await drawTaskHistory();
    if (currentView === 'tasks') await drawRecentTasks();
    draw();
  } catch (error) {
    notice(error.message, "failed");
  } finally {
    controlInFlight = false;
    if (continuing) busy = false;
    controls();
  }
}
for (const action of ['cancel']) el(action+'-task').addEventListener('click',()=>controlTask(action));
el("restore-proposal").addEventListener("click", () => {
  const proposal = state.proposal;
  if (busy || !proposal?.region) return;
  activateView("editor");
  selectedPage = proposal.slideId;
  selectedRegion = {...proposal.region};
  proposalRegions.set(proposal.id, {...proposal.region});
  draw();
});
for (const button of document.querySelectorAll("[data-prompt]")) button.addEventListener("click", () => {
  el("ai-instruction").value = button.dataset.prompt;
  el("ai-instruction").focus();
});
el("open-generate").addEventListener("click", () => {
  if (!generationInitialized) {
    el("topic").value = state.brief.purpose;
    el("audience").value = state.brief.audience === "待填写" ? "普通听众" : state.brief.audience;
    el("duration").value = state.brief.durationMinutes;
    el("scene").value = state.brief.scene;
    generationInitialized = true;
  }
  drawGenerationContext();
  setWorkflow("generate");
  el("generate-dialog").showModal();
});
el("generation-connect").addEventListener("click", () => el("open-model").click());
el("generate-dialog").addEventListener("close", () => { if (!busy) setWorkflow(workspaceStep()); });
el("ai-generate").addEventListener("submit",event=>{event.preventDefault();createOutlineFromForm().catch(error=>{el('outline-status').textContent=error.message;});});
el("pick-region").addEventListener("click", () => {
  regionMode = !regionMode;
  if (regionMode) el("region-info").textContent = "在预览上拖动鼠标或手指，划出选区。";
  el("pick-region").setAttribute("aria-pressed", String(regionMode));
  overlay.classList.toggle("region-mode", regionMode);
});
el("whole-page").addEventListener("click", () => {
  const {widthPt, heightPt} = state.deck.canvas;
  selectedObject = null;
  matches = [];
  selectedRegion = {x:0, y:0, w:widthPt, h:heightPt};
  drawBoxes(); drawInspector(); drawAI(); controls();
});
el("ai-edit").addEventListener("submit", event => {
  event.preventDefault();
  if (!state.model.ready) { el("open-model").click(); return; }
  submit("ai-revise", JSON.stringify({slideId:selectedPage, region:selectedRegion, instruction:el("ai-instruction").value,applyDirectly:true}));
});



async function editObjects(operations) {
  if (!operations.length || busy) return;
  await submit('patch',JSON.stringify({baseRevision:state.deck.revision,operations}));
}
const objectOperation=(id,op,value)=>({slideId:selectedPage,elementId:id,op,value});
async function addCanvasObject(value) {
  const id='object_'+crypto.randomUUID().slice(0,8);
  await editObjects([objectOperation(id,'addElement',value)]);
  if (objects().some(o=>o.id===id)) {selectedObject=id;selectedRegion=objects().find(o=>o.id===id).boxPt;drawBoxes();drawInspector();drawAI();controls();}
}
function newObjectBox() {
  const {widthPt:w,heightPt:h}=state.deck.canvas;return {x:w*.2,y:h*.3,w:Math.min(320,w*.6),h:Math.min(90,h*.25)};
}
el('insert-text').addEventListener('click',()=>addCanvasObject({type:'text',text:'双击编辑文字',style:'body',boxPt:newObjectBox()}));
el('insert-shape').addEventListener('click',()=>addCanvasObject({type:'shape',shape:'rect',fill:'accent',style:'body',boxPt:newObjectBox()}));
el('insert-image').addEventListener('click',()=>el('insert-image-file').click());
el('insert-image-file').addEventListener('change',async event=>{
  const file=event.target.files[0];if(!file || busy)return;
  await submit('upload',file,{'X-Filename':encodeURIComponent(file.name),'X-Source-ID':'image_'+crypto.randomUUID().slice(0,8),'X-Source-Origin':encodeURIComponent('用户插入的图片')});
  if(state.job?.status==='completed' && state.assets.length) await addCanvasObject({type:'image',assetRef:state.assets.at(-1).assetId,fit:'contain',boxPt:newObjectBox()});
  event.target.value='';
});
el('duplicate-object').addEventListener('click',()=>{
  const selected=objects().find(o=>o.id===selectedObject);if(!selected)return;
  const value=structuredClone(selected);delete value.id;
  if(value.boxPt){value.boxPt.x=Math.min(state.deck.canvas.widthPt-value.boxPt.w,value.boxPt.x+16);value.boxPt.y=Math.min(state.deck.canvas.heightPt-value.boxPt.h,value.boxPt.y+16);}
  addCanvasObject(value);
});
el('delete-object').addEventListener('click',()=>{if(selectedObject)editObjects([objectOperation(selectedObject,'removeElement',{})]);});
for(const [id,front] of [['front-object',true],['back-object',false]])el(id).addEventListener('click',()=>{
  const index=objects().findIndex(o=>o.id===selectedObject),target=front?objects().length-1:0;
  if(index>=0 && index!==target)editObjects([objectOperation(selectedObject,'setOrder',{index:target})]);
});
overlay.addEventListener('dblclick',event=>{
  if(busy || regionMode || overlay.querySelector('.inline-text-editor'))return;
  const object=objects().find(o=>o.id===selectedObject);if(!object || !['text','shape'].includes(object.type))return;
  const editor=node('div',textValue(object,slide()),'inline-text-editor');editor.contentEditable='true';editor.setAttribute('role','textbox');editor.setAttribute('aria-label','编辑对象文字');
  const bounds=object.boxPt,canvas=state.deck.canvas,style=state.theme.textStyles[object.style];
  Object.assign(editor.style,{left:100*bounds.x/canvas.widthPt+'%',top:100*bounds.y/canvas.heightPt+'%',width:100*bounds.w/canvas.widthPt+'%',minHeight:100*bounds.h/canvas.heightPt+'%',fontSize:style.fontSize+'px',fontFamily:style.fontFamily||state.theme.fontFamily,color:'#'+(state.theme.colors[style.color]||style.color),fontWeight:style.bold?'700':'400',textAlign:style.align});
  let cancelled=false;
  editor.addEventListener('pointerdown',e=>e.stopPropagation());
  editor.addEventListener('keydown',e=>{e.stopPropagation();if(e.key==='Escape'){cancelled=true;editor.blur();}if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();editor.blur();}});
  editor.addEventListener('blur',()=>{const text=editor.innerText;editor.remove();if(!cancelled && text!==textValue(object,slide()))editObjects([objectOperation(object.id,'setText',text)]);},{once:true});
  overlay.append(editor);editor.focus();const range=document.createRange();range.selectNodeContents(editor);const selection=getSelection();selection.removeAllRanges();selection.addRange(range);
});
document.addEventListener('keydown',event=>{
  if(busy || currentView!=='editor' || !selectedObject || ['INPUT','TEXTAREA','SELECT'].includes(event.target.tagName) || event.target.isContentEditable)return;
  if(event.key==='Delete'||event.key==='Backspace'){event.preventDefault();el('delete-object').click();}
});
