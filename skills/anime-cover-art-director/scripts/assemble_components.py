"""Basic local asset assembly. Requires Pillow. Does not verify copy visually."""
import argparse
import json
from pathlib import Path
from PIL import Image, ImageChops


def assemble(manifest, base):
    if manifest.get('mode') != 'asset_level':
        raise ValueError('asset_level required')
    auth = manifest['authorization']
    if not auth.get('confirmed') or not auth.get('instruction') or 'assembly' not in auth.get('scope', []):
        raise ValueError('assembly authorization required')
    spec = manifest['canvas']
    w, h = spec['width'], spec['height']
    if type(w) is not int or type(h) is not int or not (0 < w <= 16000 and 0 < h <= 16000):
        raise ValueError('invalid canvas')
    canvas = Image.new('RGBA', (w, h), (0, 0, 0, 0) if spec['transparent'] else (255, 255, 255, 255))
    assets = manifest['components']
    by_id = {a['id']: a for a in assets}
    if len(by_id) != len(assets) or not assets:
        raise ValueError('duplicate or empty components')
    policy = manifest.get('layout_policy', {})
    no_overlap = policy.get('no_overlap', True)
    threshold = policy.get('alpha_threshold', 8)
    gap = policy.get('min_row_gap', 0)
    if type(no_overlap) is not bool or type(threshold) is not int or not 1 <= threshold <= 255 or type(gap) is not int or gap < 0:
        raise ValueError('invalid layout policy')
    allowed = set()
    for pair in policy.get('allowed_overlap_pairs', []):
        if not isinstance(pair, list) or len(pair) != 2 or pair[0] == pair[1] or any(k not in by_id for k in pair):
            raise ValueError('invalid overlap exception')
        allowed.add(frozenset(pair))
    if (allowed or not no_overlap) and not policy.get('overlap_authorization'):
        raise ValueError('overlap exception authorization required')
    placed = []
    rows = {}
    used = set()
    copy = []
    for item in manifest['layout']:
        a = by_id[item['id']]
        if a['status'] != 'accepted' or not a.get('version'):
            raise ValueError('component not accepted/versioned')
        if any(d not in by_id or by_id[d]['status'] != 'accepted' for d in a.get('dependencies', [])):
            raise ValueError('missing accepted dependency')
        p = Path(base, a['path']).resolve()
        if not p.is_relative_to(Path(base).resolve()):
            raise ValueError('asset path outside project')
        with Image.open(p) as im:
            if a.get('transparent'):
                if 'A' not in im.getbands() and 'transparency' not in im.info:
                    raise ValueError('missing alpha')
            img = im.convert('RGBA')
        if a.get('transparent'):
            lo, hi = img.getchannel('A').getextrema()
            if lo != 0 or hi == 0:
                raise ValueError('no transparent or visible pixels')
        x, y, nw = item['x'], item['y'], item['width']
        if any(type(v) is not int for v in (x,y,nw)) or nw <= 0:
            raise ValueError('invalid geometry')
        nh = max(1, round(img.height * nw / img.width))
        if 'height' in item and item['height'] != nh:
            raise ValueError('aspect distortion')
        if x < 0 or y < 0 or x + nw > w or y + nh > h:
            raise ValueError('component outside canvas')
        if (nw,nh) != img.size:
            img = img.resize((nw,nh), Image.Resampling.LANCZOS)
        mask = img.getchannel('A').point([0 if v < threshold else 255 for v in range(256)])
        bounds = mask.getbbox()
        if bounds is None:
            raise ValueError('no visible component at alpha threshold')
        l,t,r,b = bounds
        rect = (x+l, y+t, x+r, y+b)
        if no_overlap:
            for prev_id, px, py, pmask, prect in placed:
                left, top = max(rect[0],prect[0]), max(rect[1],prect[1])
                right, bottom = min(rect[2],prect[2]), min(rect[3],prect[3])
                if left < right and top < bottom and frozenset((a['id'],prev_id)) not in allowed:
                    current = mask.crop((left-x,top-y,right-x,bottom-y))
                    previous = pmask.crop((left-px,top-py,right-px,bottom-py))
                    if ImageChops.multiply(current,previous).getbbox():
                        raise ValueError(f'visible pixel overlap: {prev_id} / {a["id"]}')
        placed.append((a['id'], x, y, mask, rect))
        row = item.get('row')
        if row is not None:
            if type(row) is not int or row < 0:
                raise ValueError('invalid row')
            rt, rb = rows.get(row, (rect[1],rect[3]))
            rows[row] = (min(rt,rect[1]),max(rb,rect[3]))
        elif gap and a.get('role') != 'decoration':
            raise ValueError('row required for main component when min_row_gap is set')
        canvas.alpha_composite(img, (x,y))
        if a['id'] not in used:
            copy.extend(a.get('copy', []))
        used.add(a['id'])
    ordered = sorted(rows.items())
    for (a, (_, bottom)), (b, (top, _)) in zip(ordered, ordered[1:]):
        if top-bottom < gap:
            raise ValueError(f'row gap below minimum: {a} / {b} ({top-bottom}px < {gap}px)')
    if used != set(by_id):
        raise ValueError('unplaced component')
    from collections import Counter
    if Counter(copy) != Counter(manifest['required_copy']):
        raise ValueError('copy inventory mismatch')
    if spec['transparent'] and canvas.getchannel('A').getextrema()[0] != 0:
        raise ValueError('final canvas has no transparent pixels')
    return canvas


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('manifest', type=Path)
    p.add_argument('output', type=Path)
    a = p.parse_args()
    if a.output.suffix.lower() != '.png':
        p.error('output must be PNG')
    data = json.loads(a.manifest.read_text(encoding='utf-8'))
    assemble(data, a.manifest.parent).save(a.output)
    print('Structural assembly complete; visual/copy/edge QA still required.')

if __name__ == '__main__':
    main()
