// Browser layout is captured before calling the fixed converter. No remote resources are loaded.
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const cfg = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const {chromium} = cfg.nodeModules ? require(path.join(cfg.nodeModules, 'playwright')) : require('playwright');

(async () => {
  const browser = await chromium.launch({executablePath: cfg.edge, headless: true});
  try {
    const context = await browser.newContext({viewport: {width: 1280, height: 720}, deviceScaleFactor: 1,
      locale: 'en-US', javaScriptEnabled: false});
    const page = await context.newPage();
    const sourceURL = pathToFileURL(cfg.source).href;
    const denied = [];
    await page.route('**/*', route => {
      const url = route.request().url();
      if (url === sourceURL || url.startsWith('data:')) return route.continue();
      denied.push(url); return route.abort();
    });
    await page.goto(sourceURL, {waitUntil: 'load'});
    await page.evaluate(() => document.fonts.ready);
    const result = await page.evaluate(() => {
      const root = document.documentElement, issues = [], items = [];
      if (root.localName !== 'svg') throw Error('Input must be an SVG document');
      const vb = root.viewBox.baseVal;
      const view = vb.width > 0 ? {x: vb.x, y: vb.y, width: vb.width, height: vb.height} :
        {x: 0, y: 0, width: root.width.baseVal.value, height: root.height.baseVal.value};
      if (!(view.width > 0 && view.height > 0)) throw Error('SVG needs a positive viewBox or dimensions');
      const scale = Math.min(1152 / view.width, 600 / view.height);
      const fit = new DOMMatrix([scale, 0, 0, scale,
        (1280 - view.width * scale) / 2 - view.x * scale,
        (720 - view.height * scale) / 2 - view.y * scale]);
      const inv = root.getScreenCTM().inverse();
      const mat = el => fit.multiply(inv.multiply(el.getScreenCTM()));
      const issue = (el, feature, severity = 'error') => {
        if (!issues.some(x => x.sourceId === el.id && x.feature === feature))
          issues.push({sourceId: el.id || null, tag: el.localName, feature, severity});
      };
      function visible(el) {
        for (let e = el; e; e = e.parentElement) {
          const cs = getComputedStyle(e);
          if (cs.display === 'none' || cs.visibility === 'hidden' || Number(cs.opacity) === 0) return false;
          if (e.parentElement?.localName === 'switch') {
            const selected = [...e.parentElement.children].find(c => {
              const lang = c.getAttribute('systemLanguage');
              const features = (c.getAttribute('requiredFeatures') || '').split(/\s+/).filter(Boolean);
              return features.every(f => f === 'http://www.w3.org/TR/SVG11/feature#Extensibility') && !c.hasAttribute('requiredExtensions') &&
                (!lang || lang.split(',').some(l => navigator.language.startsWith(l.trim())));
            });
            if (selected !== e) return false;
          }
        }
        return true;
      }
      const inDefs = el => el.closest('defs,clipPath,mask,marker,pattern,filter,symbol');
      function color(s) {
        const m = s.match(/^rgba?\(([^)]+)\)$/);
        if (!m) return s;
        const nums = m[1].split(/[, /]+/).map(Number);
        if (nums.length === 4 && nums[3] !== 1) return s; // reported unsupported below
        return '#' + nums.slice(0, 3).map(n => Math.round(n).toString(16).padStart(2, '0')).join('');
      }
      function metadata(el) {
        const ancestors = []; for (let e = el; e; e = e.parentElement) if (e.id) ancestors.unshift(e.id);
        return {sourceId: el.id || null, ancestorIds: ancestors};
      }
      function style(el, m) {
        const cs = getComputedStyle(el), s = {};
        for (const key of ['fill','fill-opacity','fill-rule','stroke','stroke-opacity','stroke-linecap',
          'stroke-linejoin','stroke-miterlimit','stroke-dasharray','stroke-dashoffset']) {
          s[key] = ['fill','stroke'].includes(key) ? color(cs.getPropertyValue(key)) : cs.getPropertyValue(key);
        }
        let opacity = 1; for (let e = el; e; e = e.parentElement) opacity *= Number(getComputedStyle(e).opacity);
        s.opacity = String(opacity);
        const sx = Math.hypot(m.a, m.b), sy = Math.hypot(m.c, m.d);
        s['stroke-width'] = String(parseFloat(cs.strokeWidth) * sx);
        if (s.stroke !== 'none' && Math.abs(sx - sy) > 1e-3) issue(el, 'nonuniform-stroke-transform');
        if (s['stroke-dasharray'] !== 'none') s['stroke-dasharray'] = s['stroke-dasharray'].split(/[, ]+/).map(n => parseFloat(n) * sx).join(' ');
        s['stroke-dashoffset'] = String(parseFloat(s['stroke-dashoffset']) * sx);
        return s;
      }
      for (const el of [root,...root.querySelectorAll('*')]) {
        if (inDefs(el) || !visible(el)) continue;
        const cs = getComputedStyle(el);
        if(el.namespaceURI==='http://www.w3.org/2000/svg' && !['svg','g','a','switch','text','tspan','path','rect',
          'circle','ellipse','line','polygon','polyline','image','foreignObject','style','title','desc','metadata','defs'].includes(el.localName)) issue(el,'unsupported-element');
        if(el!==root && el.localName==='svg') issue(el,'nested-svg-viewport');
        for (const feature of ['filter','mask','clip-path','marker-start','marker-mid','marker-end'])
          if (cs.getPropertyValue(feature) && cs.getPropertyValue(feature) !== 'none') issue(el, feature);
        for (const key of ['fill','stroke']) if (cs[key].includes('url(')) issue(el, key + '-paint-server');
        if (cs.fill.startsWith('rgba(') || cs.stroke.startsWith('rgba(')) issue(el, 'rgba-paint');
        if (el.localName === 'g' && Number(cs.opacity) !== 1) issue(el, 'group-opacity-compositing');
        if (['use','textPath','animate','animateTransform','set'].includes(el.localName)) issue(el, el.localName);
      }
      function emit(item, el) {
        items.push({...item, ...metadata(el), normalizedId: `obj-${String(items.length + 1).padStart(5,'0')}`});
      }
      function geometry(el) {
        const n = k => el[k]?.baseVal?.value ?? Number(el.getAttribute(k) || 0);
        const x=n('x'), y=n('y'), w=n('width'), h=n('height');
        switch (el.localName) {
          case 'path': return el.getAttribute('d') || '';
          case 'line': return `M${n('x1')} ${n('y1')} L${n('x2')} ${n('y2')}`;
          case 'polyline': case 'polygon': {
            const pts=[...el.points].map(p => `${p.x} ${p.y}`);
            return pts.length ? 'M'+pts.join(' L')+(el.localName==='polygon'?' Z':'') : '';
          }
          case 'circle': case 'ellipse': {
            const cx=n('cx'),cy=n('cy'),rx=el.localName==='circle'?n('r'):n('rx'),ry=el.localName==='circle'?n('r'):n('ry');
            return `M${cx-rx} ${cy} A${rx} ${ry} 0 1 0 ${cx+rx} ${cy} A${rx} ${ry} 0 1 0 ${cx-rx} ${cy} Z`;
          }
          case 'rect': {
            const rx=Math.min(w/2,n('rx')||n('ry')),ry=Math.min(h/2,n('ry')||n('rx'));
            if (!rx || !ry) return `M${x} ${y} H${x+w} V${y+h} H${x} Z`;
            return `M${x+rx} ${y} H${x+w-rx} A${rx} ${ry} 0 0 1 ${x+w} ${y+ry} V${y+h-ry} A${rx} ${ry} 0 0 1 ${x+w-rx} ${y+h} H${x+rx} A${rx} ${ry} 0 0 1 ${x} ${y+h-ry} V${y+ry} A${rx} ${ry} 0 0 1 ${x+rx} ${y} Z`;
          }
        }
      }
      function svgText(text) {
        const tm=mat(text),sx0=Math.hypot(tm.a,tm.b),sy0=Math.hypot(tm.c,tm.d);
        if(Math.abs(sx0-sy0)>1e-3 || Math.abs(tm.a*tm.c+tm.b*tm.d)>1e-3 || tm.a*tm.d-tm.b*tm.c<0) {
          const rect=text.getBoundingClientRect(),fm=fit.multiply(inv);
          const tl=new DOMPoint(rect.left,rect.top).matrixTransform(fm),br=new DOMPoint(rect.right,rect.bottom).matrixTransform(fm);
          const selector=`[data-pptflow-raster="${items.length}"]`;text.setAttribute('data-pptflow-raster',String(items.length));
          emit({kind:'raster-fallback',selector,clip:{x:rect.left,y:rect.top,width:rect.width,height:rect.height},
            x:tl.x,y:tl.y,width:br.x-tl.x,height:br.y-tl.y,preserveAspectRatio:'none'},text);
          issue(text,'affine-text-local-raster-fallback','warning');return;
        }
        const walker = document.createTreeWalker(text, NodeFilter.SHOW_TEXT), chars = [];
        const preserve = ['pre','pre-wrap','break-spaces'].includes(getComputedStyle(text).whiteSpace);
        let node;
        while (node=walker.nextNode()) {
          for (const char of node.textContent.split('')) {
            const ch = /[\n\r\t ]/.test(char) ? ' ' : char;
            if (!preserve && ch===' ' && (!chars.length || chars.at(-1).char===' ')) continue;
            chars.push({char:ch, node});
          }
        }
        if (!preserve && chars.at(-1)?.char===' ') chars.pop();
        if (chars.length !== text.getNumberOfChars()) {
          issue(text,'text-character-layout-mismatch'); return;
        }
        let current=null;
        for (let i=0; i<chars.length; i++) {
          const {char,node}=chars[i], el=node.parentElement, cs=getComputedStyle(el), m=mat(text);
          const start=text.getStartPositionOfChar(i), end=text.getEndPositionOfChar(i);
          const p=new DOMPoint(start.x,start.y).matrixTransform(m), q=new DOMPoint(end.x,end.y).matrixTransform(m);
          const angle=Math.atan2(m.b,m.a)*180/Math.PI + text.getRotationOfChar(i);
          const sx=Math.hypot(m.a,m.b), sy=Math.hypot(m.c,m.d);
          if (Math.abs(sx-sy)>1e-3 || Math.abs(m.a*m.c+m.b*m.d)>1e-3 || m.a*m.d-m.b*m.c<0) issue(text,'affine-text-transform');
          const canJoin=current && current.node===node && Math.abs(current.end.x-p.x)<.08 && Math.abs(current.end.y-p.y)<.08 && Math.abs(current.angle-angle)<.01;
          if (canJoin) { current.item.text+=char; current.end=q; }
          else {
            const item={kind:'text',text:char,x:p.x,y:p.y,angle,fontSize:parseFloat(cs.fontSize)*sx,
              fontFamily:cs.fontFamily,fontWeight:cs.fontWeight,fontStyle:cs.fontStyle,style:style(el,m)};
            item.letterSpacing=cs.letterSpacing==='normal'?0:parseFloat(cs.letterSpacing)*sx;
            if(cs.dominantBaseline!=='auto' && cs.dominantBaseline!=='alphabetic') issue(el,'non-alphabetic-baseline');
            if (cs.writingMode!=='horizontal-tb' || cs.textDecorationLine!=='none') issue(el,'text-writing-or-decoration');
            emit(item,el); current={node,item:items.at(-1),end:q,angle};
          }
        }
      }
      function htmlText(fo) {
        issue(fo,'foreignObject-baseline-measured-approximately','warning');
        const fm=mat(fo);
        if(Math.abs(fm.b)>1e-6 || Math.abs(fm.c)>1e-6 || fm.a<=0 || fm.d<=0) issue(fo,'foreignObject-affine-transform');
        const walker=document.createTreeWalker(fo,NodeFilter.SHOW_TEXT);let node;
        while(node=walker.nextNode()) {
          if(!node.textContent.trim() || !visible(node.parentElement)) continue;
          const cs=getComputedStyle(node.parentElement);let line=null;
          for(let i=0;i<node.length;i++) {
            const range=document.createRange();range.setStart(node,i);range.setEnd(node,i+1);
            const box=range.getBoundingClientRect();if(!box.width || !box.height) continue;
            if(line && Math.abs(line.top-box.top)<1 && Math.abs(line.right-box.left)<1) {line.text+=node.textContent[i];line.right=box.right;}
            else { if(line) add(line);line={text:node.textContent[i],left:box.left,top:box.top,right:box.right}; }
          }
          if(line) add(line);
          function add(line) {
            const m=fit.multiply(inv),p=new DOMPoint(line.left,line.top).matrixTransform(m);
            const canvas=document.createElementNS('http://www.w3.org/1999/xhtml','canvas'),ctx=canvas.getContext('2d');ctx.font=cs.font;
            const ascent=ctx.measureText(line.text).fontBoundingBoxAscent;
            const fontSize=parseFloat(cs.fontSize)*Math.hypot(fm.a,fm.b);
            emit({kind:'text',text:line.text,x:p.x,y:p.y+ascent*Math.hypot(fm.c,fm.d),angle:0,fontSize,
              fontFamily:cs.fontFamily,fontWeight:cs.fontWeight,fontStyle:cs.fontStyle,
              style:{fill:color(cs.color),stroke:'none'}},node.parentElement);
          }
        }
      }
      // Walk in document order so text, pictures and geometry keep their original z-order.
      for(const el of root.querySelectorAll('path,rect,circle,ellipse,line,polygon,polyline,text,image,foreignObject')) {
        if(inDefs(el)||!visible(el)||el.closest('foreignObject')!==null && el.localName!=='foreignObject') continue;
        if(el.localName==='text') {svgText(el);continue;}
        if(el.localName==='foreignObject') {htmlText(el);continue;}
        const m=mat(el), matrix=[m.a,m.b,m.c,m.d,m.e,m.f];
        if(el.localName==='image') {
          const href=el.getAttribute('href')||el.getAttributeNS('http://www.w3.org/1999/xlink','href')||'';
          if(!/^data:image\/(png|jpeg);base64,/.test(href)) issue(el,'image-needs-embedded-png-or-jpeg');
          if(Math.abs(m.b)>1e-6||Math.abs(m.c)>1e-6||m.a<=0||m.d<=0) issue(el,'image-affine-transform');
          emit({kind:'image',href,x:el.x.baseVal.value*m.a+m.e,y:el.y.baseVal.value*m.d+m.f,
            width:el.width.baseVal.value*m.a,height:el.height.baseVal.value*m.d,
            preserveAspectRatio:el.getAttribute('preserveAspectRatio')||'xMidYMid meet'},el);
          issue(el,'embedded-raster-is-picture','info');
        } else emit({kind:'path',d:geometry(el),matrix,style:style(el,m)},el);
      }
      return {schemaVersion:1,canvas:{width:1280,height:720},sourceViewBox:view,fit:[fit.a,fit.b,fit.c,fit.d,fit.e,fit.f],
        items,issues,environment:{userAgent:navigator.userAgent,locale:navigator.language}};
    });
    for(const item of result.items.filter(i=>i.kind==='raster-fallback')) {
      await page.evaluate(selector=>{
        const target=document.querySelector(selector);
        for(const el of document.documentElement.querySelectorAll('*')) {
          if(!el.style) continue;
          el.setAttribute('data-pptflow-saved-style',el.getAttribute('style') ?? '__absent__');
          if(!target.contains(el) && !el.contains(target) && !el.closest('defs')) el.style.setProperty('visibility','hidden','important');
        }
      },item.selector);
      const png=await page.screenshot({clip:item.clip,omitBackground:true});
      item.kind='image';item.href='data:image/png;base64,'+png.toString('base64');item.fallback='affine-text-transform';
      await page.evaluate(()=>{for(const el of document.querySelectorAll('[data-pptflow-saved-style]')) {
        const s=el.getAttribute('data-pptflow-saved-style');if(s==='__absent__')el.removeAttribute('style');else el.setAttribute('style',s);
        el.removeAttribute('data-pptflow-saved-style');
      }});
      delete item.clip;delete item.selector;
    }
    for(const url of denied) result.issues.push({feature:'external-resource-blocked',url,severity:'error'});
    result.environment.playwright = require(cfg.nodeModules ? path.join(cfg.nodeModules,'playwright/package.json') : 'playwright/package.json').version;
    fs.writeFileSync(path.join(cfg.destination,'measured.json'),JSON.stringify(result,null,2));
    // Reframe the original using exactly the same fit transform for a useful visual comparison.
    await page.evaluate(({fit,view})=>{
      const r=document.documentElement,S='http://www.w3.org/2000/svg',g=document.createElementNS(S,'g');
      const nodes=[...r.childNodes];for(const n of nodes) g.append(n);
      g.setAttribute('transform',`matrix(${fit.join(' ')})`);r.append(g);
      r.setAttribute('viewBox','0 0 1280 720');r.setAttribute('width','1280');r.setAttribute('height','720');
      r.style.width='1280px';r.style.height='720px';r.style.background='white';
    },{fit:result.fit,view:result.sourceViewBox});
    await page.screenshot({path:path.join(cfg.destination,'source-browser.png')});
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
