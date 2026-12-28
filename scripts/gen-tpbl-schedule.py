#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gen-tpbl-schedule.py — TPBL 例行賽完整賽程表（public-basketball/tpbl-schedule/）。

吃 leagues/tpbl-schedule-<season>.json（fetch-tw-hoops.py 同一次 API 回應產出）。
全部場次都在 HTML 裡（不靠 JS 才看得到）；球隊篩選是附加功能。
數字（總場數、完賽數、日期範圍、開賽時間分布）一律由快照算，不寫死。
⚠️ 一天只 build 一次，頁面不寫「今天／明天」，一律絕對日期（同 bb_nba_games_html 的教訓）。

用法：python3 scripts/gen-tpbl-schedule.py
⚠️ 跑序：build-articles.py 之後跑（sitemap re-merge 自己的 path）。
"""
import collections
import datetime
import glob
import html as html_lib
import importlib.util
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load(name, fname):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / fname)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


gtw = _load("gen_tw_standings", "gen-tw-standings.py")
ba, SITE, BASE = gtw.ba, gtw.SITE, gtw.BASE
esc = html_lib.escape
PATH = "/tpbl-schedule/"

CSS = """
.tm-filter{display:flex;flex-wrap:wrap;gap:8px;margin:4px 0 18px}
.tm-filter button{font:inherit;font-size:13.5px;padding:7px 13px;border:1px solid var(--line);border-radius:999px;background:var(--surface);color:var(--fg-soft);cursor:pointer}
.tm-filter button[aria-pressed=true]{border-color:var(--accent);color:var(--fg);font-weight:700}
.mon{margin:0 0 14px}
.mon>summary{cursor:pointer;font-weight:800;font-size:1.05rem;padding:10px 0;color:var(--fg)}
.mon>summary small{font-weight:400;color:var(--fg-mute);margin-left:8px}
.jump{display:flex;flex-wrap:wrap;gap:12px;font-size:14px;margin:0 0 16px}
"""

FILTER_JS = """<script>(function(){
var b=document.querySelectorAll('.tm-filter button'),m=document.querySelectorAll('.mon');
b.forEach(function(x){x.addEventListener('click',function(){var t=x.dataset.t;
b.forEach(function(y){y.setAttribute('aria-pressed',y===x?'true':'false')});
m.forEach(function(d){var n=0;d.querySelectorAll('tbody tr').forEach(function(r){
var ok=!t||r.dataset.h===t||r.dataset.a===t;r.hidden=!ok;if(ok)n++});
d.hidden=!n;d.querySelector('.n').textContent=n;if(t&&n)d.open=true})})})})();</script>"""


def _day(iso):
    """2027-01-02 → 1/2（六）；格式不合原樣回傳。"""
    try:
        d = datetime.date.fromisoformat(iso)
    except ValueError:
        return iso
    return f"{d.month}/{d.day}（{ba._WEEKDAY_SHORT[d.weekday()]}）"


def _table(rows, asof):
    trs = ""
    for r in rows:
        if r["status"] == "COMPLETED":
            mid = f'<b>{r["home_score"]}：{r["away_score"]}</b>'
        elif r["date"] < asof:
            mid = "比分未入庫"   # 日期已過、官網仍無比分（延賽或延遲），不猜結果
        else:
            mid = esc(r["time"] or "時間未定")
        trs += (f'<tr data-h="{esc(r["home"])}" data-a="{esc(r["away"])}"><td class="dt">{_day(r["date"])}</td>'
                f'<td class="l">{esc(r["home"])}</td><td>{mid}</td><td class="l">{esc(r["away"])}</td>'
                f'<td class="l">{esc(r["venue"] or "未公布")}</td></tr>')
    return ('<table class="std-table games" data-schedule><thead><tr><th class="l">日期</th><th class="l">主隊</th>'
            '<th>開賽／比分</th><th class="l">客隊</th><th class="l">場館</th></tr></thead>'
            f'<tbody>{trs}</tbody></table>')


def _faq(s):
    games, season = s["games"], s["season"]
    dates = [g["date"] for g in games]
    per = collections.Counter(t for g in games for t in (g["home"], g["away"]))
    n = sorted(set(per.values()))
    each = f"每隊 {n[0]} 場" if len(n) == 1 else f"各隊 {n[0]} 到 {n[-1]} 場"
    times = "、".join(f"{t} 有 {c} 場" for t, c in
                     sorted(collections.Counter(g["time"] for g in games if g["time"]).items()))
    blank = sum(not g["venue"] for g in games)
    out = [
        (f"TPBL {season} 例行賽打到什麼時候？",
         f"目前排定的 {len(games)} 場從 {dates[0]} 打到 {dates[-1]}，{len(per)} 隊、{each}。"),
        ("TPBL 比賽通常幾點開打？", f"依目前排定的賽程：{times}。實際時間以主場球隊公告為準。"),
        ("賽程會改嗎？",
         f"會。本頁每天依 TPBL 官網公開資料重抓一次，這份快照是 {s['asof_taipei_date']}；"
         + (f"其中 {blank} 場官網還沒列出場館，表中標「未公布」。" if blank else "")
         + "買票或出門前請再對一次主場球隊或 TPBL 官網的公告。"),
        ("這裡有季後賽賽程嗎？", "沒有，這張表只收例行賽。"),
    ]
    return out


def build_page(s):
    games, season, asof = s["games"], s["season"], s["asof_taipei_date"]
    done = sum(g["status"] == "COMPLETED" for g in games)
    canonical = f"{BASE}{PATH}"
    title = f"TPBL 賽程表 {season}：{len(games)} 場日期、時間、場館與比分"
    teams = sorted({t for g in games for t in (g["home"], g["away"])})
    months = {}
    for g in games:
        months.setdefault(g["date"][:7], []).append(g)
    jump = "".join(f'<a href="#m-{m}">{int(m[:4])} 年 {int(m[5:])} 月</a>' for m in months)
    btn = '<button type="button" data-t="" aria-pressed="true">全部球隊</button>' + "".join(
        f'<button type="button" data-t="{esc(t)}" aria-pressed="false">{esc(t)}</button>' for t in teams)
    blocks = ""
    for m, rows in months.items():
        # 已經打完的月份先收合（內容仍在 HTML 裡），讀者打開頁面先看到還沒打的
        is_open = "" if all(r["status"] == "COMPLETED" for r in rows) else " open"
        blocks += (f'<details class="mon" id="m-{m}"{is_open}><summary>{int(m[:4])} 年 {int(m[5:])} 月'
                   f'<small><span class="n">{len(rows)}</span> 場</small></summary>{_table(rows, asof)}</details>')
    tk = "".join(f'<li><a href="{esc(u)}" rel="nofollow noopener" target="_blank">{esc(t)}主場售票頁</a></li>'
                 for t, u in sorted((s.get("tickets") or {}).items()) if u.startswith("https://"))
    tickets = (f'<h2 class="games-h">各隊主場售票頁</h2><ul>{tk}</ul>'
               '<div class="tbl-cap">連結由 TPBL 官網公開資料提供，票價與開賣時間以售票頁為準。</div>' if tk else "")
    body = (
        '<section class="page-hero">'
        f'<h1><span class="en">TPBL</span> {season} 完整賽程表</h1>'
        f'<p class="sub">例行賽 {len(games)} 場，已完賽 {done} 場、還有 {len(games) - done} 場（截至 {asof}）。'
        '時間皆為台灣時間；左邊是主隊。</p></section>'
        f'<div class="tm-filter" role="group" aria-label="依球隊篩選">{btn}</div>'
        f'<nav class="jump" aria-label="月份">{jump}</nav>{blocks}'
        f'<div class="tbl-cap">快照 {asof} · {esc(s["source"])}</div>'
        '<div class="tbl-cap">兩聯盟目前排名見 <a href="/tw/">台灣職籃戰績</a>；賽制與各隊主場說明見 '
        '<a href="/articles/tpbl-2026-27-schedule-guide/">TPBL 2026-27 賽程怎麼看</a>。</div>'
        + tickets
        + '<div class="tbl-cap">本站為非官方資料整理站，與 TPBL 及各球團無任何關聯或授權，引用請以官方公告為準。</div>'
        + ba.bb_faq_details_html(_faq(s)) + FILTER_JS)
    coll = {"@type": "CollectionPage", "@id": canonical, "url": canonical, "name": title,
            "inLanguage": "zh-Hant", "isPartOf": {"@id": f"{BASE}/#website"}}
    jsonld = ba.graph_ld([ba.org_node(SITE), ba.website_node(SITE), coll,
                          ba.breadcrumb_node([("首頁", f"{BASE}/"), ("台灣職籃", f"{BASE}/tw/"), ("TPBL 賽程表", canonical)]),
                          ba.faq_node(_faq(s), canonical)])
    desc = (f"TPBL {season} 例行賽完整賽程：{len(games)} 場的日期、開賽時間、主客隊、場館與已完賽比分，"
            f"可依 {len(teams)} 支球隊篩選，附各隊主場售票頁。每日依官網公開資料更新。")
    return gtw._shell(title, desc, canonical, jsonld, body, nav_key="tpbl-schedule", extra_css=CSS)


def main():
    cands = sorted(glob.glob(str(ROOT / "leagues" / "tpbl-schedule-*.json")))
    if not cands:
        raise SystemExit("❌ leagues/ 下沒有 tpbl-schedule-*.json；先跑 fetch-tw-hoops.py。")
    s = json.loads(pathlib.Path(cands[-1]).read_text(encoding="utf-8"))
    out = ROOT / "public-basketball" / "tpbl-schedule"
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(build_page(s), encoding="utf-8")
    print(f"✅ public-basketball{PATH}index.html（{len(s['games'])} 場，快照 {s['asof_taipei_date']}）")

    sm = ROOT / "public-basketball" / "sitemap.xml"
    keep = ([u for u in re.findall(r"<loc>([^<]+)</loc>", sm.read_text(encoding="utf-8")) if PATH not in u]
            if sm.exists() else [f"{BASE}/"])
    urls = list(dict.fromkeys(keep + [f"{BASE}{PATH}"]))
    body = "".join(f"  <url><loc>{u}</loc></url>\n" for u in urls)
    sm.write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                  '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                  f"{body}</urlset>\n", encoding="utf-8")
    print(f"🗺️  sitemap.xml → {len(urls)} URLs (+{PATH})")


if __name__ == "__main__":
    main()
