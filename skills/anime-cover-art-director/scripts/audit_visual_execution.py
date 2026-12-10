"""Offline declaration audit; not a host-level interceptor or image quality detector."""
import argparse
import json
from pathlib import Path

DIMENSIONS = ('art_style', 'medium', 'structure', 'technique')
CONTRACT = ('core','art_style','medium','structure','technique','visible_evidence','failure_modes')
CHECKS = ('aesthetics','creativity','medium','structure','identity','copy','use_readability','specification')
MODES = ('design_only','select_then_produce','direct_produce','implementation_only','revision_only','qa_only','discussion_only')
ROUTES = ('visual_exploration','selected_visual','asset_level','layout_only','nonvisual')

def filled(value):
    return isinstance(value,str) and bool(value.strip())

def audit(d):
    errors=[]; warnings=[]
    def require(ok,msg):
        if not ok: errors.append(msg)
    mode=d.get('mode'); route=d.get('route'); stage=d.get('stage'); ex=d.get('exploration',{}); actions=d.get('actions',[]); qa=d.get('qa',{}); auth=d.get('authorization',{})
    require(d.get('schema_version')=='1.0','schema version')
    require(mode in MODES and route in ROUTES,'invalid mode/route')
    require(stage in ('exploring','review','selected','producing','qa','delivered','blocked'),'invalid stage')
    if route=='visual_exploration':
        if ex.get('status')=='pass':
            for key in DIMENSIONS:
                x=ex.get('dimensions',{}).get(key,{})
                alts=x.get('alternatives',[])
                require(isinstance(alts,list) and len(set(a for a in alts if filled(a)))>=2 and filled(x.get('decision')) and filled(x.get('impact')),f'{key}: comparison/decision/impact required')
            exp=ex.get('experiment',{})
            if exp.get('status')=='run':
                require(all(filled(exp.get(k)) for k in ('tool','output','observation','impact','limitations')),'experiment evidence incomplete')
            else:
                require(exp.get('status')=='not_applicable' and filled(exp.get('reason')),'experiment not run or justified; mark partial')
        else:
            require(filled(ex.get('reason')) or stage=='exploring','partial exploration reason required')
            warnings.append('exploration not fully verified')
        if stage in ('review','selected','producing','qa','delivered'):
            cs=d.get('candidates',[])
            require(bool(cs),'candidate required')
            for c in cs:
                require(all(filled(c.get(k)) for k in CONTRACT),'candidate visible contract missing')
    production=[a for a in actions if a.get('kind') in ('image_generate','image_edit','assemble','layout')]
    if production:
        require(mode not in ('design_only','qa_only','discussion_only') and auth.get('confirmed') is True and filled(auth.get('instruction')),'production authorization required')
    if route=='layout_only':
        require(not any(a.get('kind') in ('image_generate','image_edit') for a in actions),'layout-only must not generate or edit images')
        for a in production:
            require(a.get('source_hashes') and a.get('source_hashes')==a.get('after_hashes'),'layout source hashes changed/missing')
    if route=='asset_level':
        comps=d.get('components',[]); ids=[c.get('id') for c in comps]
        require(bool(ids) and len(ids)==len(set(ids)) and all(filled(i) for i in ids),'component IDs required and unique')
        accepted=set()
        for a in actions:
            k=a.get('kind')
            if k in ('image_generate','image_edit'):
                target=a.get('target'); out=a.get('outputs',[]); accepted.discard(target)
                require(target in ids,'unknown component target')
                require(isinstance(out,list) and len(out)==1 and out[0].get('id')==target and filled(out[0].get('path')) and out[0].get('shape')=='single_component','wrong output / unapproved sheet')
                if len(out)==1 and out[0].get('accepted') is True and out[0].get('id')==target and out[0].get('shape')=='single_component': accepted.add(target)
            if k=='reuse':
                require(a.get('target') in ids and filled(a.get('path')) and filled(a.get('sha256')) and a.get('accepted') is True,'unverified reused component')
                if a.get('accepted') is True: accepted.add(a.get('target'))
            if k=='assemble':
                require(set(ids)==accepted,'assembly before all components accepted')
                require(filled(a.get('tool')) and 'image_gen' not in a.get('tool','').lower() and a.get('tool_kind') != 'generative' and filled(a.get('path')),'actual assembly tool/output required')
        if stage=='delivered': require(set(ids)==accepted and any(a.get('kind')=='assemble' for a in actions),'incomplete component delivery')
    if stage=='delivered':
        require(qa.get('status') in ('pass','partial'),'delivery needs QA')
    if qa.get('status')=='pass' and route!='nonvisual':
        checks=qa.get('checks',{})
        for key in CHECKS:
            c=checks.get(key,{})
            require(c.get('status') in ('pass','not_applicable') and filled(c.get('evidence')),f'QA missing or failed: {key}')
        require(qa.get('actual_output_observed') is True,'actual output not observed')
    if qa.get('status')=='partial':
        require(filled(qa.get('reason')),'partial QA reason required')
    return {'valid':not errors,'errors':errors,'warnings':warnings,'scope':'declared workflow only'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('ledger',type=Path);a=p.parse_args()
    try: result=audit(json.loads(a.ledger.read_text()))
    except (ValueError,TypeError,KeyError,AttributeError,OSError) as e: result={'valid':False,'errors':[str(e)]}
    print(json.dumps(result,ensure_ascii=False,indent=2));return 0 if result['valid'] else 1
if __name__=='__main__': raise SystemExit(main())
