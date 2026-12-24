"""Native grafting must preserve artwork, editable data and independent pages."""
import base64,tempfile,unittest,zipfile
from io import BytesIO
from pathlib import Path
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches
from pptflow.agent.template_adaptation import compose,TemplatePage,validate_page,normalize_content_type_defaults,has_slide_background


class TemplateAdaptation(unittest.TestCase):
    def _local_group_case(self):
        from pptx.enum.shapes import MSO_SHAPE
        from pptx.util import Pt

        deck=Presentation();deck.slide_width=Pt(720);deck.slide_height=Pt(540)
        slide=deck.slides.add_slide(deck.slide_layouts[6])
        def rect(shapes,name,x,y,w,h):
            shp=shapes.add_shape(MSO_SHAPE.RECTANGLE,Pt(x),Pt(y),Pt(w),Pt(h))
            shp.name=name
            return shp
        group=slide.shapes.add_group_shape();group.name='Outer group'
        inner=group.shapes.add_group_shape();inner.name='Inner group'
        a=rect(inner.shapes,'Mirrored mark',0,0,10,10)
        b=rect(inner.shapes,'Frame marker',90,40,10,10)
        # Native group range 0..100 x 0..50 is mapped to 100..300 x 100..150.
        group.left=Pt(100);group.top=Pt(100);group.width=Pt(200);group.height=Pt(50)
        group._element.grpSpPr.xfrm.set('flipH','1')
        from pptflow.agent.template_adaptation import validate_matched_objects,validate_overlay_geometry
        profile=dict(sourceSlide=1,contentBox=[60,65,500,360],replaceableShapeIds=[group.shape_id])
        def check(*,removed=(),patch=(400,250,8,6),geometry=False,folder=None,texts=()):
            native=BytesIO();deck.save(native)
            pack=dict(nativePptxData=base64.b64encode(native.getvalue()).decode(),
                      adaptation=dict(canvas=[720,540],pages=[profile]))
            selected=dict(sourceSlide=1,preserveSourcePage=True)
            page=TemplatePage(slideId='P01',sourceSlide=1,explanation='local fixture',texts=list(texts),
                              svg='<svg/>',replaceShapeIds=list(removed))
            if not geometry:
                return validate_matched_objects(pack,page,profile,selection=selected)
            paint=Presentation();paint.slide_width=Pt(720);paint.slide_height=Pt(540)
            rect(paint.slides.add_slide(paint.slide_layouts[6]).shapes,'Patch',*patch)
            stream=BytesIO();paint.save(stream);stream.seek(0)
            pages=[dict(**page.model_dump(),layoutSelection=selected,explicitObjects=True)]
            if folder is not None:return compose(pack,pages,folder,stream,[1],strict_geometry=True)
            return validate_overlay_geometry(pack,pages,stream,[1])
        return slide,group,inner,a,b,profile,check,rect

    def test_local_mirror_checks_only_visible_leaf_positions(self):
        _,_,_,_,_,_,check,_=self._local_group_case()
        # A's actual x is 280..300, not 100..120. A sparse group is not a solid rectangle.
        for where in [(400,250,8,6),(102,102,8,6),(190,120,8,6)]:
            with self.subTest(where=where):check(patch=where,geometry=True)
        with self.assertRaisesRegex(ValueError,'Mirrored mark'):
            check(patch=(282,102,8,6),geometry=True)

    def test_local_mirror_composes_nested_flips(self):
        _,_,inner,_,_,_,check,_=self._local_group_case()
        inner._element.grpSpPr.xfrm.set('flipH','true')
        inner._element.grpSpPr.xfrm.set('flipV','true')
        with self.assertRaisesRegex(ValueError,'Mirrored mark'):
            check(patch=(102,142,8,6),geometry=True)
        with self.assertRaisesRegex(ValueError,'Frame marker'):
            check(patch=(282,102,8,6),geometry=True)
        check(patch=(102,102,8,6),geometry=True)

    def test_local_mirror_unknown_group_transform_fails_closed(self):
        for mode in ('rotation','missing-child-extent','empty-axis','invalid-boolean','unparsed-child'):
            with self.subTest(mode=mode):
                _,group,_,_,_,_,check,_=self._local_group_case()
                from lxml import etree
                xf=group._element.grpSpPr.xfrm
                if mode=='rotation':xf.set('rot','2700000')
                if mode=='missing-child-extent':xf.remove(xf.chExt)
                if mode=='empty-axis':xf.chExt.set('cx','0')
                if mode=='invalid-boolean':xf.set('flipH','maybe')
                if mode=='unparsed-child':etree.SubElement(group._element,'{urn:unknown}content')
                with self.assertRaises(ValueError):check(geometry=True)
                with self.assertRaises(ValueError):check(removed=[group.shape_id])

    def test_local_group_anchor_requires_explicit_whole_group_authority(self):
        from pptx.util import Pt
        slide,group,inner,a,b,profile,check,rect=self._local_group_case()
        # Positive both at declaration validation and at the independent strict compose guard.
        check(removed=[group.shape_id]);check(removed=[group.shape_id],geometry=True)
        def reject():
            for geometry in (False,True):
                with self.subTest(geometry=geometry),self.assertRaises(ValueError):
                    check(removed=[group.shape_id],geometry=geometry)
        profile['replaceableShapeIds']=[];reject()
        profile['replaceableShapeIds']=[group.shape_id]
        profile['protectedTopLevelShapeIds']=[a.shape_id];reject()
        profile.pop('protectedTopLevelShapeIds')
        profile['textRoles']={str(b.shape_id):'title'};reject()
        profile.pop('textRoles')
        # Half a point of edit tolerance is not deletion authority beyond the slot.
        profile['contentBox']=[100.2,100,250,150];reject()
        profile['contentBox']=[60,65,500,360]
        # The parent's own frame stays inside, but a retained descendant now crosses its edge.
        a.left=Pt(300);reject()

    def test_local_group_anchor_splices_at_earliest_root_and_keeps_both_layers(self):
        slide,group,_,_,_,profile,check,rect=self._local_group_case()
        back=rect(slide.shapes,'Lower logo',62,68,10,10)
        group._element.addprevious(back._element)
        front=rect(slide.shapes,'Front badge',155,123,5,4)
        later=rect(slide.shapes,'Second replaceable anchor',330,200,20,15)
        profile['replaceableShapeIds'].append(later.shape_id)
        profile['protectedTopLevelShapeIds']=[back.shape_id,front.shape_id]
        # User listed the later anchor first; the output z-order still follows original source order.
        removed=[later.shape_id,group.shape_id]
        check(removed=removed)
        with self.assertRaisesRegex(ValueError,'Lower logo'):
            check(removed=removed,patch=(63,70,8,6),geometry=True)
        with tempfile.TemporaryDirectory() as tmp:
            result=check(removed=removed,patch=(150,120,20,12),geometry=True,folder=Path(tmp)/'result')
            out=Presentation(result).slides[0]
            self.assertEqual([obj.name for obj in out.shapes],['Lower logo','Patch','Front badge'])
            self.assertEqual([out.shapes[i].shape_id for i in (0,2)],[back.shape_id,front.shape_id])

    def test_local_mirror_does_not_grant_text_rewrites_or_discard_required_fills(self):
        _,group,_,a,_,_,check,_=self._local_group_case()
        a.text='Source text'
        check()  # retained mirrored text is still optional and verbatim
        check(texts=[dict(shapeId=a.shape_id,text='Source text')])
        with self.assertRaises(ValueError):check(texts=[dict(shapeId=a.shape_id,text='Rewrite')])
        for direct in (False,True):
            with self.subTest(direct=direct),self.assertRaises(ValueError):
                check(texts=[dict(shapeId=a.shape_id,text='Required')],removed=[group.shape_id],geometry=direct)

    def test_local_group_anchor_blocks_unknown_lower_layer(self):
        from lxml import etree
        _,group,_,_,_,_,check,_=self._local_group_case()
        group._element.addprevious(etree.Element('{urn:unknown}possiblePicture'))
        with self.assertRaises(ValueError):check(removed=[group.shape_id],geometry=True)

    def test_local_group_anchor_cannot_discard_child_timing(self):
        from lxml import etree
        from pptflow.agent.native_template import NS
        slide,group,_,a,_,_,check,_=self._local_group_case()
        timing=etree.SubElement(slide._element,'{'+NS['p']+'}timing')
        etree.SubElement(timing,'{'+NS['p']+'}spTgt',spid=str(a.shape_id))
        for geometry in (False,True):
            with self.subTest(geometry=geometry),self.assertRaises(ValueError):
                check(removed=[group.shape_id],geometry=geometry)

    def test_matched_texts_bind_to_the_logical_source_page_after_reorder(self):
        from pptflow.agent.native_template import slide_catalog
        from pptflow.agent.template_adaptation import validate_matched_objects

        deck=Presentation()
        ordinary=deck.slides.add_slide(deck.slide_layouts[6])
        old=ordinary.shapes.add_textbox(Inches(1),Inches(1),Inches(2),Inches(1))
        old.text='Original first'
        moved=deck.slides.add_slide(deck.slide_layouts[6])
        group=moved.shapes.add_group_shape()
        nested=group.shapes.add_textbox(Inches(1),Inches(1),Inches(2),Inches(1))
        nested.text='Moved to front'
        self.assertNotEqual(old.shape_id,nested.shape_id)

        def validate_first(expected,other):
            stream=BytesIO();deck.save(stream);source=stream.getvalue()
            profile=dict(sourceSlide=1)
            pack=dict(nativePptxData=base64.b64encode(source).decode(),adaptation=dict(pages=[profile]))
            first=slide_catalog(source)[0]['texts']
            self.assertEqual([(r['shapeId'],r['text']) for r in first],[(expected.shape_id,expected.text)])
            def page(shape_id):
                return TemplatePage(slideId='P01',sourceSlide=1,explanation='selected source page',
                                    texts=[dict(shapeId=shape_id,text='Replaced')])
            validate_matched_objects(pack,page(expected.shape_id),profile)
            with self.assertRaises(ValueError):
                validate_matched_objects(pack,page(other.shape_id),profile)
            return pack,page(expected.shape_id)

        validate_first(old,nested)
        order=deck.slides._sldIdLst
        order.insert(0,order[1])
        pack,page=validate_first(nested,old)
        with tempfile.TemporaryDirectory() as tmp:
            result=compose(pack,[page.model_dump()],Path(tmp))
            self.assertEqual([r['text'] for r in slide_catalog(result.read_bytes())[0]['texts']],['Replaced'])

    def test_matched_texts_require_an_internal_source_slide_relationship(self):
        from lxml import etree
        from pptflow.agent.template_adaptation import validate_matched_objects

        deck=Presentation()
        slide=deck.slides.add_slide(deck.slide_layouts[6])
        shape=slide.shapes.add_textbox(Inches(1),Inches(1),Inches(2),Inches(1))
        shape.text='Source'
        stream=BytesIO();deck.save(stream)
        page=TemplatePage(slideId='P01',sourceSlide=1,explanation='selected source page',
                          texts=[dict(shapeId=shape.shape_id,text='Replaced')])
        profile=dict(sourceSlide=1)
        for problem in ('missing relationship','wrong type','missing target'):
            with self.subTest(problem=problem):
                output=BytesIO()
                with zipfile.ZipFile(BytesIO(stream.getvalue())) as original, zipfile.ZipFile(output,'w') as altered:
                    for info in original.infolist():
                        blob=original.read(info)
                        if info.filename=='ppt/_rels/presentation.xml.rels':
                            root=etree.fromstring(blob)
                            rel=next(row for row in root if row.get('Type').endswith('/slide'))
                            if problem=='missing relationship':root.remove(rel)
                            elif problem=='wrong type':rel.set('Type',rel.get('Type')+'Layout')
                            else:rel.set('Target','slides/absent.xml')
                            blob=etree.tostring(root)
                        altered.writestr(info,blob)
                pack=dict(nativePptxData=base64.b64encode(output.getvalue()).decode())
                with self.assertRaises(ValueError):
                    validate_matched_objects(pack,page,profile)

    def test_content_type_defaults_compare_extensions_case_insensitively(self):
        from lxml import etree
        root=etree.fromstring(b'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="JPG" ContentType="image/.jpg"/><Default Extension="jpg" ContentType="image/jpeg"/><Default Extension="PNG" ContentType="image/png"/><Default Extension="png" ContentType="image/png"/></Types>')
        normalize_content_type_defaults(root)
        values={node.get('Extension').lower():node.get('ContentType') for node in root}
        self.assertEqual(len(root),2)
        self.assertEqual(values,{'jpg':'image/jpeg','png':'image/png'})
        conflict=etree.fromstring(b'<Types><Default Extension="xyz" ContentType="application/one"/><Default Extension="XYZ" ContentType="application/two"/></Types>')
        with self.assertRaisesRegex(ValueError,'内容类型扩展名冲突'):normalize_content_type_defaults(conflict)
        single=etree.fromstring(b'<Types><Default Extension="JPG" ContentType="image/.jpg"/></Types>')
        normalize_content_type_defaults(single)
        self.assertEqual(single[0].get('ContentType'),'image/jpeg')

    def test_typed_marker_fills_missing_canvas_and_duplicate_bounds(self):
        from lxml import etree
        pack=dict(adaptation=dict(canvas=[1280,720],pages=[dict(sourceSlide=1,contentBox=[100,100,900,500])]))
        page=TemplatePage(slideId='P03',sourceSlide=1,explanation='real failed-call shape',texts=[],
            svg='<svg xmlns="http://www.w3.org/2000/svg"><g data-workbench-object="trend"/></svg>',
            nativeObjects=[dict(id='trend',kind='chart',dataRef='actual',box=dict(x=200,y=200,w=400,h=300))])
        validate_page(pack,page);root=etree.fromstring(page.svg.encode())
        self.assertEqual(root.get('viewBox'),'0 0 1280 720')
        self.assertEqual(list(map(float,root[0].get('data-pptx-bounds').split())),[200,200,400,300])

    def test_picture_binding_requires_declared_unprotected_top_level_slot(self):
        from PIL import Image
        original=Presentation();slide=original.slides.add_slide(original.slide_layouts[6])
        source=BytesIO();Image.new('RGB',(8,8),'red').save(source,format='PNG');source.seek(0)
        photo=slide.shapes.add_picture(source,Inches(1),Inches(1),Inches(4),Inches(3));photo_id=photo.shape_id
        title=slide.shapes.add_textbox(Inches(1),Inches(5),Inches(3),Inches(.5));title.text='Title'
        body=slide.shapes.add_textbox(Inches(1),Inches(6),Inches(3),Inches(.5));body.text='Body'
        raw=BytesIO();original.save(raw)
        pack=dict(nativePptxData=base64.b64encode(raw.getvalue()).decode(),adaptation=dict(pages=[dict(sourceSlide=1,protectedTopLevelShapeIds=[photo_id],pictureSlots=[dict(shapeId=photo_id)],title=title.shape_id,titleWidthPt=190,bodyInk={str(body.shape_id):'345C55'})]))
        fill=dict(sourceSlide=1,texts=[],replaceShapeIds=[],explicitObjects=True,explanation='native picture binding',pictureFills=[dict(shapeId=photo_id,assetId='photo')])
        asset=BytesIO();Image.new('RGB',(16,8),'blue').save(asset,format='JPEG');image=asset.getvalue()
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError,'unprotected native slot'):
                compose(pack,[fill],Path(tmp)/'protected',picture_assets={'photo':image})
            profile=pack['adaptation']['pages'][0]
            profile['protectedTopLevelShapeIds']=[]
            output=compose(pack,[fill],Path(tmp)/'bound',picture_assets={'photo':image})
            result=Presentation(output);bound=result.slides[0]
            replaced=next(shape for shape in bound.shapes if shape.shape_id==photo_id)
            self.assertEqual(replaced.image.blob,image)
            self.assertIsNone(replaced._element.spPr.xfrm.get('flipH'))
            self.assertIsNone(replaced._element.spPr.xfrm.get('flipV'))
            self.assertIsNone(replaced._element.blipFill.blip.find('a:extLst',replaced._element.nsmap))
            self.assertAlmostEqual(replaced.crop_left,1/6,places=3)
            resized=next(shape for shape in bound.shapes if shape.shape_id==title.shape_id)
            self.assertAlmostEqual(resized.width.pt,190,places=2)
            self.assertEqual(str(next(shape for shape in bound.shapes if shape.shape_id==body.shape_id).text_frame.paragraphs[0].runs[0].font.color.rgb),'345C55')
            with zipfile.ZipFile(output) as archive:
                media=[name for name in archive.namelist() if name.startswith('ppt/media/')]
                self.assertTrue(any(archive.read(name)==image for name in media))
                self.assertFalse(any(name.endswith('.wdp') for name in media))
                rels=archive.read('ppt/slides/_rels/slide1.xml.rels')
                self.assertNotIn(b'hdphoto',rels)

    def test_green_gold_original_page_binds_existing_earth_photo(self):
        import json
        from pptflow.agent.native_template import slide_catalog
        root=Path(__file__).resolve().parents[2]
        pack_dir=root/'.aippt/template-packs/green-gold-report-codex'
        if not (pack_dir/'pack.json').is_file():self.skipTest('Local private template unavailable')
        pack_manifest=json.loads((pack_dir/'pack.json').read_text(encoding='utf-8'))
        original=(pack_dir/pack_manifest['nativePptx']).read_bytes()
        profile=json.loads((root/'app/template-packs/green-gold-photo.json').read_text(encoding='utf-8'))['pages'][1].copy()
        profile.update(sourceSlide=1,pictureSlots=[dict(shapeId=35)],protectedTopLevelShapeIds=[])
        image=(root/'workflow/fixtures/earth-photo/apollo17-earth.jpg').read_bytes()
        texts=[dict(shapeId=row['shapeId'],text=row['text']) for row in slide_catalog(original)[0]['texts']]
        pack=dict(nativePptxData=base64.b64encode(original).decode(),adaptation=dict(pages=[profile]))
        page=dict(sourceSlide=1,texts=texts,replaceShapeIds=[],explanation='one-page native photo bind',notes='integration notes',sourceIds=['earthphoto'],
                  pictureFills=[dict(shapeId=35,assetId='earthphoto')])
        with tempfile.TemporaryDirectory() as tmp:
            output=compose(pack,[page],Path(tmp),outline=[dict(notes='integration notes',sourceIds=['earthphoto'])],picture_assets={'earthphoto':image})
            result=Presentation(output)
            self.assertEqual(len(result.slides),1)
            slide=result.slides[0]
            picture=next(shape for shape in slide.shapes if shape.shape_id==35)
            self.assertEqual(picture.image.blob,image)
            title=next(shape for shape in slide.shapes if shape.shape_id==profile['title'])
            self.assertAlmostEqual(title.width.pt,profile['titleWidthPt'],places=2)
            bodies={shape.shape_id:shape for shape,_,_,_ in __import__('pptflow.office_bridge',fromlist=['walk_native_shapes']).walk_native_shapes(slide.shapes)}
            for shape_id,ink in profile['bodyInk'].items():
                color=bodies[int(shape_id)].text_frame.paragraphs[0].runs[0].font.color.rgb
                self.assertEqual(str(color),ink)
            with zipfile.ZipFile(output) as archive:
                self.assertFalse(any(name.endswith('.wdp') for name in archive.namelist() if name.startswith('ppt/media/')))
                rels=archive.read('ppt/slides/_rels/slide1.xml.rels')
                self.assertNotIn(b'hdphoto',rels)
                self.assertTrue(any(name.startswith('ppt/notesSlides/notesSlide') for name in archive.namelist()))

    def test_picture_assets_without_requests_leave_template_unchanged(self):
        original=Presentation();slide=original.slides.add_slide(original.slide_layouts[6]);shape=slide.shapes.add_textbox(Inches(1),Inches(1),Inches(3),Inches(1));shape.text='Keep'
        raw=BytesIO();original.save(raw)
        pack=dict(nativePptxData=base64.b64encode(raw.getvalue()).decode(),adaptation=dict(pages=[dict(sourceSlide=1,pictureSlots=[])]))
        page=dict(sourceSlide=1,texts=[dict(shapeId=shape.shape_id,text='Keep')],replaceShapeIds=[],explanation='legacy page',pictureFills=[dict(shapeId=shape.shape_id,assetId='missing')])
        with tempfile.TemporaryDirectory() as tmp:
            output=compose(pack,[page],Path(tmp))
            self.assertEqual(Presentation(output).slides[0].shapes[0].text,'Keep')

    def test_duplicate_layout_chart_workbook_and_real_notes(self):
        original=Presentation();slide=original.slides.add_slide(original.slide_layouts[6])
        text=slide.shapes.add_textbox(Inches(1),Inches(1),Inches(5),Inches(1));text.text='Original title'
        art=slide.shapes.add_shape(1,0,0,Inches(.3),Inches(5));art_id=art.shape_id
        slide.notes_slide.notes_text_frame.text='Original note'
        buf=BytesIO();original.save(buf)
        pack=dict(nativePptxData=base64.b64encode(buf.getvalue()).decode(),adaptation=dict(pages=[dict(sourceSlide=1,replaceableShapeIds=[])]))
        pages=[dict(sourceSlide=1,texts=[dict(shapeId=text.shape_id,text='Title '+str(i))],replaceShapeIds=[],explanation='source evidence') for i in range(2)]
        overlay=Presentation();s=overlay.slides.add_slide(overlay.slide_layouts[6]);data=CategoryChartData();data.categories=['Apr','May'];data.add_series('Actual',[41,27])
        s.shapes.add_chart(XL_CHART_TYPE.LINE,Inches(1),Inches(2),Inches(5),Inches(2),data)
        s.shapes.add_table(2,2,Inches(1),Inches(4),Inches(5),Inches(1)).table.cell(0,0).text='Budget'
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);overlay.save(folder/'overlay.pptx')
            out=compose(pack,pages,folder/'result',folder/'overlay.pptx',[2],[dict(notes='Note A',sourceIds=['source']),dict(notes='Note B',sourceIds=['source'])])
            result=Presentation(out);self.assertEqual(len(result.slides),2)
            self.assertEqual(result.slides[0].shapes[0].text,'Title 0')
            self.assertEqual(result.slides[1].shapes[0].text,'Title 1')
            chart=next(s.chart for s in result.slides[1].shapes if s.has_chart)
            self.assertEqual(list(chart.series[0].values),[41,27]);self.assertTrue(chart.part.chart_workbook.xlsx_part.blob)
            self.assertTrue(any(s.has_table for s in result.slides[1].shapes))
            for s in result.slides:self.assertEqual(s.shapes[1]._element.xml,art._element.xml)
            self.assertIn('Note A',result.slides[0].notes_slide.notes_text_frame.text)
            self.assertIn('Note B',result.slides[1].notes_slide.notes_text_frame.text)
            from pptflow.checks import native_content
            evidence=native_content(out,[dict(slideId='P01',notes='Note A'),dict(slideId='P02',notes='Note B')])
            self.assertTrue(evidence['allOutlineNotesPresent'])
            with zipfile.ZipFile(BytesIO(buf.getvalue())) as before,zipfile.ZipFile(out) as after:
                for n in before.namelist():
                    if n.startswith(('ppt/slideMasters/','ppt/slideLayouts/','ppt/theme/')):self.assertEqual(before.read(n),after.read(n),n)

    def test_independent_page_replaces_original_shapes_and_keeps_native_text(self):
        original=Presentation();slide=original.slides.add_slide(original.slide_layouts[6])
        shape=slide.shapes.add_textbox(Inches(1),Inches(1),Inches(3),Inches(1));shape.text='template'
        raw=BytesIO();original.save(raw)
        pack=dict(nativePptxData=base64.b64encode(raw.getvalue()).decode(),adaptation=dict(pages=[dict(sourceSlide=1,replaceableShapeIds=[])]))
        pages=[dict(sourceSlide=1,texts=[dict(shapeId=shape.shape_id,text='filled')],replaceShapeIds=[],explanation='template'),dict(sourceSlide=1,texts=[],replaceShapeIds=[],explanation='independent',pageMode='svg-native')]
        overlay=Presentation();os=overlay.slides.add_slide(overlay.slide_layouts[6]);os.shapes.add_textbox(Inches(2),Inches(2),Inches(4),Inches(1)).text='independent'
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);overlay.save(folder/'overlay.pptx')
            result=Presentation(compose(pack,pages,folder/'out',folder/'overlay.pptx',[2]))
            self.assertEqual([s.text for s in result.slides[0].shapes if s.has_text_frame],['filled'])
            self.assertEqual([s.text for s in result.slides[1].shapes if s.has_text_frame],['independent'])
            self.assertEqual(result.slides[1]._element.get('showMasterSp'),'0')

    def test_v20_selected_objects_full_canvas_and_shared_image(self):
        from PIL import Image
        original=Presentation();slide=original.slides.add_slide(original.slide_layouts[6])
        raw_image=BytesIO();Image.new('RGB',(8,8),'red').save(raw_image,format='PNG');raw_image.seek(0)
        first=slide.shapes.add_picture(raw_image,Inches(1),Inches(1),Inches(1),Inches(1));raw_image.seek(0)
        slide.shapes.add_picture(raw_image,Inches(3),Inches(1),Inches(1),Inches(1))
        stream=BytesIO();original.save(stream)
        pack=dict(nativePptxData=base64.b64encode(stream.getvalue()).decode(),adaptation=dict(canvas=[1280,720],pages=[dict(sourceSlide=1,replaceableShapeIds=[],contentBox=[200,200,400,300])]))
        page=TemplatePage(slideId='P01',sourceSlide=1,explanation='selection',texts=[],replaceShapeIds=[first.shape_id],allowFullCanvas=True,svg='<svg xmlns="http://www.w3.org/2000/svg"><g data-pptx-bounds="10 10 100 100"/></svg>')
        with self.assertRaises(ValueError):validate_page(pack,page)
        validate_page(pack,page,explicit_objects=True)
        bad=page.model_copy(update={'replaceShapeIds':[999]})
        with self.assertRaisesRegex(ValueError,'实际存在'):validate_page(pack,bad,explicit_objects=True)
        with tempfile.TemporaryDirectory() as tmp:
            result=Presentation(compose(pack,[dict(sourceSlide=1,texts=[],replaceShapeIds=[first.shape_id],explanation='selected',explicitObjects=True)],Path(tmp)))
            self.assertEqual(sum(s.shape_type==13 for s in result.slides[0].shapes),1)
            self.assertEqual(result.slides[0].shapes[0].image.blob,raw_image.getvalue())

    def test_v20_independent_page_can_reuse_actual_slide_background(self):
        from lxml import etree
        from pptx.dml.color import RGBColor
        original=Presentation();slide=original.slides.add_slide(original.slide_layouts[6]);slide.background.fill.solid();slide.background.fill.fore_color.rgb=RGBColor.from_string('123456')
        slide.shapes.add_textbox(Inches(1),Inches(1),Inches(3),Inches(1)).text='original'
        stream=BytesIO();original.save(stream)
        pack=dict(nativePptxData=base64.b64encode(stream.getvalue()).decode(),adaptation=dict(pages=[dict(sourceSlide=1,replaceableShapeIds=[])]))
        self.assertTrue(has_slide_background(pack,1))
        overlay=Presentation();os=overlay.slides.add_slide(overlay.slide_layouts[6]);os.shapes.add_textbox(Inches(2),Inches(2),Inches(3),Inches(1)).text='new'
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);overlay.save(folder/'overlay.pptx')
            pages=[dict(sourceSlide=1,texts=[],replaceShapeIds=[],explanation='background',pageMode='svg-native',preserveTemplateBackground=True)]
            output=compose(pack,pages,folder/'out',folder/'overlay.pptx',[1]);result=Presentation(output).slides[0]
            self.assertEqual(str(result.background.fill.fore_color.rgb),'123456')
            self.assertEqual([s.text for s in result.shapes if s.has_text_frame],['new'])
            self.assertEqual(result._element.get('showMasterSp'),'0')

    def test_v21_actual_overlay_geometry_and_canvas_rejected(self):
        original=Presentation();original.slide_width=Inches(10);original.slide_height=Inches(7.5);original.slides.add_slide(original.slide_layouts[6]);raw=BytesIO();original.save(raw)
        pack=dict(nativePptxData=base64.b64encode(raw.getvalue()).decode(),adaptation=dict(canvas=[1280,720],pages=[dict(sourceSlide=1,contentBox=[0,0,500,400],replaceableShapeIds=[])]))
        page=dict(sourceSlide=1,texts=[],replaceShapeIds=[],explanation='test')
        overlay=Presentation();overlay.slide_width=Inches(13.333333);overlay.slide_height=Inches(7.5);slide=overlay.slides.add_slide(overlay.slide_layouts[6]);slide.shapes.add_shape(1,Inches(7),Inches(1),Inches(1),Inches(1))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'overlay.pptx';overlay.save(path)
            with self.assertRaisesRegex(ValueError,'画布尺寸不一致'):compose(pack,[page],Path(tmp)/'first',path,[1],strict_geometry=True)
            original.slide_width=overlay.slide_width;original.slide_height=overlay.slide_height;raw=BytesIO();original.save(raw);pack['nativePptxData']=base64.b64encode(raw.getvalue()).decode()
            with self.assertRaisesRegex(ValueError,'实际原生对象超出'):compose(pack,[page],Path(tmp)/'second',path,[1],strict_geometry=True)

    def test_v21_nonuniform_group_rotation_is_not_falsely_accepted(self):
        original=Presentation();original.slides.add_slide(original.slide_layouts[6]);raw=BytesIO();original.save(raw)
        pack=dict(nativePptxData=base64.b64encode(raw.getvalue()).decode(),adaptation=dict(canvas=[1280,720],pages=[dict(sourceSlide=1,contentBox=[0,0,1280,720],replaceableShapeIds=[])]))
        overlay=Presentation();slide=overlay.slides.add_slide(overlay.slide_layouts[6]);group=slide.shapes.add_group_shape();child=group.shapes.add_shape(1,Inches(1),Inches(1),Inches(1),Inches(1));child.rotation=45;group.width=group.width*2
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'overlay.pptx';overlay.save(path)
            with self.assertRaisesRegex(ValueError,'非等比'):compose(pack,[dict(sourceSlide=1,texts=[],replaceShapeIds=[],explanation='test')],Path(tmp)/'out',path,[1],strict_geometry=True)

    def test_connector_endpoints_follow_remapped_overlay_objects(self):
        from pptx.enum.shapes import MSO_CONNECTOR
        from lxml import etree
        original=Presentation();s=original.slides.add_slide(original.slide_layouts[6]);s.shapes.add_shape(1,Inches(.2),Inches(.2),Inches(.5),Inches(.5));raw=BytesIO();original.save(raw)
        pack=dict(nativePptxData=base64.b64encode(raw.getvalue()).decode(),adaptation=dict(pages=[dict(sourceSlide=1,replaceableShapeIds=[])]))
        overlay=Presentation();s=overlay.slides.add_slide(overlay.slide_layouts[6]);a=s.shapes.add_shape(1,Inches(1),Inches(1),Inches(1),Inches(1));b=s.shapes.add_shape(1,Inches(4),Inches(1),Inches(1),Inches(1));connector=s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,Inches(2),Inches(1),Inches(4),Inches(1));connector.begin_connect(a,0);connector.end_connect(b,0)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'overlay.pptx';overlay.save(path)
            output=compose(pack,[dict(sourceSlide=1,texts=[],replaceShapeIds=[],explanation='test')],Path(tmp)/'out',path,[1])
            with zipfile.ZipFile(output) as archive:root=etree.fromstring(archive.read('ppt/slides/slide1.xml'))
            ns={'p':'http://schemas.openxmlformats.org/presentationml/2006/main','a':'http://schemas.openxmlformats.org/drawingml/2006/main'}
            shapes=root.xpath('//p:sp/p:nvSpPr/p:cNvPr/@id',namespaces=ns)
            endpoints=root.xpath('//a:stCxn/@id|//a:endCxn/@id',namespaces=ns)
            self.assertEqual(set(endpoints),set(shapes[-2:]))
            self.assertNotIn(shapes[0],endpoints)

    def test_only_declared_content_can_be_replaced(self):
        pack=dict(adaptation=dict(pages=[dict(sourceSlide=1,replaceableShapeIds=[5],contentBox=[100,100,900,500])]))
        page=TemplatePage(slideId='P01',sourceSlide=1,explanation='test',texts=[],replaceShapeIds=[6])
        with self.assertRaises(ValueError):validate_page(pack,page)
        page.replaceShapeIds=[5];page.svg='<svg xmlns="http://www.w3.org/2000/svg"><g data-pptx-bounds="0 0 1280 720"/></svg>'
        with self.assertRaises(ValueError):validate_page(pack,page)


if __name__=='__main__':unittest.main()
