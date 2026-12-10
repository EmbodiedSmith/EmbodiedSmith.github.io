#!/usr/bin/env python3
"""Pack the three pictures from tree_cards.py into one WebP: the views stacked top to bottom with a gap between them.
Colour is spread outwards from the leaves into the transparent area, so edges do not pick up a dark fringe when the
picture is filtered. usage: pack_cards.py PREFIX OUT.webp   (prints the JSON the page needs)"""
import sys, json
import numpy as np
from PIL import Image, ImageFilter
prefix, out = sys.argv[1:3]
GAP = 16
meta = json.load(open(prefix + '.json'))
def spread(im):
    a = np.asarray(im, dtype=np.float32) / 255.0
    rgb, al = a[..., :3].copy(), a[..., 3]
    known = al > 0.04
    for radius in (1.5, 3, 6, 12, 24, 48):
        pm = Image.fromarray((np.dstack([rgb * known[..., None], known.astype(np.float32)]) * 255).astype(np.uint8), 'RGBA').filter(ImageFilter.GaussianBlur(radius))
        b = np.asarray(pm, dtype=np.float32) / 255.0
        got = (b[..., 3] > 0.01) & ~known
        rgb[got] = b[..., :3][got] / b[..., 3][got][:, None]
        known = known | got
    rgb[~known] = rgb[known].mean(axis=0)
    return Image.fromarray((np.dstack([np.clip(rgb, 0, 1), al]) * 255).round().astype(np.uint8), 'RGBA')
views = [spread(Image.open(f'{prefix}_{k}.png').convert('RGBA')) for k in range(3)]
w, h = views[0].size
atlas = Image.new('RGBA', (w, h * 3 + GAP * 2), tuple(int(v) for v in np.asarray(views[0]).reshape(-1, 4)[:, :3].mean(axis=0)) + (0,))
for k, v in enumerate(views): atlas.paste(v, (0, k * (h + GAP)))
atlas.save(out, 'WEBP', quality=84, alpha_quality=92, method=6, exact=True)
H = atlas.size[1]
print(json.dumps({'half': round(meta['half'], 3), 'height': round(meta['height'], 3), 'v': [[round(1 - (k * (h + GAP) + h) / H, 5), round(1 - k * (h + GAP) / H, 5)] for k in range(3)], 'px': list(atlas.size)}))
