#!/usr/bin/env python3
"""曲ごとの静的ページ kyoku/<曲名>/index.html を、data/yokyoku/kyoku/ の曲データから作る。
詞章・通釈・梗概を最初から HTML に入れるので、検索エンジンが曲ごとに読める。表示の形は app.js の renderKyoku と同じ。
ページは直接直さず、曲データを直して（build_kyoku.py）作り直す。
使い方: build_pages.py [--site https://…/] [曲名 ...]（曲名を省くと index.json の全曲。
  --site は公開先の URL。付けると canonical と og:url を入れる）"""
import html, json, re, sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
YK = ROOT / 'data/yokyoku'
ns = {}   # 旧字→新字の表は collate.py のものを使う
exec('\n'.join(l for l in (ROOT / 'scripts/collate.py').read_text(encoding='utf-8').split('\n') if l.startswith(('OLD', 'NEW'))), ns)
TR = str.maketrans(ns['OLD'], ns['NEW'])

def esc(s): return html.escape(str(s), quote=True)
def ndl(k, page): return f"{k['ndl_url']}/1/{k['frame_base'] + page // 2}"
def ext(url, text): return f'<a href="{esc(url)}" target="_blank" rel="noopener">{text}</a>'

def role_key(r):
    """色分け用の役（app.js の roleKey と同じ）"""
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

def info(k):
    i = k.get('info', {})
    rows = ''.join(f'<dt>{t}</dt><dd>{esc(i[t]).replace(chr(10), "<br>")}</dd>' for t in ('能柄', '人物', '所', '時', '流派') if i.get(t))
    mark = '（原本と照合済み）' if k['check'].get('summary') == '確認済み' else '（未検証）'
    summ = f'<div class="summary"><h2>梗概{mark}</h2><p>{esc(i["梗概"])}</p></div>' if i.get('梗概') else ''
    src = ext(ndl(k, k['start_page']), f'解説の原本 {k["start_page"]}頁 ↗')
    return f'<dl class="meta">{rows}</dl>\n{summ}\n<p class="meta-src">{src}</p>'

def dan(d, k):
    tsu = ''.join(map(tsushaku, d['tsushaku'])) or ('' if d.get('ai') else '<p class="note">（大観に通釈なし）</p>')
    no = d['no'] if d.get('no') is not None else 'ai'
    return (f'<section class="dan" id="dan{no}">\n<div class="dan-head"><h2>【{esc(d["label"])}】</h2>{ext(ndl(k, d["page"]), f"原本 {d['page']}頁 ↗")}</div>\n'
            f'<div class="cols">\n<div class="col-gen"><div class="col-label">本文</div>{"".join(honbun(i, k) for i in d["honbun"])}</div>\n'
            f'<div class="col-tsu"><div class="col-label">通釈</div>{tsu}</div>\n</div>\n</section>')

BACK = '<a href="../../" class="back">← 曲の一覧に戻る</a>'
FOOT = re.search(r'<footer class="site">.*?</footer>', (ROOT / 'index.html').read_text(encoding='utf-8'), re.S)[0].replace('"#/', '"../../#/')

def page(k, yomi, site):
    t = k['title']; new = t.translate(TR)
    names = '・'.join(x for x in (new if new != t else '', yomi) if x)   # 新字と読みでも見つかるように
    title = f'{t}{f"（{names}）" if names else ""} 謡曲の詞章と現代語訳｜謡曲リーダー'
    desc = f'能「{new}」{f"（{yomi}）" if yomi else ""}の詞章（謡の本文）と通釈（現代語訳）を、段ごとに並べて読めます。' + (k.get('info', {}).get('梗概') or '')
    desc = desc if len(desc) <= 120 else desc[:119] + '…'
    url = f'{site}kyoku/{quote(t)}/' if site else ''
    head = '\n'.join(x for x in (
        f'<title>{esc(title)}</title>', f'<meta name="description" content="{esc(desc)}">',
        f'<link rel="canonical" href="{url}">' if url else '',
        '<meta property="og:type" content="article">', '<meta property="og:site_name" content="謡曲リーダー">',
        f'<meta property="og:title" content="{esc(title)}">', f'<meta property="og:description" content="{esc(desc)}">',
        f'<meta property="og:url" content="{url}">' if url else '', '<meta name="twitter:card" content="summary">') if x)
    return f'''<!doctype html>
<html lang="ja">
<!-- scripts/build_pages.py が作るページ。直接直さない -->
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{head}
<link rel="stylesheet" href="../../style.css">
</head>
<body>
<header class="site">
  <a href="../../" class="brand">謡曲リーダー</a>
  <nav class="menu"><a href="../../#/about">凡例</a></nav>
</header>
<main id="app">
{BACK}
<h1 class="kyoku">{esc(t)}{f'<span class="yomi">{esc(yomi)}</span>' if yomi else ''}</h1>
{info(k)}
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
{BACK}
</main>
{FOOT}
<script src="../../kyoku.js"></script>
</body>
</html>
'''

if __name__ == '__main__':
    args = sys.argv[1:]; site = ''
    if args[:1] == ['--site']: site = args[1].rstrip('/') + '/'; args = args[2:]
    idx = {r['title']: r['yomi'] for r in json.loads((YK / 'index.json').read_text(encoding='utf-8'))}
    for t in args or idx:
        k = json.loads((YK / 'kyoku' / f'{t}.json').read_text(encoding='utf-8'))
        out = ROOT / 'kyoku' / t / 'index.html'
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(page(k, idx[t], site), encoding='utf-8')
    print(f'kyoku/: {len(args or idx)}曲のページを作った')
