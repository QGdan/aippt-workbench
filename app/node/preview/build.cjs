const fs=require('node:fs'),path=require('node:path');
const input=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const data=JSON.stringify(input).replace(/</g,'\\u003c');
const css=fs.readFileSync(path.join(__dirname,'viewer.css'),'utf8');
const js=fs.readFileSync(path.join(__dirname,'viewer.js'),'utf8');
fs.writeFileSync(process.argv[3],`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>${esc(input.spec.brief.purpose)} · Pptflow</title>
<style>${css}</style></head><body><header><strong>Pptflow <span>页面预览</span></strong>
<nav aria-label="页面导航"><button id="prev" aria-label="上一页">←</button><select id="pages" aria-label="选择页面"></select><button id="next" aria-label="下一页">→</button></nav>
<span class="badge">浏览器预览 · 最终以 PowerPoint 导图为准</span></header>
<aside><p id="provenance"></p><p>图表按真实数据示意绘制。文字换行、SVG 字体和原生图表标签可能与 Office 不同。</p><p id="capacity" role="status">正在测量文字…</p></aside>
<main aria-label="幻灯片预览"></main><script type="application/json" id="payload">${data}</script><script>${js}</script></body></html>`,'utf8');
console.log(JSON.stringify({slides:input.spec.deck.slides.length,status:'generated'}));
