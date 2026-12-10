import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/anime-cover-art-director/scripts'))
from audit_visual_execution import audit, DIMENSIONS, CONTRACT, CHECKS
import test_modular_graphics

class VisualRegression(unittest.TestCase):
    def base(self, route='visual_exploration'):
        return {'schema_version':'1.0','mode':'design_only','route':route,'stage':'review','exploration':{'status':'pass','dimensions':{k:{'alternatives':['first','second'],'decision':'first','impact':'visible change'} for k in DIMENSIONS},'experiment':{'status':'run','tool':'Pillow','output':'crop.png','observation':'visible','impact':'change crop','limitations':'synthetic'}},'candidates':[{k:'specific' for k in CONTRACT}],'authorization':{'confirmed':False,'instruction':''},'actions':[],'qa':{'status':'not_started','checks':{}}}
    def test_avatar_labels_only(self):
        m=self.base();self.assertTrue(audit(m)['valid']);m['exploration']['dimensions']['medium']={'alternatives':['watercolor'],'decision':'watercolor'};self.assertFalse(audit(m)['valid'])
    def test_logo_no_visible_contract(self):
        m=self.base(); del m['candidates'][0]['structure'];self.assertFalse(audit(m)['valid'])
    def test_media_and_structure_failure(self):
        for dim in ('medium','structure','creativity','aesthetics'):
            m=self.base('selected_visual');m['qa']={'status':'pass','actual_output_observed':True,'checks':{k:{'status':'pass','evidence':'observed'} for k in CHECKS}};self.assertTrue(audit(m)['valid']);m['qa']['checks'][dim]['status']='failed';self.assertFalse(audit(m)['valid'])
    def test_fake_experiment(self):
        m=self.base();del m['exploration']['experiment']['output'];self.assertFalse(audit(m)['valid'])
    def test_partial_honest(self):
        m=self.base();m['exploration']={'status':'partial','reason':'tool unavailable'};self.assertTrue(audit(m)['valid']);self.assertTrue(audit(m)['warnings'])
    def test_nonvisual_no_forced_art(self):
        m=self.base('nonvisual');del m['exploration'];del m['candidates'];self.assertTrue(audit(m)['valid'])
    def test_selection_not_authorization(self):
        m=self.base();m['actions']=[{'kind':'image_generate'}];self.assertFalse(audit(m)['valid'])
    def test_modular_sheet_and_incomplete(self):
        m=self.base('asset_level');m.update(mode='direct_produce',stage='producing',authorization={'confirmed':True,'instruction':'逐件制作'},components=[{'id':'title'},{'id':'gift'}]);m['actions']=[{'kind':'image_generate','target':'title','outputs':[{'id':'title','path':'sheet.png','shape':'sheet','accepted':True}]}];self.assertFalse(audit(m)['valid']);m['actions'][0]['outputs'][0]['shape']='single_component';self.assertTrue(audit(m)['valid']);m['actions'].append({'kind':'assemble','tool':'Pillow','path':'out.png'});self.assertFalse(audit(m)['valid'])
    def test_layout_repaint_and_hashes(self):
        m=self.base('layout_only');m.update(mode='revision_only',authorization={'confirmed':True,'instruction':'松散一点'});m['actions']=[{'kind':'image_generate'}];self.assertFalse(audit(m)['valid']);m['actions']=[{'kind':'layout','source_hashes':{'title':'a'},'after_hashes':{'title':'a'}}];self.assertTrue(audit(m)['valid']);m['actions'][0]['after_hashes']['title']='b';self.assertFalse(audit(m)['valid'])
    def test_no_false_qa(self):
        m=self.base('selected_visual');m['qa']={'status':'pass','actual_output_observed':False,'checks':{k:{'status':'pass','evidence':'observed'} for k in CHECKS}};self.assertFalse(audit(m)['valid'])

class LayoutRegression(unittest.TestCase):
    setUp = test_modular_graphics.ModularTests.setUp
    def test_overlapping_alpha(self):
        from assemble_components import assemble
        self.m['layout'][1]['y']=8
        with self.assertRaisesRegex(ValueError,'visible pixel overlap'):assemble(self.m,self.base)
    def test_transparent_borders_can_overlap(self):
        from assemble_components import assemble
        self.m['layout'][1]['y']=11
        assemble(self.m,self.base)
    def test_row_gap(self):
        from assemble_components import assemble
        self.m['layout_policy']={'min_row_gap':16}; self.m['layout'][0]['row']=0;self.m['layout'][1]['row']=1
        with self.assertRaisesRegex(ValueError,'row gap'):assemble(self.m,self.base)
        self.m['layout'][1]['y']=27;assemble(self.m,self.base)
    def test_overlap_exception(self):
        from assemble_components import assemble
        self.m['layout'][1]['y']=8; self.m['layout_policy']={'allowed_overlap_pairs':[['title','gift']]}
        with self.assertRaisesRegex(ValueError,'authorization'):assemble(self.m,self.base)
        self.m['layout_policy']['overlap_authorization']='explicit decoration overlap';assemble(self.m,self.base)
