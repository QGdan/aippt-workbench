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
const currentTemplate = () => localStorage.getItem('ppt-template:'+prefix)||'auto';
const currentComposition = () => {const value=localStorage.getItem('ppt-composition:'+prefix);return ['template','editorial','swiss'].includes(value)?value:'auto';};
const textValue = (object, page) => object.textFrom === "headline" ? page.headline : object.text || "";
const objects = () => slide().elements;

function node(tag, text, className) {
  const result = document.createElement(tag);
  if (text !== undefined) result.textContent = text;
  if (className) result.className = className;
  return result;
}

function notice(message, kind = "", detail = null) {
  if(state?.job?.result?.status==="request_limit" && String(message||"").includes("额度"))message="历史记录：当时因旧限制停止；当前版本不再施加该限制。";
  el("status").dataset.kind = kind;
  el("status").textContent = message;
  el("task-panel").dataset.kind = kind;
  el("task-panel").dataset.activeRun=state?.job?.id||'';
  if(message && !state?.job)el('task-panel').parentElement.hidden=false;
  el("status-hint").textContent = detail?.httpStatus===429?'上游暂时限流或繁忙，可稍后重试本次请求。':detail?.hint || "";
  el("status-hint").hidden = !detail?.hint;
  el("fix-model").hidden = !detail || !['credentials','endpoint','request','forbidden','gateway'].includes(detail.code);
  el('fix-model').dataset.modelRole=detail?.providerRole || 'main';
  el('fix-model').textContent=detail?.providerRole==='image'?'配置生图模型':'修改模型连接';
  el("recover-build").hidden = kind !== "failed" || !state || Boolean(currentBuild()?.preview);
  el("task-panel").hidden = !message;
  updateTaskNavigation(message, kind);
  updateRunControls();
  if(typeof drawRunProgress==='function'&&state)drawRunProgress();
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
  // Retired annotation jobs remain readable under historical records only.
  if(state.job?.action==='template-analyze' && state.job.status!=='running'){
    state.job=null;
    state.execution=null;
  }
  if(typeof drawTemplatePreference==='function')drawTemplatePreference();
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
  el("office").disabled = busy || !build;
  // Never point a current revision's download at an earlier AI draft.
  const delivered=state.delivery?.buildId&&(!build||state.delivery.buildId===build.id)?state.delivery:null;
  const verified=build?.reviewed&&build.office;
  el("export-help").textContent = delivered?.status==='stale' ? "当前修改尚未导出。下方文件来自上次交付。" :
    delivered ? (delivered.qualityStatus==='passed'?'当前交付已通过检查。':'已导出当前交付，可在任务记录中查看检查结果。') :
    !build ? "构建当前修订后即可下载 PPTX。" : verified ? "当前修订已通过 PowerPoint 编辑回读和逐页检查。" :
    !build.office ? "运行 PowerPoint 导图后可下载当前修订的 PDF。" : "下方是当前修订的候选稿，尚未完成审核。";
  el("export-revision").textContent = "当前修订 " + state.deck.revision;
  el("export-state").textContent = delivered ? (delivered.status==='current'?'当前交付':'上次交付') :
    !build ? "尚未构建" : verified ? "PPTX 与 PDF 已审核" : build.office ? "候选 PPTX 与 PDF" : "候选 PPTX · PDF 待导图";
  for (const format of ["pptx", "pdf"]) {
    const link = el(format);
    link.hidden = !delivered && (!build || (format === "pdf" && !build.office));
    link.textContent=(delivered||verified?'下载 ':'下载候选 ')+format.toUpperCase();
    if (link.hidden) link.removeAttribute("href");
    else link.href = prefix + "/artifacts/" + (delivered?.buildId||build.id) + "/deck." + format + (format==='pdf'&&delivered?'?render='+encodeURIComponent(delivered.render):'');
  }
  for (const button of document.querySelectorAll("#ai-edit button, #upload button, #plan button, #ai-generate button, #selection button")) button.disabled = busy;
  
  el("open-generate").disabled = busy;
  el("pick-region").disabled = busy || el("overlay").hidden;
  el("whole-page").disabled = busy;
  el("clear-region").disabled = busy;
  el("jump-to-edit").disabled = busy;
  el("ask-ai").disabled = busy || !selectedRegion;
  el('polish-deck').disabled=busy||!state.model.ready;
  el('polish-page').disabled=busy||!state.model.ready||!selectedPage;
  el('delete-object').disabled=busy||!(selectedObject||matches.length);
  el("recover-build").disabled = busy;
  updateRunControls();
  el("restore-proposal").disabled = busy;
  el("project-panel").inert = busy;
  el("task-panel").setAttribute("aria-busy", String(busy));
  if(typeof outlineControls==='function')outlineControls();
  if(typeof desktopControls==='function')desktopControls();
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
  const actualOffice = mode === "office" || Boolean(state.officeSource && build?.office);
  const preview = build && (actualOffice ? build.office : build.preview);
  const url = preview ? (prefix + "/artifacts/" + build.id + (actualOffice ?
    "/slide-" + String(index + 1).padStart(3, "0") + ".png" : "/preview?slide=" + encodeURIComponent(selectedPage))) : "";
  el("progress").textContent = "第 " + (index + 1) + " 页 / 共 " + state.deck.slides.length + " 页";
  el("slide-title").textContent = slide().headline;
  el("stage").style.aspectRatio = state.deck.canvas.widthPt + " / " + state.deck.canvas.heightPt;
  el("overlay").hidden = !preview;
  el("placeholder").hidden = Boolean(preview);
  el("empty-title").textContent = state.build ? "当前修订还没有预览" : "开始制作演示文稿";
  el("placeholder-message").textContent = state.build ? "重建后可以查看最新页面并选择对象。" : "先写下主题，或从已有的模板开始。";
  el("start-outline").hidden=Boolean(state.build);
  el("build-preview").hidden = !state.build;
  for (const view of ["browser", "office"]) el(view).setAttribute("aria-pressed", String(mode === view));
  el("preview-note").textContent = preview ? (actualOffice ? "PowerPoint 实际导图 · " + (build.reviewed ? "已有审核记录" : "可选择对象或区域继续 AI 修改")
    : "浏览器预览 · 放映效果以 PowerPoint 为准") : "";
  el("build-id").textContent = build ? "修订 " + build.revision : "";
  el("build-id").title = build?.id || "";
  el("notes").hidden = !slide().notes;
  el("speaker-notes").textContent = slide().notes;
  if (visualKey !== url) {
    visualKey = url;
    el("visual").replaceChildren();
    if (url) {
      const visual = document.createElement(actualOffice ? "img" : "iframe");
      if (actualOffice) visual.alt = slide().headline + " · PowerPoint 导图";
      else visual.title = slide().headline + " · 浏览器预览";
      visual.src = url;
      visual.addEventListener("error", () => notice("预览加载失败，请重建当前版本。", "failed"));
      el("visual").append(visual);
    }
  }
  drawBoxes();
  if(typeof drawDesktop==='function')drawDesktop();
}

function draw() {
  modelInfo();

  el("project-name").textContent = state.brief.purpose;
  el("task-project").textContent = state.brief.purpose;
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
  const latest=currentBuild();
  el("flow-export").textContent = latest?.reviewed&&latest.office ? "已审核" :
    state.delivery?.status==='current' ? "当前交付" : latest?.office ? "候选可下载" :
    latest?.preview ? "候选可预览" : state.delivery?.status==='stale' ? "上次交付" : "待构建";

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
  if(typeof drawRunProgress==='function')drawRunProgress();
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
  if (panel === "assets") activateView("outline");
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
function workspaceStep() { return currentView === "outline" ? "materials" : "edit"; }

function box(bounds, sweeping) {
  const {widthPt, heightPt} = state.deck.canvas;
  const outline = node("div", undefined, sweeping ? "box sweep" : "box");
  const percent = (value, full) => 100 * value / full + "%";
  outline.style.left = percent(bounds.x, widthPt);
  outline.style.top = percent(bounds.y, heightPt);
  outline.style.width = percent(bounds.w, widthPt);
  outline.style.height = percent(bounds.h, heightPt);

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
  const picker=el('objects');picker.replaceChildren(option('','选择对象'),...objects().filter(o=>o.boxPt).map(o=>option(o.id,(textValue(o,slide())||types[o.type]).slice(0,28))));picker.value=selectedObject||'';
  const item=objects().find(o=>o.id===selectedObject);el('selection').textContent=matches.length>1?'已选择 '+matches.length+' 个对象':item?'已选'+types[item.type]+'；可删除或交给 AI 修改。':'复杂排版可切换到 PowerPoint / WPS 编辑。';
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

overlay.addEventListener("pointerdown",event=>{if(!event.isPrimary||event.button!==0||busy)return;gesture={pointerId:event.pointerId,start:point(event),clientX:event.clientX,clientY:event.clientY};overlay.setPointerCapture(event.pointerId);});
const dragged = event => Math.hypot(event.clientX - gesture.clientX, event.clientY - gesture.clientY) >= 6;

overlay.addEventListener("pointermove", event => {
  if (gesture?.pointerId === event.pointerId && dragged(event)) drawBoxes(region(gesture.start, point(event)));
});
overlay.addEventListener("pointerup", event => {
  if (gesture?.pointerId !== event.pointerId) return;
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
for (const view of ["office", "browser"]) el(view).addEventListener("click", async () => { mode = view; drawPage();if(view==='office'&&currentBuild()&&!currentBuild().office)await submit('render',JSON.stringify({buildId:currentBuild().id})); });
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
  const files=[...el('material-file').files],source=el('source-id')?.value||'',origin=el('origin')?.value||'';
  for(const file of files) {const done=await submit("upload", file, {
    "X-Filename": encodeURIComponent(file.name),
    "X-Source-ID": files.length===1&&source?source:'source_'+crypto.randomUUID().slice(0,12),
    "X-Source-Origin": encodeURIComponent(origin||file.name)
  });if(done?.status!=='completed')break;}
});


async function drawTaskHistory() {
  const history = el("task-history");
  history.hidden = !state.job;
  if (!state.job) return;
  const runId = state.job.id;
  if (state.job.action === "agent") {
    // The control center owns one live trace and inspector, even during long runs.
    history.hidden=true;
    if(currentView==='tasks' && state.job.status==='running')await drawRecentTasks();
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
    if (job.status === "completed" && job.action === "render") mode = "office";
    if (job.status==='completed' && job.action.startsWith('outline-') && typeof loadOutlineView==='function') await loadOutlineView();
    if(job.status==='completed' && job.result?.selectedSlideId)selectedPage=job.result.selectedSlideId;
    if (job.status === "completed" && ["ai-plan", "ai-apply", "ai-revise", "agent", "office-import"].includes(job.action)) {
      mode = job.action==='office-import'?'office':'browser';
      selectedRegion = null;
      selectedObject = null;
      matches = [];
      if (["ai-plan", "agent"].includes(job.action) && !job.result?.selectedSlideId) selectedPage = state.deck.slides[0].slideId;
      showLibrary("slides");
      await updateProjects();
      if (["agent","office-import"].includes(job.action)) activateView("editor");
    }
  } else notice("");
}

async function submit(action, body = "{}", extra = {}) {
  if (busy) return;
  if(action==='agent')body=JSON.stringify({...JSON.parse(body),driver:'codex'});
  if (action==='patch') body=JSON.stringify({...JSON.parse(body),manual:true});
  busy = true;
  setWorkflow(({upload:"materials",plan:"generate","ai-plan":"generate","ai-revise":"edit",
    "ai-apply":"edit",patch:"edit",build:"export",render:"export"})[action] || workspaceStep());
  controls();
  try {
    const result = await json(prefix + "/api/" + action, {
      method: "POST", body,
      headers: {"X-Pptflow": "workbench", "X-Project-Token": state.token, "X-Request-ID": crypto.randomUUID(), ...extra}
    });
    if(action==='create-document'){location.assign(result.url);return result;}
    state.job=result;
    if(action==='agent' && typeof selectRecord==='function'){
      selectedRecord=state.job.id;
      if(currentView==='tasks')drawRecentTasks().catch(error=>notice(error.message,'failed'));
    }
    await waitForJob();
    if (action === "ai-revise"  && state.proposal && state.job?.status === "completed") {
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
    if(busy)await waitForJob();else if(state.job)notice(state.job.message,state.job.status,state.job.error);else notice("");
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
    location.assign(created.url+'#outline');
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
  if (!task || controlInFlight || (['resume','rebase'].includes(action) && busy)) return;
  if (action === 'resume' && retryTime(task) > Date.now()) { updateRunControls(); return; }
  const continuing = ['resume','rebase'].includes(action);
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
el('retry-task').addEventListener('click',()=>controlTask('resume'));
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
el('delete-object').addEventListener('click',()=>{const ids=matches.length>1?matches:selectedObject?[selectedObject]:[];editObjects(ids.map(id=>objectOperation(id,'removeElement',{})));});
document.addEventListener('keydown',event=>{if(busy||currentView!=='editor'||['INPUT','TEXTAREA','SELECT'].includes(event.target.tagName)||event.target.isContentEditable)return;if(event.key==='Delete'&& !el('delete-object').disabled){event.preventDefault();el('delete-object').click();}if((event.ctrlKey||event.metaKey)&&['z','y'].includes(event.key.toLowerCase())){event.preventDefault();const target=el(event.key.toLowerCase()==='y'||event.shiftKey?'edit-redo':'edit-undo');if(!target.disabled)target.click();}});
