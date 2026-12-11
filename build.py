#!/usr/bin/env python3
"""Build the EmbodiedSmith Lab site. Four entries in the nav: Home, Envs, World, Evaluation (coming, no page yet).

  index.html            Home, from home.html: its sections and the particle section (engine.js), under a cover that
                        is the world as a turntable (the marked parts of world.html + scenery.js, walking switched off).
  world/index.html      World: the same scene as a walk-in page, from world.html + scenery.js.
  esenv-2k/index.html   Envs: the ESEnv-2k page, from env.html: a cover of scene videos (media/), the sections, the
                        particle figures of the embodiments (figures.js), the 3D room stages (viewer.js).

shared.css is inlined into the Home and Envs pages; the World page carries its own short stylesheet.
three.js r170 is in vendor/three/ and reached through an import map, so the pages need no CDN.

  python3 build.py        then serve this folder, e.g.  python3 -m http.server 8000
"""
import re, pathlib

SITE = pathlib.Path(__file__).resolve().parent
FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">\n'
         '<link href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600&display=swap" rel="stylesheet">\n'
         '<link rel="icon" href="data:,">')

LANG_INIT = ("<script>{ let l = new URLSearchParams(location.search).get('lang'); "
             "try { if (l === 'zh' || l === 'en') localStorage.setItem('es-lang', l); else l = localStorage.getItem('es-lang'); } catch (e) {} "
             "if (l !== 'zh' && l !== 'en') l = 'en'; "
             "document.documentElement.dataset.lang = l; document.documentElement.lang = l === 'zh' ? 'zh-CN' : 'en'; }</script>")
LANG_TOGGLE = ("<script>{ const root = document.documentElement; "
               "document.querySelectorAll('.lang').forEach((b) => b.addEventListener('click', () => { "
               "const l = root.dataset.lang === 'zh' ? 'en' : 'zh'; root.dataset.lang = l; root.lang = l === 'zh' ? 'zh-CN' : 'en'; "
               "try { localStorage.setItem('es-lang', l); } catch (e) {} })); }</script>")

def importmap(root):
    """three.js from vendor/three/; root is the path from the page back to this folder ('./' or '../'; an import
    map address has to start with one of those or be a full URL)."""
    return ('<script type="importmap">\n{ "imports": {\n'
            f'  "three": "{root}vendor/three/three.module.js",\n'
            f'  "three/addons/": "{root}vendor/three/addons/"\n}} }}\n</script>')

def viewer(page):
    """Inline viewer.js (the room stage) where the page asks for it."""
    return sub1(page, '/*VIEWER*/', (SITE / 'viewer.js').read_text(), 'viewer')

# Light / dark is site-wide: stored under 'es-theme', mirrored on <html data-theme> and the class 'light'
# (every change fires an 'es-theme' event on document; a page may take over switching by defining window.esSetTheme).
THEME_INIT = ("<script>{ const r = document.documentElement; let t = new URLSearchParams(location.search).get('theme'); "
              "try { t = t || localStorage.getItem('es-theme'); } catch (e) {} "
              "if (t !== 'light' && t !== 'dark') t = r.dataset.theme; "
              "if (t !== 'light' && t !== 'dark') t = matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'; "
              "r.dataset.theme = t; r.classList.toggle('light', t === 'light'); }</script>")
THEME_TOGGLE = ("<script>{ const r = document.documentElement; "
                "const apply = (t) => { r.dataset.theme = t; r.classList.toggle('light', t === 'light'); }; "
                "const set = (t) => { if (window.esSetTheme) { window.esSetTheme(t); return; } apply(t); "
                "try { localStorage.setItem('es-theme', t); } catch (e) {} document.dispatchEvent(new CustomEvent('es-theme', { detail: t })); }; "
                "document.querySelectorAll('.themebtn').forEach((b) => b.addEventListener('click', () => set(r.dataset.theme === 'dark' ? 'light' : 'dark'))); "
                "addEventListener('storage', (e) => { if (e.key === 'es-theme' && (e.newValue === 'light' || e.newValue === 'dark') && !window.esSetTheme) "
                "{ apply(e.newValue); document.dispatchEvent(new CustomEvent('es-theme', { detail: e.newValue })); } }); }</script>")
THEME_BTN = ('<button class="themebtn" type="button" aria-label="Switch between light and dark / 切换浅色与深色" title="Light / dark">'
             '<svg class="sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">'
             '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>'
             '<svg class="moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
             '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z"/></svg></button>')
LANG_INIT += THEME_INIT
LANG_TOGGLE += THEME_TOGGLE

def i18n(s):
    """[[中文||English]] -> a pair of language spans (see shared.css)."""
    return re.sub(r'\[\[(.+?)\|\|(.+?)\]\]', r'<span class="zh">\1</span><span class="en">\2</span>', s, flags=re.S)

def part(src, name):
    m = re.search(rf'<!--{name}-->\n(.*?)<!--/{name}-->', src, re.S)
    assert m, name
    return m.group(1)

def sub1(s, old, new, label):
    n = s.count(old)
    assert n == 1, f'{label}: expected 1 match, found {n}'
    return s.replace(old, new)

def fill(s, **kw):
    for k, v in kw.items():
        s = s.replace('{{' + k + '}}', v)
    assert '{{' not in s, re.search(r'\{\{.*?\}\}', s).group(0)
    return s

shared = (SITE / 'shared.css').read_text()

PAPER = 'https://arxiv.org/abs/2610.07969'
ES_ROOMS = (('es01', '厨房与餐厅', 'Kitchen & Dining'), ('es02', '酒店客房', 'Hotel Room'), ('es03', '客厅与书房', 'Living Room & Study'), ('es04', '洗衣房', 'Laundry Room'), ('es05', '会议室', 'Meeting Room'), ('es06', '食堂', 'Cafeteria'), ('es07', '零售店', 'Retail Store'), ('es08', '工厂车间', 'Factory Floor'), ('es09', '教室', 'Classroom'), ('es10', '游戏室', 'Game Room'), ('es12', '餐厅', 'Dining Room'), ('es13', '茶水间', 'Tea Room & Pantry'), ('es14', '洗衣与布草间', 'Laundry & Linen Room'), ('es15', '书房', 'Study Room'), ('es16', '维修车间', 'Repair Workshop'), ('es17', '家居室内', 'Home Interior'), ('es18', '零售市场', 'Retail Market'), ('es19', '图书馆与办公室', 'Library & Office'), ('es20', '咖啡馆', 'Cafe'), ('es21', '餐馆', 'Restaurant'))

def nav(cur, home_url, env_url, world_url):
    """The capsule nav, the same on every page: Home, Envs, World, Evaluation (coming), then theme and language."""
    def a(key, url, zh, en):
        here = ' aria-current="page"' if key == cur else ''
        return f'  <a class="opt" href="{"#" if key == cur else url}"{here}>[[{zh}||{en}]]</a>\n'
    return i18n('<nav class="top" id="nav" aria-label="Site">\n'
                f'  <a class="name" href="{"#" if cur == "home" else home_url}">EmbodiedSmith Lab</a>\n'
                + a('home', home_url, '首页', 'Home') + a('env', env_url, '环境', 'Envs') + a('world', world_url, '世界', 'World')
                + '  <span class="opt later">[[评测||Evaluation]]<sup>[[即将发布||soon]]</sup></span>\n'
                f'  {THEME_BTN}\n'
                '  <button class="lang" type="button" aria-label="Switch language / 切换语言">[[EN||中文]]</button>\n</nav>')

def world_src():
    src = re.sub(r'^<!--.*?-->\n', '', (SITE / 'world.html').read_text(), count=1, flags=re.S)
    return sub1(src, '/*SCENERY*/', (SITE / 'scenery.js').read_text(), 'scenery')

def world(home_url, env_url, world_url, rooms):
    """The walk-in page: world.html as it stands."""
    title = '[[世界||World]]'
    lead = '[[数据集里的环境围着一块空地。拖动环顾，滚轮靠近，点一个房间就走到它门口，再往里走。||Environments from the dataset stand around a small plaza. Drag to look around, scroll to come closer, click a room to walk up to it and on inside.]]'
    return fill(world_src(), PAGE='world', NAV=nav('world', home_url, env_url, world_url), TITLE=i18n(title), LEAD=i18n(lead), CTA='',
                ROOMS=rooms, WORLD='', LANG_INIT=LANG_INIT, LANG_TOGGLE=LANG_TOGGLE)

def room_buttons(first=None, plans=False):
    """Scene buttons for a 3D viewer bar; `first` starts pressed (default: the first scene). plans: only scenes with a
    floor plan in img/plans (tools/make_plans.py)."""
    have = [r for r in ES_ROOMS if (SITE / 'rooms' / f'{r[0]}_lo.glb').exists()                 # only the scenes that are baked
            and (not plans or (SITE / 'img' / 'plans' / f'{r[0]}.svg').exists())]
    first = first or have[0][0]
    return i18n(''.join(f'<button type="button" data-room="{i}" aria-pressed="{str(i == first).lower()}">[[{zh}||{en}]]</button>' for i, zh, en in have))

def home(home_url, env_url, world_url, img, rooms):
    """The home page: home.html's sections under a cover made of the world's parts (a turntable; see COVER in world.html)."""
    w, h = world_src(), i18n((SITE / 'home.html').read_text())
    title = '[[为机器人学习<br>生成仿真世界||Simulated worlds<br>for robot learning]]'
    lead = '[[环境、轨迹、评测，出自同一套引擎，并在仿真中逐一验证。||Environments, trajectories and evaluation from one engine, each verified in simulation.]]'
    cta = (f'  <div class="cta"><a class="btn" href="{env_url}">[[查看 ESEnv-2k||Explore ESEnv-2k]] →</a>'
           f'<a class="more" href="{world_url}">[[走进这个世界||Walk into this world]] →</a></div>\n')
    page = (part(w, 'WORLD_CSS') + '<style>\n' + shared + part(h, 'HOME_CSS') + '</style>\n{{LANG_INIT}}\n{{NAV}}\n'
            '<header class="cover" id="top">\n' + part(w, 'WORLD_STAGE') + part(w, 'WORLD_PANEL') + '</header>\n'
            + part(h, 'HOME_BODY') + part(w, 'WORLD_SCRIPT'))
    page = sub1(page, '/*ENGINE*/', (SITE / 'engine.js').read_text(), 'engine')
    return viewer(fill(page, PAGE='home', NAV=nav('home', home_url, env_url, world_url), TITLE=i18n(title), LEAD=i18n(lead), CTA=i18n(cta),
                       ROOMS=rooms, WORLD=world_url, ENV=env_url, IMG=img, ROOM_BUTTONS=room_buttons(), LANG_INIT=LANG_INIT, LANG_TOGGLE=LANG_TOGGLE))

# The text each environment was generated from, per es id: (zh, en). Empty until the generation prompts are supplied;
# the examples card then shows only the facts read off the floor plans.
PROMPTS = {}

def room_facts():
    """{es id: {zh, en, size, prompt}} for the examples card: size and task-object count from img/plans' header lines."""
    import json
    out = {}
    for i, zh, en in ES_ROOMS:
        f = SITE / 'img' / 'plans' / f'{i}.svg'
        if not f.exists():
            continue
        t = f.read_text(encoding='utf-8')
        size = {k: re.search(rf'<text class="lbl sub {k}" x="558.0"[^>]*>([^<]*)', t).group(1) for k in ('zh', 'en')}
        out[i] = {'zh': zh, 'en': en, 'size': size, 'prompt': PROMPTS.get(i)}
    return json.dumps(out, ensure_ascii=False)

def env_body(home_url, img, rooms, world_url, media):
    src = re.sub(r'^<!--.*?-->\n', '', (SITE / 'env.html').read_text(), count=1, flags=re.S)
    src = i18n(src)
    src = sub1(src, '/*SHARED*/\n', shared, 'shared css')
    src = sub1(src, '/*FIGURES*/', (SITE / 'figures.js').read_text(), 'figures')
    return viewer(fill(src, HOME=home_url, IMG=img, ROOMS=rooms, MEDIA=media, NAV=nav('env', home_url, '#', world_url), ROOM_BUTTONS=room_buttons(), ROOM_FACTS=room_facts(), PLAN_BUTTONS=room_buttons('es05', plans=True), PLAN05=(SITE / 'img' / 'plans' / 'es05.svg').read_text(encoding='utf-8'),
                       LANG_INIT=LANG_INIT, LANG_TOGGLE=LANG_TOGGLE))

SITE_URL = 'https://embodiedsmith.github.io/'
DESCRIPTION = ('ESEnv-2k: 2,000 room-level simulated environments for robot learning, generated from text by EmbodiedSmith '
               'and verified in Isaac Sim.')

def doc(title, body, root='./', path=''):
    """path: the page's address under SITE_URL, for the canonical link and the link-preview tags."""
    url = SITE_URL + path
    meta = (f'<meta name="description" content="{DESCRIPTION}">\n<link rel="canonical" href="{url}">\n'
            f'<meta property="og:type" content="website">\n<meta property="og:url" content="{url}">\n'
            f'<meta property="og:title" content="{title}">\n<meta property="og:description" content="{DESCRIPTION}">\n'
            f'<meta property="og:image" content="{SITE_URL}media/s01.jpg">\n<meta name="twitter:card" content="summary_large_image">\n')
    return ('<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
            f'<title>{title}</title>\n{meta}{FONTS}\n{importmap(root)}\n</head>\n<body>\n' + body + '</body>\n</html>\n')

(SITE / 'index.html').write_text(doc('EmbodiedSmith Lab', home('#', 'esenv-2k/', 'world/', 'img/', 'rooms/')))
for d in ('esenv-2k', 'world'):
    (SITE / d).mkdir(exist_ok=True)
(SITE / 'esenv-2k' / 'index.html').write_text(doc('ESEnv-2k: Scaling Room-level Simulated Environment for Robot-Use Agent and Frontier Model via Text-to-simulation', env_body('../', '../img/', '../rooms/', '../world/', '../media/'), '../', 'esenv-2k/'))
(SITE / 'world' / 'index.html').write_text(doc('World · EmbodiedSmith Lab', world('../', '../esenv-2k/', '#', '../rooms/'), '../', 'world/'))
print('wrote', SITE / 'index.html', SITE / 'esenv-2k' / 'index.html', SITE / 'world' / 'index.html')
