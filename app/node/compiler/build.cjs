// The private compiler consumes the Pydantic-validated Project snapshot.
const fs = require('node:fs');
const path = require('node:path');
const PptxGenJS = require('pptxgenjs');
const assert = require('node:assert/strict');

async function build(input, output) {
  const spec = JSON.parse(fs.readFileSync(input, 'utf8'));
  assert.equal(spec.schemaVersion, 1);
  const {deck, theme} = spec;
  const project = path.dirname(path.dirname(path.dirname(input)));
  const color = value => theme.colors[value] || value;
  const pptx = new PptxGenJS();
  pptx.defineLayout({name: 'PROJECT', width: deck.canvas.widthPt/72, height: deck.canvas.heightPt/72});
  pptx.layout = 'PROJECT';
  pptx.title = spec.brief.purpose;
  pptx.author = 'Pptflow';
  pptx.lang = spec.brief.language;
  pptx.theme = {headFontFace: theme.fontFamily, bodyFontFace: theme.fontFamily, lang: spec.brief.language};
  const assets = Object.fromEntries(spec.assetManifest.assets.map(a=>[a.assetId,a]));
  const datasets = Object.fromEntries(spec.datasets.map(a=>[a.datasetId,a]));
  const box = e => Object.fromEntries(Object.entries(e.boxPt).map(([k,v])=>[k,v/72]));
  const textStyle = style => {
    const s = theme.textStyles[style];
    return {fontFace:s.fontFamily||theme.fontFamily,fontSize:s.fontSize,color:color(s.color),bold:s.bold,italic:Boolean(s.italic),underline:Boolean(s.underline),
            align:s.align,margin:0,breakLine:false,paraSpaceAfterPt:4,
            valign:'mid',transparency:0};
  };
  for (const page of deck.slides) {
    const slide = pptx.addSlide();
    slide.background = {color:color(page.background)};
    for (const e of page.elements) {
      const name = e.id;
      switch(e.type) {
        case 'svg':
          // The importer replaces this slot at the same z-order after native binding.
          slide.addShape(pptx.ShapeType.rect,{...box(e),objectName:name,
            fill:{color:'FFFFFF',transparency:100},line:{transparency:100}});
          break;
        case 'text':
          slide.addText(e.textFrom === 'headline' ? page.headline : e.text,
            {...box(e),...textStyle(e.style),objectName:name,vertAnchor:'ctr'});
          break;
        case 'shape': {
          const options={...box(e),objectName:name,shape:pptx.ShapeType[e.shape],
            fill:{color:color(e.fill)},line:{color:color(e.line||e.fill),width:.8}};
          // Keep the label inside the same native shape so node movement also moves its text.
          if(e.text) slide.addText(e.text,{...options,...textStyle(e.style),margin:8});
          else slide.addShape(pptx.ShapeType[e.shape],options);
          break;
        }
        case 'image': {
          const assetPath = path.resolve(project, assets[e.assetRef].path);
          const b=box(e);
          const natural=spec.imageMetrics[e.assetRef];
          slide.addImage({path:assetPath,x:b.x,y:b.y,w:natural.width/96,h:natural.height/96,
            sizing:{type:e.fit,w:b.w,h:b.h},objectName:name,altText:assets[e.assetRef].provenance});
          break;
        }
        case 'table': {
          const rows=e.rows.map((row,r)=>row.map(value=>({text:String(value),options:{
            fill:color(r===0?'dark':r%2?'white':'soft'),color:color(r===0?'white':'ink'),bold:r===0
          }})));
          slide.addTable(rows,{...box(e),objectName:name,fontFace:theme.fontFamily,fontSize:e.fontSize,
            color:color('ink'),rowH:e.boxPt.h/e.rows.length/72,colW:e.columnWidths?.map(v=>v/72),
            border:{color:color('line'),pt:.5},margin:9,valign:'middle',autoPage:false});
          break;
        }
        case 'chart': {
          const data=datasets[e.dataRef];
          slide.addChart(pptx.ChartType[e.chartType],data.series.map(s=>({name:s.name,labels:data.categories,values:s.values})),{
            ...box(e),objectName:name,catAxisLabelFontFace:theme.fontFamily,valAxisLabelFontFace:theme.fontFamily,
            catAxisLabelFontSize:12,valAxisLabelFontSize:11,catAxisLabelColor:color('muted'),valAxisLabelColor:color('muted'),
            legendFontFace:theme.fontFamily,legendFontSize:12,legendColor:color('ink'),legendPos:'b',showLegend:true,
            chartColors:[color('accent'),color('gold')],showTitle:false,showValue:e.showValues ?? true,dataLabelPosition:'outEnd',
            dataLabelColor:color('ink'),dataLabelFontFace:theme.fontFamily,dataLabelFontSize:12,
            dataLabelFormatCode:'0',showBorder:false,showCatName:false,showSerName:false,
            valGridLine:{color:color('line'),width:.5},catGridLine:{style:'none'},
            catAxisLineShow:false,valAxisLineShow:false,barDir:'col',grouping:'clustered',
            // Reserve vertical room for Chinese category labels and the bottom legend.
            layout:{x:.08,y:.04,w:.88,h:.68}
          });
          break;
        }
        case 'connector': {
          const {x1,y1,x2,y2}=spec.connectorGeometry[page.slideId][e.id];
          slide.addShape(pptx.ShapeType.line,{
            x:Math.min(x1,x2)/72,y:Math.min(y1,y2)/72,w:Math.abs(x2-x1)/72,h:Math.abs(y2-y1)/72,
            flipH:x2<x1,flipV:y2<y1,objectName:name,
            line:{color:color(e.color),width:e.widthPt,beginArrowType:'none',endArrowType:'triangle'}
          });
          break;
        }
        default: throw new Error('Unsupported element: '+e.type);
      }
    }
    slide.addNotes(page.notes || '');
  }
  await pptx.writeFile({fileName:output,compression:true});
  console.log(JSON.stringify({slides:deck.slides.length,pptxgenjs:pptx.version}));
}
build(process.argv[2], process.argv[3]).catch(error=>{console.error(error.stack);process.exitCode=1});
