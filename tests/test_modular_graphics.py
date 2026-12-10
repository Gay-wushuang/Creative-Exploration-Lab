import unittest, tempfile, sys, copy
from pathlib import Path
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/anime-cover-art-director/scripts'))
from assemble_components import assemble

class ModularTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.base=Path(self.tmp.name)
        for name,color in [('title','red'),('gift','blue')]:
            im=Image.new('RGBA',(10,10)); im.paste(color,(2,2,8,8)); im.save(self.base/(name+'.png'))
        self.m={'mode':'asset_level','authorization':{'confirmed':True,'instruction':'制作并拼装','scope':['assembly']},'canvas':{'width':40,'height':60,'transparent':True},'components':[{'id':n,'path':n+'.png','version':1,'status':'accepted','transparent':True,'copy':[n],'dependencies':(['title'] if n=='gift' else [])} for n in ['title','gift']], 'layout':[{'id':'title','x':5,'y':5,'width':10},{'id':'gift','x':5,'y':25,'width':10}], 'required_copy':['title','gift']}
    def test_pixels_and_gap(self):
        out=assemble(self.m,self.base); self.assertEqual(out.size,(40,60)); self.assertEqual(out.getpixel((7,7)),(255,0,0,255)); self.assertEqual(out.getpixel((7,27)),(0,0,255,255)); self.assertEqual(out.getpixel((7,20))[3],0)
    def test_revision_preserves_other(self):
        before=assemble(self.m,self.base); im=Image.new('RGBA',(10,10)); im.paste('green',(2,2,8,8)); im.save(self.base/'gift.png'); self.m['components'][1]['version']=2; after=assemble(self.m,self.base); self.assertEqual(before.crop((0,0,40,20)).tobytes(),after.crop((0,0,40,20)).tobytes()); self.assertNotEqual(before.tobytes(),after.tobytes())
    def test_rejections(self):
        mutations=[lambda m:m['authorization'].update(confirmed=False),lambda m:m['components'][1].update(status='unverified'),lambda m:m['components'][1].update(dependencies=['missing']),lambda m:m['layout'][0].update(x=39),lambda m:m['layout'][0].update(height=4),lambda m:m['layout'].pop(),lambda m:m['required_copy'].append('missing'),lambda m:m['components'][1].update(id='title')]
        for f in mutations:
            with self.subTest(f=f):
                m=copy.deepcopy(self.m); f(m)
                with self.assertRaises(ValueError): assemble(m,self.base)
    def test_fake_transparency(self):
        Image.new('RGB',(10,10),'white').save(self.base/'gift.png')
        with self.assertRaisesRegex(ValueError,'missing alpha'): assemble(self.m,self.base)
    def test_opaque_alpha(self):
        Image.new('RGBA',(10,10),'white').save(self.base/'gift.png')
        with self.assertRaisesRegex(ValueError,'no transparent'): assemble(self.m,self.base)
    def test_routes(self):
        root=Path(__file__).resolve().parents[1]/'skills/anime-cover-art-director'; main=(root/'SKILL.md').read_text(); mod=(root/'domains/modular-graphics.md').read_text(); self.assertIn('选案不自动授权制作',mod); self.assertIn('不得用整图重绘冒充组件复用',main); self.assertIn('普通整图不强制切换',main); self.assertIn('不重新生成整图',(root/'assets/generation-brief-template.md').read_text())
if __name__=='__main__': unittest.main()
