"""Render the editable multi-item preview and player."""
from html import escape
import json
import math
import re

import move
import render

colors={'bed':'#d1dbcb','wardrobe':'#d2ae78','nightstand':'#e4c89c','chair':'#d3ac7b','sofa':'#bbc8b5'}


def rect(x,y,w,h,fill,stroke='#796b54',r=.018):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width=".013"/>'


def piece(stage):
    k=stage['kind'];w,h=stage['width'],stage['depth']
    x,y=-w/2,-h/2
    body=rect(x,y,w,h,colors.get(k,"#d8cdb9"),r=.035)
    if k=='bed':
        body+=rect(x+.035,y+.04,w-.07,.57,'#f5f0e6')
        for px in (x+.095,.055):
            body+=rect(px,y+.10,w/2-.145,.315,'#fffaf1',r=.065)
        body+=rect(x+.035,y+.53,w-.07,h-.57,'url(#linen)',r=.035)
        body+=rect(x+.035,y+h-.41,w-.07,.28,'#aabda7')
    if k=='wardrobe':
        body+=rect(x+.035,y+.035,w/2-.038,h-.07,'url(#bamboo)')+rect(.03,y+.035,w/2-.066,h-.07,'#e9d2ad')
        body+=rect(x+.025,y+h-.045,w-.05,.024,'#846641')
    if k=='nightstand':
        body+=rect(x+.032,y+.035,w-.064,h-.07,'url(#bamboo)')+rect(-.055,y+h-.05,.11,.018,'#77664b')
    if k=='chair':
        body=rect(x+.03,y+.03,w-.06,h-.055,'#bb8c5e',r=.13)+rect(x+.055,y+.11,w-.11,h-.16,'#e6c8a0',r=.095)
        body+=f'<path d="M{x+.025} {y+.17} Q0 {y-.07} {-x-.025} {y+.17}" fill="none" stroke="#977149" stroke-width=".055" stroke-linecap="round"/>'
    if k=='sofa':
        for px in (x+.105,.015):
            body+=rect(px,y+.145,w/2-.125,h-.245,'#ced7c6',r=.08)
        for px in (x+.025,-x-.102):
            body+=rect(px,y+.12,.08,h-.15,'#a5b59f',r=.035)
        body+=rect(x+.065,y+.03,w-.13,.14,'#9daf97',r=.055)
    return body


defs='''<defs>
<pattern id="bamboo" width=".036" height=".2" patternUnits="userSpaceOnUse"><rect width=".036" height=".2" fill="#dec294"/><path d="M.004 0v.2" stroke="#ba9664" stroke-width=".005"/></pattern>
<pattern id="linen" width=".06" height=".06" patternUnits="userSpaceOnUse"><rect width=".06" height=".06" fill="#c7d5c2"/><path d="M0 .006h.06 M.006 0v.06" stroke="#d3dfce" stroke-width=".009"/></pattern>
<pattern id="boards" width="1.28" height=".22" patternUnits="userSpaceOnUse"><rect width="1.28" height=".22" fill="#f4eee3"/><path d="M0 .001h1.28 M.78 0v.11 M.21 .11v.11 M0 .11h1.28" stroke="#e7dfd2" stroke-width=".006"/></pattern>
</defs>'''

styles='''
:root{--ink:#273c37;--teal:#356b58;--muted:#5a685f;--page:#f7f6f1;--border:#d4d8cf;background:var(--page);color:var(--ink);font-family:"Microsoft YaHei",system-ui,sans-serif}
h1{letter-spacing:-.045em}h2{letter-spacing:-.025em}a{color:#325e50} main{max-width:1240px;margin:auto}
.solid-wall{fill:#394741}.wall{stroke:#394741;stroke-width:2;vector-effect:non-scaling-stroke}
.roomname{text-anchor:middle;fill:#849088;font-size:.154px;dominant-baseline:central}
.zoomed .interior-scene{clip-path:url(#room-cut)}.nearby{display:none}.zoomed .nearby{display:block}
.measure path{stroke:#487561;stroke-width:.012;fill:none}.measure text{font:600 .11px system-ui;fill:#305d48;paint-order:stroke;stroke:#f6f1e7;stroke-width:.032}
.hero-plan{display:block;width:100%;height:auto;max-height:480px;background:#fcfaf5}
.spread{display:grid;grid-template-columns:minmax(0,1.75fr) minmax(245px,1fr);border:1px solid var(--border);border-radius:14px;overflow:hidden;background:#fff}
.editorial{padding:22px 26px;align-self:center}.editorial h3{font-size:23px;margin:0 0 12px}.editorial p{font-size:14px;line-height:1.75;margin:8px 0}
.linkbtn,.viewbtn{display:inline-block;text-decoration:none;background:#315d4b;color:white;border:0;border-radius:6px;padding:8px 14px;font:inherit;font-size:14px;cursor:pointer}
.viewbtn{background:#f3f4ef;color:#344b40}.viewbtn[aria-pressed="true"]{background:#d9e5d8}
.headrow{display:flex;justify-content:space-between;gap:15px;align-items:center;margin-bottom:14px}.headrow h1{margin:0 0 6px}
.tech{font-size:13px;line-height:1.65;color:var(--muted)}.quick{display:flex;gap:8px;flex-wrap:wrap}
.source-line{margin:6px 0 3px 0;font-size:13px}.source-line a{margin-right:14px}.source-line a:hover{text-decoration-thickness:2px}
@media(max-width:780px){.spread{grid-template-columns:1fr}.editorial{padding:15px 18px}.headrow{align-items:flex-start;flex-direction:column}.roomname{font-size:.17px}}
'''
def points(coords):
    return ' '.join(f'{x:.5f},{y:.5f}' for x, y in coords)


def write_pages(case, assets, layout, plan, floor, areas, catalogue):
    stages = plan['stages']
    names = render.names(floor)
    focus = layout['focus_room']
    focus_name = escape(names[focus])
    ids = {d for stage in stages for d in stage['doors']}
    focus_shape = areas[focus]
    minx, miny, maxx, maxy = focus_shape.bounds
    zoom = f'{minx-.35} {miny-.35} {maxx-minx+.7} {maxy-miny+.7}'
    ext = ' '.join(map(str, render.extent(floor, [p[:2] for s in stages for p in s['frames']])))
    clip = focus_shape.buffer(.13, join_style=2)
    definitions = defs.replace('</defs>', f'<clipPath id="room-cut"><polygon points="{points(clip.exterior.coords)}"/></clipPath></defs>')
    drawing = ''.join(f'<polygon points="{points(room.exterior.coords)}" fill="{("url(#boards)" if key==focus else "#f3f3ed")}"/>'
                      for key, room in areas.items())
    drawing += render.wall_markup(floor)
    drawing += ''.join(render.polygon(o['polygon'], 'obstacle') for o in floor.get('obstacles', []))
    for door in floor['doors']:
        a, b = door.get('clear_start', door['opening_start']), door.get('clear_end', door['opening_end'])
        color = '#438372' if door['id'] in ids else '#b2b7b1'
        drawing += f'<polyline points="{points([a,b])}" stroke="{color}" stroke-width=".026" stroke-dasharray=".06 .05"/>'
    for window in layout.get('windows', []):
        drawing += f'<polyline points="{points([window["start"],window["end"]])}" stroke="#b8ced0" stroke-width="{window["thickness_m"]}"/>'
    for area in floor.get('areas', []):
        if area['id'] != focus:
            x, y = area['point']
            drawing += f'<text x="{x}" y="{y}" class="roomname">{escape(area["name"])}</text>'

    measurements, marks = [], ''
    for dim in plan['dimensions']:
        a, b = dim['start'], dim['end']
        label = f'{math.dist(a,b):.2f} m'
        measurements.append(dim['label']+' '+label)
        x, y = (a[0]+b[0])/2, (a[1]+b[1])/2
        vertical = abs(b[1]-a[1]) > abs(b[0]-a[0])
        anchor = 'start' if vertical else 'middle'
        marks += (f'<g class="measure"><path d="M{a[0]} {a[1]} L{b[0]} {b[1]}"/>'
                  f'<text x="{x+(.08 if vertical else 0)}" y="{y-.06}" text-anchor="{anchor}">{label}</text></g>')

    icons = {s['id']:piece(s) for s in stages}
    finished = ''
    animated = []
    for s in stages:
        x, y, angle = s['position']
        icon = icons[s['id']]
        finished += f'<g transform="translate({x} {y}) rotate({angle})"><title>{escape(s["name"])}</title>{icon}</g>'
        elapsed, frames = 0, []
        for index, pose in enumerate(s['frames']):
            if index:
                old = s['frames'][index-1]
                elapsed += max(.36, math.dist(old[:2], pose[:2])/.98 + abs(old[2]-pose[2])/95)
            frames.append([*pose, round(elapsed, 4)])
        carry_icon = ''
        if s['form'] == 'product' and s['pose']['axis'] == 'height':
            carry_icon = f'<g transform="rotate({angle-s["frames"][-1][2]})">{icon}</g>'
        animated.append(dict(s, frames=frames, seconds=round(elapsed+1.55,4), drawing=icon,
                             carry_drawing=carry_icon, room_label=names[s['room']]))

    def diagram(bounds, detail=False):
        group = f'<g class="interior-scene">{drawing}{finished}</g>'
        return (f'<svg class="hero-plan {"zoomed" if detail else ""}" viewBox="{bounds}" role="img" '
                f'aria-label="家具最终布置">{definitions}{group}{marks if detail else ""}</svg>')

    title = escape(layout['title'])
    counts = dict.fromkeys((s['room'] for s in stages), 0)
    for s in stages:
        counts[s['room']] += 1
    summary = '，'.join(f'{names[key]} {n} 件' for key,n in counts.items())
    summary = f'{len(catalogue)} 款家具 · {summary}'
    notes = ' '.join(plan['assumptions'])
    detail = f'可用地面约 {plan["focus_area_m2"]:.2f} m²，家具占地约 {plan["focus_furniture_m2"]:.2f} m²。'
    if 'walking' in layout:
        detail += f'图上 {layout["walking"]["width_m"]:.2f} m 净宽的通道连接入口与指定使用点。'
    measure_text = '　'.join(measurements)
    overview = dict(summary=summary, design=layout['design'], detail=detail, measurements=measure_text)
    def script_json(value):
        return json.dumps(value, ensure_ascii=False).replace('<', r'\u003c')

    css = (assets/'animation.html').read_text(encoding='utf8').split('<style>',1)[1].split('</style>',1)[0]
    subs = dict(CSS=css+styles, DEFS=definitions, FLOOR=drawing, DIMS=marks, DATA=script_json(animated),
                EXT=ext, ZOOM=zoom, NOTES=escape(notes), TITLE=title, SUMMARY=escape(summary), FOCUS=focus_name,
                OVERVIEW=script_json(overview))
    template = (case/'player.template').read_text(encoding='utf8')
    animation = re.sub(r'@@(\w+)@@', lambda m:subs[m[1]], template)
    (case/'move.html').write_text(animation, encoding='utf8')

    cards = []
    for (spec, sku), item in catalogue.items():
        selected = [s for s in stages if (s['spec'],s['sku']) == (spec,sku)]
        source = item['source']
        links = [(spec,'规格 JSON'), (source.get('file'), '来源文件'), (source.get('url'),'商品页'),
                 (source.get('assembly_file'),'安装说明')]
        refs = '　'.join(f'<a href="{escape(url)}">{text}</a>' for url,text in links if url)
        actual = []
        for s in selected:
            pose = s['pose']
            form = '包装' if s['form']=='package' else '成品'
            actual.append(f'{escape(s["name"])} · {form}{move.AXES[pose["axis"]]}轴朝上，'
                          f'占地 {pose["length"]:.2f} × {pose["width"]:.2f} m，高 {pose["vertical_height"]:.2f} m')
        card = render.furniture_card(item, {'status':'已验证搬运姿态'})
        cards.append(card.replace('</strong></div>', '</strong><p>'+'<br>'.join(actual)+'</p></div>')
                     .replace('</h3>', f'</h3><div class="source-line">{refs}</div>', 1))
    _, rows = render.floor_markup(floor)
    preview = (assets/'preview.html').read_text(encoding='utf8').replace('</style>',styles+'</style>')
    header = (f'<header class="headrow"><div><h1>{title} · 家具摆放方案</h1><p>{escape(summary)}</p></div>'
              '<a class="linkbtn" href="move.html">播放摆放动画 →</a></header>')
    design = (f'<section><h2>{focus_name}最终布置</h2><div class="spread">{diagram(zoom,True)}'
              f'<div class="editorial"><h3>{escape(layout["design_title"])}</h3><p>{escape(layout["design"])}</p>'
              f'<p><b>{escape(measure_text)}</b></p><p>{escape(detail)}</p></div></div></section>')
    preview = re.sub(r'<header>.*?</header>', lambda _:header+design, preview, count=1, flags=re.S)
    preview = re.sub(r'<ul class="legend".*?</ul>', '<ul class="legend"><li>深色实线　墙体</li><li>绿色虚线　本次通行门洞</li><li>灰色虚线　其他开口</li></ul>', preview, count=1, flags=re.S)
    fields = dict(DRAWING=diagram(ext), ROWS=rows, NOTES=escape(notes), RECOMMENDATION='', ITEMS=''.join(cards))
    preview = re.sub(r'@@(\w+)@@', lambda m:fields[m[1]], preview)
    (case/'preview.html').write_text(preview.replace('户型与家具预览',title+' · 家具摆放方案'), encoding='utf8')
