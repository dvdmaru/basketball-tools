#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gen-tw-standings.py — 台灣職籃戰績頁（public-basketball/tw/）v2。

Claude Design 元件落地：page-hero＋TPBL/PLG CSS-only tabs（v2 .std 表：斑馬紋＋
seed 晶片＋手機釘欄；晉級門檻未經查核，不畫分帶）＋每聯盟 champ-band＋details FAQ。
吃 leagues/tw-hoops-<date>.json（fetch-tw-hoops.py 產物）。

用法：python3 scripts/gen-tw-standings.py
⚠️ 跑序：build-articles.py 之後跑（sitemap re-merge 自己的 path）。
"""
import datetime
import glob
import html as html_lib
import importlib.util
import json
import pathlib
import re
import zoneinfo

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load(name, fname):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / fname)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ba = _load("build_articles", "build-articles.py")
SITE = ba.SITES.get("basketball")
BASE = SITE["base"]


# 逐場表（/tw/ 近期賽果賽程、/tpbl-schedule/ 共用）：桌機一列一場；手機一場兩行，不橫向捲動。
GAMES_CSS = """
.std-table.games{width:100%;max-width:860px;border-collapse:collapse;font-size:14.5px}
.std-table.games th,.std-table.games td{padding:9px 12px;border-bottom:1px solid var(--line);text-align:left;white-space:nowrap}
.std-table.games th{font-size:12.5px;color:var(--fg-mute)}
.std-table.games th:nth-child(3),.std-table.games td:nth-child(3){text-align:center}
.std-table.games tr[hidden]{display:none}
@media(max-width:640px){
.std-table.games,.std-table.games tbody{display:block}
.std-table.games thead{display:none}
.std-table.games tr:not([hidden]){display:grid;grid-template-columns:1fr 84px 1fr;gap:3px 6px;padding:10px 0;border-bottom:1px solid var(--line)}
.std-table.games td{padding:0;border:0;white-space:normal}
.std-table.games td:nth-child(1){grid-area:1/1/2/2;color:var(--fg-mute);font-size:13px}
.std-table.games td:nth-child(5){grid-area:1/2/2/4;text-align:right;color:var(--fg-mute);font-size:13px}
.std-table.games td:nth-child(2){grid-area:2/1/3/2}
.std-table.games td:nth-child(3){grid-area:2/2/3/3}
.std-table.games td:nth-child(4){grid-area:2/3/3/4;text-align:right}
}
"""


def _shell(title, desc, canonical, jsonld, body, nav_key="tw", extra_css=""):
    return f"""<!DOCTYPE html>
<html lang="zh-Hant" data-theme="{SITE['default_theme']}">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="theme-color" content="{ba._BB_BG.get(SITE.get('default_theme'), '#14100e')}">
<script>{ba.theme_preload_js(SITE)}</script>
<title>{html_lib.escape(title)} | {SITE['title_suffix']}</title>
<meta name="description" content="{html_lib.escape(desc)}">
<meta property="og:title" content="{html_lib.escape(title)}">
<meta property="og:description" content="{html_lib.escape(desc)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{canonical}">
<meta property="og:site_name" content="{SITE['org_name']}">
<meta property="og:locale" content="zh_TW">
<link rel="canonical" href="{canonical}">
{jsonld}
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Anton&family=Archivo:wght@400;500;600;700;800&family=Noto+Sans+TC:wght@400;500;700;900&display=swap" rel="stylesheet">
{ba.ga_snippet(SITE)}
<style>
{ba.SHARED_TOKENS_CSS}{ba.extra_theme_css(SITE)}
{ba.SITE_HEADER_CSS}
{ba.BB_HOME_CSS}
{ba.BB_PAGE_EXTRA_CSS}
#t-tpbl:checked~.tablist label[for=t-tpbl],
#t-plg:checked~.tablist label[for=t-plg]{{color:var(--fg);border-bottom-color:var(--accent)}}
#t-tpbl:checked~#p-tpbl,#t-plg:checked~#p-plg{{display:block}}
.games-h{{font-size:1rem;margin:1.25rem 0 .4rem;color:var(--fg)}}
{GAMES_CSS}.tbl-cap.carried{{color:var(--accent)}}
{extra_css}</style>
</head>
<body>
{ba.site_header_html(nav_key, SITE)}
<main class="wrap">
{body}
</main>
{ba.site_footer_html(SITE)}
<script>{ba.theme_switch_js(SITE)}</script>
</body>
</html>
"""


def _champ_clause(label, lg):
    """由快照衍生單一聯盟的冠軍敘述；未產生冠軍時誠實說「尚未產生」，不沿用舊賽季。"""
    champ = (lg or {}).get("champion_zh")
    if not champ:
        return f"{label} 本季尚未產生總冠軍（或賽果尚未可自公開資料判定）"
    note = (lg or {}).get("finals_note", "")
    # finals_note 本身可能已帶括號（例如「…（二連霸）」），故用逗號銜接避免括號套括號。
    return f"{label} 總冠軍為{champ}" + (f"，{note}" if note else "")


def _page_faq(season, asof, final, tpbl=None, plg=None):
    """⚠️ 簽名比照 gen-nba-standings.py::_page_faq(season, asof, final)：
    更新頻率與冠軍敘述一律依快照的 final 旗標／champion 欄位條件化，不寫死賽季狀態。"""
    if final:
        cadence = ("目前為休賽季、數字為該季終局。新賽季開打後（開季日以各聯盟官方公告為準）改為每日自動更新。")
        champ_a = "；".join([_champ_clause("TPBL", tpbl), _champ_clause("P. LEAGUE+", plg)]) + "。"
    else:
        cadence = "賽季進行中，本頁每日自動更新（以兩聯盟官網公開賽果入庫為準）。"
        champ_a = (f"賽季仍在進行中，{season} 賽季的兩聯盟總冠軍尚未產生；"
                   "兩聯盟總冠軍賽結束後，本頁會更新冠軍與系列賽結果。")
    return [
        ("台灣現在有幾個職業籃球聯盟？",
         "兩個：TPBL（台灣職業籃球大聯盟，7 隊）與 P. LEAGUE+（4 隊）。2025 年 7 月兩聯盟的合作與合併討論破局後，"
         "各自營運、各辦選秀；本頁把兩個聯盟的戰績放在同一頁對照。"),
        (f"{season} 賽季兩聯盟的冠軍是誰？", champ_a),
        ("這個頁面的資料來源是什麼？多久更新？",
         f"TPBL 整理自其官網公開賽果資料、PLG 整理自其官網戰績頁，快照日期 {asof}；{cadence}"),
        ("球隊名稱為什麼跟我印象中的不一樣？",
         "台灣職籃球隊名稱常含冠名贊助（例如台啤永豐、御嵿），冠名可能逐季變動；"
         "本頁採官方目前使用的隊名。查歷史資料時建議以「城市＋隊名」為骨幹對照。"),
        ("這個網站和 TPBL 或 P. LEAGUE+ 官方有關係嗎？",
         "沒有。本站為非官方資料整理站，無任何官方授權；球隊名稱與相關權利屬各聯盟及球團所有，引用請以官方公告為準。"),
    ]


def _games_table(rows, title, done):
    """近期賽果／近期賽程（隊伍層：日期、對戰、比分或開賽時間、場館）。空清單不出表。"""
    if not rows:
        return ""
    trs = ""
    for r in rows:
        if done:
            mid = f'{r.get("home_score")}：{r.get("away_score")}'
        else:
            mid = html_lib.escape(r.get("time") or "時間未定")
        trs += (f'<tr><td>{html_lib.escape(r.get("date", ""))}</td>'
                f'<td class="l">{html_lib.escape(r.get("home", ""))}</td>'
                f'<td>{mid}</td>'
                f'<td class="l">{html_lib.escape(r.get("away", ""))}</td>'
                f'<td class="l">{html_lib.escape(r.get("venue", ""))}</td></tr>')
    mid_h = "比分" if done else "開賽"
    return (f'<h3 class="games-h">{html_lib.escape(title)}</h3>'
            f'<table class="std-table games" data-schedule><thead><tr><th>日期</th><th class="l">主隊</th>'
            f'<th>{mid_h}</th><th class="l">客隊</th><th class="l">場館</th></tr></thead>'
            f'<tbody>{trs}</tbody></table>')


def started_notice(league_key, season, today=None):
    """賽季已開打、但本聯盟仍無可發布戰績時的誠實說明；開季日取 config/season-openers.json。
    與 bb_preseason_notice 不同：那個只在快照仍是上季終局時出現，這個是新賽季快照裡單一聯盟空表時用。"""
    op = (ba.bb_season_openers() or {}).get(league_key) or {}
    if str(op.get("season") or "") != str(season or ""):
        return None
    try:
        opens = datetime.date.fromisoformat(str(op.get("opens") or ""))
    except ValueError:
        return None
    if today is None:
        today = datetime.datetime.now(zoneinfo.ZoneInfo("Asia/Taipei")).date()
    if today < opens:
        return None
    return f"{op.get('label') or season}已於 {opens.isoformat()} 開打；本季戰績尚未自官網公開資料入庫，入庫後本頁自動更新。"


def league_panel(lg, season, asof, source_note, final=False, pre=None, started=None, has_schedule=False):
    band = ""
    if pre:
        band += f'<p class="tbl-cap preseason">{html_lib.escape(pre["text"])}</p>'
    if lg.get("carried_from"):
        band += (f'<p class="tbl-cap carried">本季戰績沿用 {html_lib.escape(str(lg["carried_from"]))} 的快照'
                 '（本次未自官網取得新資料）。</p>')
    if lg.get("champion_zh"):
        band += ('<div class="champ-band"><div class="bseal">冠</div><div class="bt">'
                f'<div class="lbl">{season} 總冠軍</div>'
                f'<div class="nm">{html_lib.escape(lg["champion_zh"])}</div>'
                f'<div class="sr">{html_lib.escape(lg.get("finals_note", ""))}</div>'
                '</div></div>')
    km = ("rank", "team_name", "win", "lose", "pct", "games_behind")
    hint = '<div class="scroll-hint">← 左右滑動看完整欄位 →</div>'
    cap = (f'<div class="tbl-cap">{season} {ba.season_status_txt(final)} · 快照 {asof} · '
           f'{html_lib.escape(source_note)}</div>')
    if not lg.get("standings"):
        if started:
            return (band + f'<p class="tbl-cap">{html_lib.escape(started)}'
                    f'快照 {asof} · {html_lib.escape(source_note)}。</p>')
        return (band + f'<p class="tbl-cap">{season} 本季例行賽尚未開打，暫無可發布的戰績；'
                f'快照 {asof} · {html_lib.escape(source_note)}。開季日以聯盟官方公告為準。</p>')
    games = (_games_table(lg.get("recent_results") or [], "近期賽果（近 7 天）", True)
             + _games_table(lg.get("upcoming") or [], "近期賽程（7 天內）", False))
    if games and has_schedule:
        games += '<div class="tbl-cap">整季每一場的日期、時間與場館見 <a href="/tpbl-schedule/">TPBL 完整賽程表</a>。</div>'
    return band + hint + ba._std_table_v2(lg.get("standings", []), km) + cap + games


def build_page(snap):
    season = snap.get("season", "")
    asof = snap.get("asof_taipei_date", "")
    final = bool(snap.get("final"))
    canonical = f"{BASE}/tw/"
    tpbl = snap["leagues"]["tpbl"]
    plg = snap["leagues"]["plg"]
    # 開季前提示：快照仍是上季終局、config/season-openers.json 登記了下一季開打日才顯示（兩聯盟各自的日期）。
    pre_tpbl = ba.bb_preseason_notice("tpbl", season, final)
    pre_plg = ba.bb_preseason_notice("plg", season, final)
    pre_first = min((p for p in (pre_tpbl, pre_plg) if p), key=lambda p: p["opens"], default=None)
    page_title = (f"台灣職籃戰績：TPBL × P. LEAGUE+（{season} 終局・{pre_first['title_tag']}起）" if pre_first
                  else f"台灣職籃戰績：TPBL × P. LEAGUE+（{season}）")
    # 分頁標籤的隊數由快照列數衍生（有表才標），不寫死 7／4——擴軍或縮編時文案不會安靜說錯。
    def _lbl(name, lg):
        n = len(lg.get("standings") or [])
        return f"{name}（{n} 隊）" if n else name
    started_tpbl = None if final else started_notice("tpbl", season)
    started_plg = None if final else started_notice("plg", season)
    tabs = (
        '<div class="tabwrap tabs">'
        '<input type="radio" name="lg" id="t-tpbl" checked>'
        '<input type="radio" name="lg" id="t-plg">'
        f'<div class="tablist"><label for="t-tpbl">{_lbl("TPBL", tpbl)}</label><label for="t-plg">{_lbl("P. LEAGUE+", plg)}</label></div>'
        f'<div class="panel" id="p-tpbl">{league_panel(tpbl, season, asof, "整理自 TPBL 官網公開資料（非官方文件化介面）", final, pre_tpbl, started_tpbl, has_schedule=True)}</div>'
        f'<div class="panel" id="p-plg">{league_panel(plg, season, asof, "整理自 PLG 官網戰績頁", final, pre_plg, started_plg)}</div>'
        '</div>')
    note = ('<div class="tbl-cap">兩聯盟均未提供官方文件化 API，資料屬非官方整理；'
            '本站與 TPBL、P. LEAGUE+ 及各球團無任何關聯或授權，引用請以官方公告為準。</div>')
    faq = _page_faq(season, asof, final, tpbl, plg)
    body = (
        '<section class="page-hero">'
        '<h1>台灣職籃戰績 — <span class="en">TPBL</span> × <span class="en">PLG</span></h1>'
        f'<p class="sub">台灣兩個職業籃球聯盟的 {season} 賽季戰績與總冠軍，同頁對照（截至 {asof}）。'
        '兩聯盟自 2025 年 7 月合併談判破局後並立營運。</p>'
        '</section>'
        + tabs + note + ba.bb_faq_details_html(faq))
    coll = {"@type": "CollectionPage", "@id": canonical, "url": canonical,
            "name": page_title, "inLanguage": "zh-Hant",
            "isPartOf": {"@id": f"{BASE}/#website"}}
    jsonld = ba.graph_ld([ba.org_node(SITE), ba.website_node(SITE), coll,
                          ba.breadcrumb_node([("首頁", f"{BASE}/"), ("台灣職籃", canonical)]),
                          ba.faq_node(faq, canonical)])
    champs = "、".join(f"{lbl} {lg['champion_zh']}" for lbl, lg in (("TPBL", tpbl), ("PLG", plg))
                      if lg.get("champion_zh"))
    n_t, n_p = len(tpbl.get("standings") or []), len(plg.get("standings") or [])
    seg = (f"TPBL {n_t} 隊與 P. LEAGUE+ {n_p} 隊例行賽排名" if n_t and n_p
           else "TPBL 與 P. LEAGUE+ 例行賽排名")
    desc = (f"台灣職籃 {season} 賽季戰績（截至 {asof}）：{seg}"
            + (f"、總冠軍（{champs}）" if champs else "")
            + (f"；{pre_first['text'].rstrip('。')}" if pre_first else "")
            + "。兩聯盟並立現況的非官方數據頁。")
    return _shell(page_title, desc, canonical, jsonld, body)


def main():
    cands = sorted(glob.glob(str(ROOT / "leagues" / "tw-hoops-*.json")))
    if not cands:
        raise SystemExit("❌ leagues/ 下沒有 tw-hoops-*.json；先跑 fetch-tw-hoops.py。")
    snap = json.loads(pathlib.Path(cands[-1]).read_text(encoding="utf-8"))
    out_dir = ROOT / "public-basketball" / "tw"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(build_page(snap), encoding="utf-8")
    print("✅ public-basketball/tw/index.html")

    sm = ROOT / "public-basketball" / "sitemap.xml"
    keep = ([u for u in re.findall(r"<loc>([^<]+)</loc>", sm.read_text(encoding="utf-8"))
             if "/tw/" not in u] if sm.exists() else [f"{BASE}/"])
    urls = list(dict.fromkeys(keep + [f"{BASE}/tw/"]))
    body = "".join(f"  <url><loc>{u}</loc></url>\n" for u in urls)
    sm.write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                  '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                  f"{body}</urlset>\n", encoding="utf-8")
    print(f"🗺️  sitemap.xml → {len(urls)} URLs (+/tw/)")


if __name__ == "__main__":
    main()
