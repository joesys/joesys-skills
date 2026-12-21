#!/usr/bin/env python3
"""Compile a trusted world manifest into a file:// reader and standalone SVG plates."""
import argparse
import html
import json
import re
import shutil
import zipfile
from pathlib import Path


def check(ok, why):
    if not ok:
        raise ValueError(why)


def esc(s):
    return html.escape(str(s), quote=True)


def plate(book, m, index):
    ink, cream, green, gold = '#193540', '#fbf6e9', '#205f52', '#efc27b'
    prefix = m['id'] + '-'
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1800 1360" width="1800" height="1360" role="group" aria-label="'
        + esc(m['title'])
        + '" font-family="Segoe UI,Arial,sans-serif">',
        f'<defs><clipPath id="{prefix}field"><rect y="112" width="1246" height="1188"/></clipPath>',
        f'<pattern id="{prefix}hatch" width="17" height="17" patternUnits="userSpaceOnUse"><path d="M0 17L17 0" stroke="#925428" stroke-width="3"/></pattern></defs>',
    ]
    add = svg.append

    def rect(x, y, w, h, c):
        add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{c}"/>')

    def text(x, y, value, size=19, col=ink, kind='', align='start'):
        face = 'Georgia,serif' if 'serif' in kind else 'Segoe UI,Arial,sans-serif'
        attrs = ' font-weight="700"' if 'bold' in kind else ''
        if 'italic' in kind:
            attrs += ' font-style="italic"'
        if 'halo' in kind:
            attrs += f' stroke="{cream}" stroke-width="5" stroke-linejoin="round" paint-order="stroke"'
        add(
            f'<text x="{x}" y="{y}" fill="{col}" font-family="{face}" font-size="{size}" text-anchor="{align}"{attrs}>{esc(value)}</text>'
        )

    def pin(x, y, i):
        add(f'<circle cx="{x}" cy="{y}" r="19" fill="{ink}" stroke="{gold}" stroke-width="4"/>')
        text(x, y + 6, i, 17, cream, 'bold', 'middle')

    def field(x, y):
        check(0 <= x <= 1246 and 112 <= y <= 1300, f"Off map: {m['id']} {x},{y}")

    rect(0, 0, 1800, 1360, cream)
    rect(1246, 0, 554, 1360, ink)
    rect(0, 0, 1246, 7, green)
    text(36, 41, book['title'].upper() + '     /     ATLAS     •     ' + book['edition'], 16, green, 'bold')
    text(34, 91, m['title'], 39, ink, 'serif bold')
    text(1210, 86, m.get('subtitle', ''), 19, green, 'serif italic', 'end')
    text(36, 1335, m['footer'], 16)
    text(1284, 53, f"{index:02}   /   {len(book['maps']):02}    •    " + m['section'], 18, gold, 'bold')
    rect(1284, 76, 476, 1, '#48636d')
    text(1284, 130, 'MAP KEY', 18, gold, 'bold')
    rect(0, 112, 1246, 1188, '#dfeced')
    y = 180
    for layer in m['layers']:
        path = layer['path']
        check(re.fullmatch(r'[MmLlHhVvQqCcTtSsAaZz0-9eE.,+\s-]+', path), 'Invalid SVG path data')
        fill, stroke = layer.get('fill', 'none'), layer.get('stroke', '#787766')
        check(
            all(re.fullmatch(r'#[0-9a-fA-F]{6}', c) or c == 'none' for c in [stroke, fill] if c != 'hatch'),
            'Invalid colour',
        )
        if fill == 'hatch':
            fill = f'url(#{prefix}hatch)'
        line = fill == 'none'
        style = f'fill="{fill}" stroke="{stroke}" stroke-width="{5 if line else 2}"'
        if layer.get('dash'):
            style += ' stroke-dasharray="16 9"'
        add(f'<path clip-path="url(#{prefix}field)" d="{path}" {style}/>')
        shape = 'h42' if line else 'v-14h42v28h-42Z'
        if line or layer.get('fill') == 'hatch':
            rect(1286, y - 14, 42, 28, '#dfeced')
        add(f'<path d="M1286 {y}{shape}" {style}/>')
        text(1350, y + 7, layer['label'], 22, cream)
        y += 54
    for x, yy, label, *opts in m.get('labels', []):
        field(x, yy)
        water = 'sea' in opts
        text(x, yy, label, 24, '#527d88' if water else ink, 'serif italic' if water else 'bold halo', 'middle')
    rect(1284, y, 476, 1, '#48636d')
    text(1284, y + 56, 'PLACES', 18, gold, 'bold')
    y += 112
    for n, spot in enumerate(m['spots'], 1):
        x, yy = spot['point']
        u, v = spot['label']
        field(x, yy)
        field(u, v)
        for legend in (False, True):
            add(
                f'<g role="button" tabindex="{0 if not legend else -1}" data-place="{n - 1}" aria-label="{esc(spot["title"])}"><title>{esc(spot["title"])}</title>'
            )
            if legend:
                rect(1276, y - 26, 490, 77, 'transparent')
                pin(1305, y, n)
                text(1344, y + 7, spot['title'], 23, cream, 'bold')
                text(1344, y + 39, spot['note'], 18, '#c5dade')
            else:
                add(f'<path d="M{x} {yy}L{u} {v}" stroke="{ink}" stroke-width="2.5"/>')
                pin(x, yy, n)
                text(
                    u + (9 if u >= x else -9),
                    v + 7,
                    spot['title'],
                    23,
                    ink,
                    'bold halo',
                    'start' if u >= x else 'end',
                )
            add('</g>')
        y += 102
    check(y < 1400, 'Legend too long. Split the plate or adjust the layout.')
    return '\n'.join(svg + ['</svg>'])


def build(source, out):
    data = json.loads(source.read_text(encoding='utf-8-sig'))
    pages, maps = data['pages'], data.get('maps', [])
    ids = [p['id'] for p in pages + maps]
    check(
        len(ids) == len(set(ids)) and all(re.fullmatch('[a-z][a-z0-9-]*', i) and i != 'home' for i in ids),
        'Duplicate, reserved or invalid ID',
    )
    check(data['start'] in [p['id'] for p in pages], 'Unknown opening page')
    check(data.get('cover', data['start']) in [p['id'] for p in pages], 'Unknown cover page')
    check(all(data.get(k) for k in ('title', 'lead', 'edition')), 'Missing title, lead or edition')
    check(all(p.get('title') and p.get('status') for p in pages), 'Missing page title or status')
    media = set()
    for p in pages + maps:
        check(not ({'svg', 'file'} & p.keys()), 'Reserved field')
        if p.get('image'):
            rel = p['image']
            file = (source.parent / rel).resolve()
            check(
                re.fullmatch(r'media/[A-Za-z0-9_.-]+\.(jpg|png|webp|jpeg)', rel)
                and source.parent in file.parents
                and file.is_file()
                and p.get('alt'),
                'Missing image or alt text: ' + rel,
            )
            media.add(rel)
        refs = p.get('links', []) + [q['to'] for q in p.get('spots', [])]
        check(all(k in ids for k in refs), 'Broken link in ' + p['id'])
    for p in pages:
        check(
            p['section'] and p['section'] != 'Atlas' and isinstance(p['body'], list) and p['body'],
            'Expected page section and paragraphs',
        )
    for i, m in enumerate(maps, 1):
        check(
            m.get('note') and m.get('spots') and all(q['to'] in [p['id'] for p in pages] for q in m['spots']),
            'Expected map note and places linked to pages',
        )
        m['svg'] = plate(data, m, i)
    base = Path(__file__).resolve().parent.parent
    template = base / 'assets' / 'reader.html'
    raw = json.dumps(data, ensure_ascii=False).replace('<', r'\u003c')
    page = template.read_text(encoding='utf-8-sig').replace('/*WORLD*/', raw)
    out.mkdir(parents=True, exist_ok=False)
    (out / 'index.html').write_text(page, encoding='utf8')
    for m in maps:
        (out / (m['id'] + '.svg')).write_text(m['svg'], encoding='utf8')
    for rel in media:
        (out / 'media').mkdir(exist_ok=True)
        shutil.copyfile(source.parent / rel, out / rel)
    shutil.copyfile(source, out / 'world.json')
    for src_path, rel_dst in (
        (Path(__file__).resolve(), Path('helpers/build.py')),
        (template, Path('assets/reader.html')),
    ):
        (out / rel_dst).parent.mkdir(exist_ok=True)
        shutil.copyfile(src_path, out / rel_dst)
    archive = out.parent / (out.name + '.zip')
    with zipfile.ZipFile(archive, 'x', zipfile.ZIP_DEFLATED) as z:
        for f in sorted(out.rglob('*')):
            if f.is_file():
                z.write(f, f.relative_to(out))
    with zipfile.ZipFile(archive) as z:
        check(z.testzip() is None, 'Broken archive')
    print(len(pages), 'pages,', len(maps), 'plates,', len(media), 'images:', archive)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    check(not Path(str(args.out.resolve()) + '.zip').exists(), 'Choose a new output name')
    build(args.source.resolve(), args.out.resolve())
