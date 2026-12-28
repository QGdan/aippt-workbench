"use strict";

let currentView = "editor", returnToGeneration = false;
const viewNames = {editor:"文稿编辑", outline:"内容策划", tasks:"运行控制中心", settings:"设置"};
let controlInFlight = false;

function retryTime(task) {
  const seconds = Number(task?.error?.retryAt);
  const milliseconds = seconds * 1000;
  return milliseconds > 0 && Number.isFinite(new Date(milliseconds).getTime()) ? milliseconds : 0;
}

function retryMessage(until) {
  const time = new Intl.DateTimeFormat('zh-CN', {hour:'2-digit',minute:'2-digit',second:'2-digit',timeZone:'Asia/Shanghai'}).format(until);
  return '服务要求北京时间 '+time+' 后再试。已有进度已保存，到时可继续；不会自动发送请求。';
}

function runControlState(task) { return {cancel:task?.status === 'running'}; }

function updateRunControls() {
  const task=state?.job;
  el('cancel-task').hidden=task?.status!=='running';
  el('cancel-task').disabled=controlInFlight || task?.controlRequested==='cancel';
  el('retry-task').hidden=!state?.execution?.canResume;
  el('retry-task').disabled=controlInFlight||busy||retryTime(task)>Date.now();
}

function viewFromHash() {
  const view = location.hash.slice(1).split("/")[0];
  if(view==='materials')return 'outline';
  return Object.hasOwn(viewNames, view) ? view : "editor";
}

function activateView(view, updateURL = true) {
  if (!Object.hasOwn(viewNames, view)) view = "editor";
  currentView = view;
  el('resource-nav').removeAttribute('aria-current');
  for (const panel of document.querySelectorAll("[data-page]")) panel.hidden = panel.dataset.page !== view;
  for (const link of document.querySelectorAll("[data-view]")) {
    if (link.dataset.view === view) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  el("view-label").textContent = viewNames[view];
  el("mobile-projects").hidden = view !== "editor";
  for (const id of ["open-model","open-generate","export-menu"]) el(id).hidden = view !== "editor";
  el("header-return").hidden = view === "editor";
  if (updateURL) history.replaceState(null, "", "#" + view);
  // Back from a linked original must release the modal and restore the previous workspace.
  const detail=el("rl-detail");
  if (detail?.open && (view!=="settings" || !/^#settings\/resources\/(templates|pages|assets)\/Q[0-9a-f]{10}(\/|$)/i.test(location.hash))) {
    detail.close();
  }
  if (view === "settings") {
    fillSettings();
    showSetting(location.hash.split("/")[1] || "main");
  } else {
    hideKey();
    el("image-key").type = "password";
    el("toggle-image-key").textContent = "显示";
    el("toggle-image-key").setAttribute("aria-pressed", "false");
  }
  if (view === "tasks") {
    drawRecentTasks().catch(error => notice(error.message, "failed"));
    if(state?.job?.action!=="agent")drawTaskHistory().catch(error => notice(error.message,"failed"));
  }
  if (view === "editor") requestAnimationFrame(fitStage);
  if (view === 'outline' && typeof loadOutlineView==='function') loadOutlineView().catch(error=>{el('outline-status').textContent=error.message;});
}

function showSetting(name) {
  if (!document.querySelector('[data-setting="'+CSS.escape(name)+'"]')) {
    name='resources';
    history.replaceState(null,'','#settings/resources/templates');
  }
  const resource=name==='resources';
  el('resource-nav').toggleAttribute('aria-current',resource);
  if(resource)el('resource-nav').setAttribute('aria-current','page');
  const settings=document.querySelector('[data-view="settings"]');
  if(resource)settings.removeAttribute('aria-current');
  else settings.setAttribute('aria-current','page');
  if(name==='resources') window.loadResources?.();
  if(name==='quark')loadQuarkGallery();
  if(name==='templates'&&typeof loadTemplateLibrary==='function')loadTemplateLibrary();
  if(name==='design'&&typeof loadDesignLibrary==='function')loadDesignLibrary();
  if(name==='skills'&&typeof loadStageSkills==='function')loadStageSkills();
  for (const panel of document.querySelectorAll("[data-settings-panel]")) panel.hidden = panel.dataset.settingsPanel !== name;
  for (const button of document.querySelectorAll("[data-setting]")) {
    if (button.dataset.setting === name) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  hideKey();
  el("image-key").type = "password";
  el("toggle-image-key").textContent = "显示";
  el("toggle-image-key").setAttribute("aria-pressed", "false");
}

function openSettings(name = "main") {
  if (el("generate-dialog").open) {
    returnToGeneration = true;
    el("generate-dialog").close();
  }
  activateView("settings");
  showSetting(name);
  history.replaceState(null, "", "#settings/" + name);
  el("settings-return").textContent = returnToGeneration ? "返回生成要求" : "返回文稿";
}

function applyAppearance(appearance = {}) {
  const theme = appearance.theme || "system";
  document.documentElement.dataset.theme = theme === "system" ? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light") : theme;
  document.documentElement.dataset.accent = appearance.accent || "blue";
}

function fillSettings() {
  if (!state) return;
  el("model-protocol").value = state.model.protocol;
  el("model-endpoint").value = state.model.endpoint;
  el("model-name").value = state.model.model === "REPLACE_WITH_AVAILABLE_MODEL" ? "" : state.model.model;
  const image = state.imageModel || {};
  el("image-enabled").checked = Boolean(image.enabled);
  el("image-endpoint").value = image.endpoint || "https://api.openai.com/v1/images/generations";
  el("image-name").value = image.model || "";
  el("image-size").value = image.size || "1024x1024";
  el("image-quality").value = image.quality || "auto";
  el("image-model-status").textContent = image.message || "尚未配置生图模型";
  el("ui-theme").value = state.appearance?.theme || "system";
  el("ui-accent").value = state.appearance?.accent || "blue";
  modelInfo();
}

function updateTaskNavigation(message, kind) {
  const job = state?.job;
  el("task-empty").hidden = Boolean(job);
  const badge = el("task-nav-state");
  badge.hidden = !job;
  badge.textContent = job?.controlRequested ? "正在停止" : kind === "running" ? "运行中" : job?.status === "paused" ? "已暂停" : ["waiting_input","attention","interrupted","failed","waiting_credentials","waiting_environment","needs_reconcile"].includes(job?.status) ? "待处理" : "";
  badge.hidden = !badge.textContent;
  el("editor-task-link").hidden = !job;
  el("editor-task-link").textContent = kind === "running" ? message + " · 查看任务 →" : "查看任务与修改记录 →";
}

async function drawRecentTasks() {
  if(typeof drawRecordLibrary==='function')return drawRecordLibrary();
}

async function showTaskRecord(runId) {
  activateView('tasks');
  if(typeof selectRecord==='function')await selectRecord(runId,true);
}

function renderTaskTrace(trace,target) {
  if(typeof renderRecordDetail==='function')return renderRecordDetail(trace,target);
  return renderLegacyTaskTrace(trace,target);
}

function renderLegacyTaskTrace(trace,target) {
  target.dataset.runId=trace.runId;
  target.dataset.revision=trace.revision;
  const content=node('div',undefined,'trace-context');
  if (trace.error?.hint) content.append(node('p',trace.error.hint,'muted'));
  const actions=node('ol',undefined,'trace-actions');
  for (const action of trace.actions) {
    const row=node('li',undefined,'trace-action');
    row.append(node('strong',action.toolTitle),node('p',action.reason));
    if(action.skillTitle)row.append(node('p',action.skillTitle+' · '+action.skillRef+' · '+action.stageId,'trace-method'));
    if (action.message && action.message!==action.reason) row.append(node('p',action.message,'muted'));
    actions.append(row);
  }
  if (!trace.actions.length) content.append(node('p',trace.status==='running'?'正在准备生成。':'暂无生成步骤。','muted'));
  target.replaceChildren(content,actions);
  if(trace.execution&&typeof progressContent==='function')target.prepend(progressContent(trace.execution));
  if(trace.polish){
    const report=trace.polish,totals=trace.polishTotals||report,detail=node('details',undefined,'polish-report');detail.append(node('summary','精修报告 · 复查 '+report.reviewedPages+' 页，累计调整 '+totals.repairedPages+' 页'));
    if(report.templatePackage)detail.append(node('p','本稿模板：'+report.templatePackage.title+' · 版本 '+report.templatePackage.revision));
    if(report.reviewSlides)detail.append(node('p','本次仅精修选定的 '+report.reviewSlides.length+' 页，整稿共 '+report.deckPages+' 页。'));
    detail.append(node('p','已根据'+(report.renderer==='Microsoft PowerPoint'?'实际 PowerPoint 页图':'浏览器预览页图（Office 效果未验证）')+'诊断并复查；'+(report.remainingIssues.length?'仍有 '+report.remainingIssues.length+' 项待改善。':'本轮未记录未解决的错误或警告。')));
    const list=node('ul');for(const change of trace.polishChanges||report.changes)list.append(node('li',change.slideId+' · 第 '+change.round+' 轮 · '+change.operations+' 项局部操作'));detail.append(list);
    for(const issue of report.remainingIssues)detail.append(node('p',issue.slideId+' / '+(issue.elementId||'页面')+'：'+issue.problem+' → '+issue.fix));
    const suggestions=report.suggestions||Object.entries(report.reviews||{}).flatMap(([slideId,review])=>(review.issues||[]).filter(i=>i.severity==='suggestion').map(i=>({slideId,...i})));
    if(suggestions.length){const optional=node('details');optional.append(node('summary','保留的优化建议（'+suggestions.length+'）'));for(const issue of suggestions)optional.append(node('p',issue.slideId+'：'+issue.problem+' → '+issue.fix));detail.append(optional);}
    const rounds=(report.visualRounds||[]).filter(round=>round.images?.length);
    if(rounds.length>1){
      const compare=node('details',undefined,'polish-comparison');compare.append(node('summary','查看修改前后实际页图'));
      const first=rounds[0],last=rounds.at(-1),scope=new Set(report.reviewSlides||last.images.map(p=>p.slideId)),select=node('select');select.setAttribute('aria-label','选择要比较的页面');
      for(const image of last.images.filter(p=>scope.has(p.slideId))){const option=node('option',image.title||image.slideId);option.value=image.slideId;select.append(option);}
      const panels=node('div',undefined,'polish-comparison-grid');
      const render=()=>{panels.replaceChildren();for(const [label,round] of [['修改前',first],['修改后',last]]){const page=round.images.find(p=>p.slideId===select.value);if(!page)continue;const panel=node('div');panel.append(node('h4',label));const image=node('img');image.src=prefix+page.url;image.alt=label+'：'+(page.title||page.slideId);image.loading='lazy';panel.append(image);panels.append(panel);}};
      select.addEventListener('change',render);compare.addEventListener('toggle',()=>{if(compare.open)render();});compare.append(select,panels,node('p','来自各轮实际PowerPoint导图，可对照检查；存在对照图不代表所有问题均已解决。','muted'));detail.append(compare);
    }
    target.append(detail);
  }
  if (trace.buildId) {
    const download=node('a','下载 PPTX','text-link');download.href=prefix+'/artifacts/'+encodeURIComponent(trace.buildId)+'/deck.pptx';target.append(download);
    if (trace.officeReport) {
      const render=trace.officeReport.replaceAll('\\','/').split('/').at(-2);
      const pdf=node('a','下载 PDF','text-link');pdf.href=prefix+'/artifacts/'+encodeURIComponent(trace.buildId)+'/deck.pdf?render='+encodeURIComponent(render);target.append(pdf);
    }
  }
}

document.addEventListener("DOMContentLoaded", () => {
  for (const link of document.querySelectorAll("[data-view]")) link.addEventListener("click", event => {
    event.preventDefault();
    activateView(link.dataset.view);
  });
  window.addEventListener("hashchange", () => activateView(viewFromHash(), false));
  for (const button of document.querySelectorAll("[data-setting]")) button.addEventListener("click", () => {
    history.replaceState(null, "", "#settings/" + button.dataset.setting);
    showSetting(button.dataset.setting);
  });
  el("settings-return").addEventListener("click", () => {
    activateView("editor");
    if (returnToGeneration) { returnToGeneration = false; el("generate-dialog").showModal(); }
  });
  el("appearance-form").addEventListener("submit", async event => {
    event.preventDefault();
    try {
      state.appearance = await saveSetting("settings/appearance", {theme:el("ui-theme").value,accent:el("ui-accent").value});
      applyAppearance(state.appearance);
      el("appearance-status").textContent = "外观设置已保存。";
    } catch (error) { el("appearance-status").textContent = error.message; }
  });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => applyAppearance(state?.appearance));
  el("toggle-image-key").addEventListener("click", () => {
    const show = el("image-key").type === "password";
    el("image-key").type = show ? "text" : "password";
    el("toggle-image-key").textContent = show ? "隐藏" : "显示";
    el("toggle-image-key").setAttribute("aria-pressed", String(show));
  });
  el("image-model-connect").addEventListener("submit", async event => {
    event.preventDefault();
    const button = event.currentTarget.querySelector('[type="submit"]');
    button.disabled = true;
    el("image-model-error").textContent = "";
    try {
      state.imageModel = await saveSetting("image-model", {enabled:el("image-enabled").checked,
        protocol:el("image-protocol").value,endpoint:el("image-endpoint").value,model:el("image-name").value,
        size:el("image-size").value,quality:el("image-quality").value,key:el("image-key").value});
      el("image-key").value = "";
      showSetting("image");
      el("image-model-status").textContent = state.imageModel.message;
    } catch (error) { el("image-model-error").textContent = error.message; }
    finally { button.disabled = false; }
  });
});
