#!/usr/bin/env python3
"""曲ごとの静的ページ kyoku/<曲名>/index.html を、data/yokyoku/kyoku/ の曲データから作る。
詞章・通釈・梗概を最初から HTML に入れるので、検索エンジンが曲ごとに読める。
あわせて、トップページ（index.html）の曲の一覧と、sitemap.xml を書き換える。
ページは直接直さず、曲データを直して（build_kyoku.py）作り直す。build_index.py を動かすと、続けてこれも動く。
使い方: build_pages.py（引数なし。全曲を作り直し、index.json にない曲のページは除く）"""
import hashlib, html, json, re
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
YK = ROOT / 'data/yokyoku'
SITE = 'https://torunishijima.github.io/yokyoku-reader/'   # 公開先。住所が変わったら、ここと index.html を直す
ns = {}   # 旧字→新字の表は collate.py のものを使う
exec('\n'.join(l for l in (ROOT / 'scripts/collate.py').read_text(encoding='utf-8').split('\n') if l.startswith(('OLD', 'NEW'))), ns)
TR = str.maketrans(ns['OLD'], ns['NEW'])

def ver(name):
    """書式・スクリプトの住所に中身の印を付ける。中身が変わると住所も変わり、ブラウザに残った古いものが使われない"""
    return f'{name}?v={hashlib.sha256((ROOT / name).read_bytes()).hexdigest()[:8]}'

def esc(s): return html.escape(str(s), quote=True)
def ndl(k, page): return f"{k['ndl_url']}/1/{k['frame_base'] + page // 2}"
def ext(url, text): return f'<a href="{esc(url)}" target="_blank" rel="noopener">{text}</a>'

def role_key(r):
    """色分け用の役。区分は scripts/role_check.py と同じ"""
    if not r: return ''
    for pat, key in ((r'・', '同吟'), (r'ワキ[ヅツ]レ', 'ワキツレ'), (r'ワキ', 'ワキ'), (r'[ツヅ]レ|トモ', 'ツレ'), (r'[シジ]テ', 'シテ'),
                     (r'^地$', '地'), (r'^[前後]?子', '子方'), (r'狂言|アイ|オモ|アド|アト|[強强]力|太刀', 'アイ')):
        if re.search(pat, r): return key
    return 'その他'

def dirs(s): return re.sub(r'([(（〔][^)）〕]*[)）〕])', r'<span class="dir">\1</span>', esc(s))   # （ト書き）を小さく

def honbun(it, k):
    if it['type'] in ('note', 'heading'): return f'<p class="note">{esc(it["text"])}</p>'
    if it['type'] == 'ai':
        a, b = it['pages']
        link = ext(ndl(k, a), f'原本 {a}{f"–{b}" if b != a else ""}頁 ↗')
        name = '序' if it.get('label') == '序' else '間狂言'
        if not it.get('items'): return f'<p class="ai-head">{name}（このサイトには未収録。{link}）</p>'
        return f'<div class="ai"><p class="ai-head"><span>{name}</span>{link}</p>{"".join(honbun(x, k) for x in it["items"])}</div>'
    label = ' '.join(x for x in (it.get('role'), it.get('shodan')) if x)
    return (f'<p class="u" data-role="{esc(role_key(it.get("role") or it.get("role_cont")))}">'
            + (f'<span class="sp">{esc(label)}</span>' if label else '')
            + (f'<span class="dir">{esc(it["paren"])}</span>' if it.get('paren') else '') + dirs(it['text']) + '</p>')

def tsushaku(it):
    if it['type'] == 'speech': return f'<div class="t"><span class="sp">{esc(it["speaker"])}</span>「{esc(it["text"])}」</div>'
    if it['type'] == 'gloss': return f'<div class="t gloss">{esc(re.sub(r"^[(（]|[)）]$", "", it["text"]))}</div>'
    return f'<div class="t {esc(it["type"])}">{esc(it["text"])}</div>'

def info(k, ishou):
    i = k.get('info', {})
    rows = ''.join(f'<dt>{t}</dt><dd>{esc(i[t]).replace(chr(10), "<br>")}</dd>' for t in ('能柄', '人物', '所', '時', '流派') if i.get(t))
    if ishou: rows = f'<dt>別名</dt><dd>{esc(ishou)}</dd>' + rows   # 大観の解説【異稱】の文
    mark = '・原本と照合済み' if k['check'].get('summary') == '確認済み' else '・未検証'
    summ = f'<div class="summary"><h2>梗概（あらすじ）{mark}</h2><p>{esc(i["梗概"])}</p></div>' if i.get('梗概') else ''
    src = ext(ndl(k, k['start_page']), f'解説の原本 {k["start_page"]}頁 ↗')
    return f'<dl class="meta">{rows}</dl>\n{summ}\n<p class="meta-src">{src}</p>'

def dan(d, k):
    tsu = ''.join(map(tsushaku, d['tsushaku'])) or ('' if d.get('ai') else '<p class="note">（大観に通釈なし）</p>')
    no = d['no'] if d.get('no') is not None else 'ai'
    return (f'<section class="dan" id="dan{no}">\n<div class="dan-head"><h2>【{esc(d["label"])}】</h2>{ext(ndl(k, d["page"]), f"原本 {d['page']}頁 ↗")}</div>\n'
            f'<div class="cols">\n<div class="col-gen"><div class="col-label">本文</div>{"".join(honbun(i, k) for i in d["honbun"])}</div>\n'
            f'<div class="col-tsu"><div class="col-label">通釈（現代語訳）</div>{tsu}</div>\n</div>\n</section>')

BACK = '<a href="../../" class="back">← 曲の一覧に戻る</a>'
FOOT = re.search(r'<footer class="site">.*?</footer>', (ROOT / 'index.html').read_text(encoding='utf-8'), re.S)[0].replace('"#/', '"../../#/')

def song_url(t): return f'{SITE}kyoku/{quote(t)}/'

GROUPS = ('別曲', '脇能', '初番目', '二番目', '三番目', '四番目', '五番目')
def group(nougara):
    """関連する曲を選ぶための能柄。「三・四番目」は三番目、「四・五番目」は四番目、「祝言能(脇能)」は脇能に入れる"""
    t = re.sub(r'^([三四])・[四五]番目', r'\1番目', nougara).replace('祝言能(脇能)', '脇能')
    return next((g for g in GROUPS if t.startswith(g)), '')

def related(r, idx):
    """同じ能柄の曲へのリンク。目次でこの曲の次から順に 12 曲（終わりまで行ったら初めへ戻る）"""
    g = group(r['nougara']); same = [x for x in idx if g and group(x['nougara']) == g]
    i = next((n for n, x in enumerate(same) if x is r), 0)
    links = ''.join(f'<li><a href="../{quote(x["title"])}/">{esc(x["title"])}</a></li>' for x in (same[i + 1:] + same[:i])[:12])
    return f'<nav class="related"><h2>ほかの{g}の曲</h2><ul>{links}</ul></nav>' if links else ''

def ld(r, new, desc, url):
    """構造化データ（検索エンジン向け。画面には出ない）"""
    names = list(dict.fromkeys(x for x in (r['title'], r['yomi'], *r['alt']) if x and x != new))
    data = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'CreativeWork', 'name': new, 'alternateName': names, 'description': desc, 'genre': ['能', '謡曲'], 'inLanguage': 'ja', 'url': url,
         'isAccessibleForFree': True, 'license': 'https://creativecommons.org/licenses/by/4.0/deed.ja',
         'isBasedOn': {'@type': 'Book', 'name': f"謡曲大観 {r['volume']}", 'author': {'@type': 'Person', 'name': '佐成謙太郎'},
                       'publisher': {'@type': 'Organization', 'name': '明治書院'}}},
        {'@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': 1, 'name': '謡曲リーダー', 'item': SITE},
            {'@type': 'ListItem', 'position': 2, 'name': new, 'item': url}]}]}
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False).replace('<', '\\u003c') + '</script>'

def page(k, r, idx, ishou):
    t = k['title']; new = t.translate(TR); yomi = r['yomi']
    # 題は新字の曲名で始め、底本の字・読み・他流での曲名（「喜多流では〔小原御幸〕と書く」など）でも見つかるようにする
    ryu = [a.translate(TR) for a in re.findall(r'(?:流|金剛)では〔([^〕]+)〕', ishou) if a in r['alt']]
    names = '・'.join(dict.fromkeys(x for x in (t, yomi, *ryu) if x and x != new))
    title = f'能「{new}」{f"（{names}）" if names else ""}の詞章・現代語訳・あらすじ｜謡曲リーダー'
    alt = [a.translate(TR) for a in r['alt']]
    desc = (f'能「{new}」{f"（{yomi}）" if yomi else ""}のあらすじと、詞章（謡の本文）・通釈（現代語訳）の全文。段ごとに並べて読めます。'
            + (f'別名：{"、".join(alt[:3])}。' if alt else '') + (k.get('info', {}).get('梗概') or ''))
    desc = desc if len(desc) <= 120 else desc[:119] + '…'
    url = song_url(t)
    head = f'''<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="謡曲リーダー">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}ogp.png">
<meta name="twitter:card" content="summary_large_image">
{ld(r, new, desc, url)}'''
    return f'''<!doctype html>
<html lang="ja">
<!-- scripts/build_pages.py が作るページ。直接直さない -->
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{head}
<link rel="stylesheet" href="../../{ver('style.css')}">
</head>
<body>
<header class="site">
  <a href="../../" class="brand">謡曲リーダー</a>
  <nav class="menu"><a href="../../#/about">凡例</a></nav>
</header>
<main id="app">
{BACK}
<h1 class="kyoku">{esc(t)}{f'<small class="yomi">{esc(yomi)}</small>' if yomi else ''}</h1>
{info(k, ishou)}
<div class="toolbar"><div class="row"><div class="tabs" role="group" aria-label="表示">
<button data-view="both" aria-pressed="true">本文と通釈</button>
<button data-view="gen" aria-pressed="false">本文のみ</button>
<button data-view="tsu" aria-pressed="false">通釈のみ</button>
</div></div></div>
<div id="body" data-view="both">
{chr(10).join(dan(d, k) for d in k['dan'])}
</div>
<div class="source">
<p>本文と通釈は、佐成謙太郎『謡曲大観』{esc(k['volume'])}（明治書院 1930–31）{k['pages'][0]}–{k['pages'][1]}頁の印刷面を、OCR（NDLOCR-Lite）で文字に起こしたものです。
本文（謡の詞章）は、別の版と照らし合わせて食い違った箇所を原本の画像で確かめました。ト書き・通釈・曲情報・間狂言は OCR のまま（梗概は「照合済み」と示した曲だけ原本と照合）で、誤りが残っている可能性があります。
各段や曲情報の下の「原本」から{ext(k['ndl_url'], '国立国会図書館デジタルコレクション')}の画像で確かめられます。話者の色分けは役名からの推定です。</p>
<p><a href="../../#/about">凡例</a></p>
</div>
{related(r, idx)}
{BACK}
</main>
{FOOT}
<script src="../../{ver('kyoku.js')}"></script>
</body>
</html>
'''

def main():
    idx = json.loads((YK / 'index.json').read_text(encoding='utf-8'))
    ishou = {x['title']: x.get('ishou', '') for x in json.loads((YK / 'taikan_toc.json').read_text(encoding='utf-8'))}
    for r in idx:
        k = json.loads((YK / 'kyoku' / f"{r['title']}.json").read_text(encoding='utf-8'))
        out = ROOT / 'kyoku' / r['title'] / 'index.html'
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(page(k, r, idx, ishou[r['title']]), encoding='utf-8')
    titles = {r['title'] for r in idx}
    for f in (ROOT / 'kyoku').glob('*/index.html'):   # 一覧から外れた曲のページ
        if f.parent.name not in titles: f.unlink(); f.parent.rmdir()
    # トップページの一覧（app.js が検索のできる一覧に差し替えるまでの中身。検索エンジンはここから曲ページへ進む）
    items = '\n'.join(f'<li><a href="kyoku/{quote(r["title"])}/"><div class="kyoku-title">{esc(r["title"])}</div>'
                      f'<div class="kyoku-meta">{esc("・".join(x for x in (r["nougara"], r["toki"]) if x) or r["volume"])}</div></a></li>' for r in idx)
    top = ROOT / 'index.html'
    s, n = re.subn(r'(<!-- 曲の一覧.*?-->\n).*?(<!-- /曲の一覧 -->)', lambda m: f'{m[1]}<ul class="list">\n{items}\n</ul>\n{m[2]}', top.read_text(encoding='utf-8'), flags=re.S)
    assert n == 1, 'index.html に一覧の印がない'
    for name in ('style.css', 'app.js'):
        s, n = re.subn(rf'"{re.escape(name)}(\?v=\w+)?"', f'"{ver(name)}"', s)
        assert n == 1, f'index.html に {name} がない'
    top.write_text(s, encoding='utf-8')
    urls = [SITE] + [song_url(r['title']) for r in idx]
    (ROOT / 'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                      + ''.join(f'<url><loc>{u}</loc></url>\n' for u in urls) + '</urlset>\n', encoding='utf-8')
    print(f'kyoku/: {len(idx)}曲のページ、index.html の一覧、sitemap.xml を作った')

if __name__ == '__main__':
    main()
