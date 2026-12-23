#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gen-hbl-page.py — HBL 高中籃球頁（public-basketball/hbl/）v2。

Claude Design 元件落地：page-hero＋男甲/女甲 champ-band＋四強 .four 卡（mock 版式）
＋歷屆冠軍 v2 .std 風格表（zebra）＋details FAQ。
歷屆冠軍榜吃 leagues/hbl-history.json（fetch-hbl.py --history；API 僅回溯至 106 學年度）。

紅線：HBL 球員為未成年學生——本頁只呈現隊伍層賽果與名次，不列個別球員數據；
影音為 Hami Video 獨家授權，不嵌入、不連結串流。

用法：python3 scripts/gen-hbl-page.py
⚠️ 跑序：build-articles.py 之後跑（sitemap re-merge 自己的 path）。
"""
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


ba = _load("build_articles", "build-articles.py")
SITE = ba.SITES.get("basketball")
BASE = SITE["base"]

PAGE_CSS = """
table.hist{width:100%;border-collapse:separate;border-spacing:0;font-size:14px;border:1px solid var(--line);border-radius:var(--r-md);overflow:hidden;background:var(--surface)}
table.hist th,table.hist td{padding:11px 14px;text-align:left;border-bottom:1px solid var(--line);background:var(--surface)}
table.hist thead th{font-family:var(--f-ui);font-weight:600;font-size:11px;letter-spacing:1px;text-transform:uppercase;color:var(--fg-mute);background:var(--surface-3);border-bottom:1px solid var(--line-2)}
table.hist tbody tr:last-child td{border-bottom:none}
table.hist tbody tr:nth-child(even) td{background:var(--zebra)}
table.hist td.yr{font-family:var(--f-ui);font-weight:700;color:var(--accent);white-space:nowrap}
.four-grid{grid-template-columns:minmax(0,680px)}
"""


def _shell(title, desc, canonical, jsonld, body):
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
{PAGE_CSS}
</style>
</head>
<body>
{ba.site_header_html('hbl', SITE)}
<main class="wrap">
{body}
</main>
{ba.site_footer_html(SITE)}
<script>{ba.theme_switch_js(SITE)}</script>
</body>
</html>
"""


def division_block(div, season_label):
    band = ('<div class="champ-band"><div class="bseal">冠</div><div class="bt">'
            f'<div class="lbl">{html_lib.escape(season_label)}{html_lib.escape(div["label"])}冠軍</div>'
            f'<div class="nm">{html_lib.escape(div["champion"])}</div>'
            f'<div class="sr">{html_lib.escape(div.get("final_note", ""))}</div>'
            '</div></div>')
    rank_zh = {1: "冠軍", 2: "亞軍", 3: "季軍", 4: "殿軍"}
    rows = ""
    for r in div.get("final_four", []):
        champ = ' champ' if r.get("rank") == 1 else ""
        note = r.get("note", "")
        note_html = f'<span class="note">{html_lib.escape(note)}</span>' if note else ""
        rows += (f'<div class="row{champ}"><span class="pl">{rank_zh.get(r.get("rank"), r.get("rank"))}</span>'
                 f'<span class="nm">{html_lib.escape(r.get("school", ""))}</span>{note_html}</div>')
    four = f'<div class="four"><h4>{html_lib.escape(div.get("label", ""))} · 四強</h4>{rows}</div>'
    return band, four


def history_table(hist):
    rows = sorted(hist.get("seasons", []), key=lambda r: -int(r["season"]))
    trs = ""
    for r in rows:
        trs += (f'<tr><td class="yr">{r["season"]}學年度</td>'
                f'<td>{html_lib.escape(r.get("boys_champion") or "—")}</td>'
                f'<td>{html_lib.escape(r.get("girls_champion") or "—")}</td></tr>')
    return ('<section class="blk"><div class="sp"></div>'
            + ba.bb_slabel('歷屆 <em>冠軍</em>', '106 學年度起')
            + '<div class="tbl-cap" style="margin:0 0 14px">官網公開賽果可回溯至 106 學年度（2017-18）；更早屆次不在此列。</div>'
            '<table class="hist"><thead><tr><th>學年度</th>'
            '<th>男子甲級冠軍</th><th>女子甲級冠軍</th></tr></thead>'
            f'<tbody>{trs}</tbody></table></section>')


def _stage_rows(stages):
    rows = ""
    for group in stages.values():
        label = group.get("label", "")
        for stage in group.get("divisions", []):
            dates = stage.get("first_date", "")
            if stage.get("last_date") and stage.get("last_date") != dates:
                dates += f"～{stage['last_date']}"
            venues = "、".join(stage.get("venues", [])) or "—"
            rows += (f'<tr><td>{html_lib.escape(label)}</td><td>{html_lib.escape(stage.get("name", ""))}</td>'
                     f'<td>{html_lib.escape(dates)}</td><td>{html_lib.escape(venues)}</td>'
                     f'<td>{stage.get("teams", 0)}</td><td>{stage.get("games", 0)}</td></tr>')
    return rows


def stages_table(stages, season_label):
    rows = _stage_rows(stages)
    if not rows:
        return ""
    return ('<section class="blk"><div class="sp"></div>'
            f'<h2>{html_lib.escape(season_label)}各階段一覽</h2>'
            '<div class="tbl-cap">各階段官方賽程摘要（整理自 hbl.com.tw 公開賽果）；日期皆為台北日期。</div>'
            '<div class="tbl-scroll"><table class="hist"><thead><tr><th>組別</th><th>階段</th>'
            '<th>日期區間</th><th>場地</th><th>隊數</th><th>場數</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div></section>')


def results_table(results):
    rows = ""
    labels = (("boys", "男子甲級"), ("girls", "女子甲級"))
    for key, group_label in labels:
        group = results.get(key, {})
        for stage_label, games in (("準決賽", group.get("semifinals", [])),
                                   ("總決賽", group.get("finals", []))):
            for game in games:
                score = (f'{game.get("home_score", "")}：{game.get("away_score", "")}'
                         if game.get("home_score") is not None and game.get("away_score") is not None else "—")
                matchup = f'{game.get("home", "")} vs {game.get("away", "")}'
                round_note = f'（{game["round_label"]}）' if game.get("round_label") else ""
                rows += (f'<tr><td>{html_lib.escape(game.get("date", ""))}</td>'
                         f'<td>{html_lib.escape(group_label)}・{stage_label}{html_lib.escape(round_note)}</td>'
                         f'<td>{html_lib.escape(matchup)}</td><td>{html_lib.escape(score)}</td></tr>')
    if not rows:
        return ""
    return ('<section class="blk"><div class="sp"></div><h2>準決賽與總決賽賽果</h2>'
            '<div class="tbl-cap">整理自官方公開賽果；場地與逐場資料以官方公告為準。</div>'
            '<div class="tbl-scroll"><table class="hist"><thead><tr><th>日期</th><th>組別／階段</th>'
            '<th>對戰</th><th>比分</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div></section>')


def next_season_table(next_season):
    if not next_season:
        return ""
    rows = "".join(
        f'<tr><td>{html_lib.escape(event.get("name", ""))}</td><td>{event.get("squad_count", 0)}</td></tr>'
        for event in next_season.get("events", []))
    squads = []
    for event in next_season.get("events", []):
        if event.get("squads"):
            squads.append(f'{event.get("name", "")}：' + "、".join(event["squads"]))
    squad_text = "<br>".join(html_lib.escape(line) for line in squads)
    return ('<section class="blk"><div class="sp"></div>'
            f'<h2>{html_lib.escape(next_season.get("label", ""))}報名隊數</h2>'
            '<div class="tbl-scroll"><table class="hist"><thead><tr><th>賽事</th><th>報名隊數</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div>'
            '<div class="tbl-cap" style="margin-top:14px">資格賽／賽程以高中體總公告為準。</div>'
            + (f'<p class="tbl-cap">甲級報名學校：{squad_text}</p>' if squad_text else "")
            + '</section>')


_STATUS_ZH = {"IN_PROGRESS": "進行中", "COMPLETED": "已完賽", "NOT_STARTED": "尚未開打",
              "SCHEDULED": "尚未開打", "POSTPONED": "延期", "CANCELLED": "取消"}


def _stage_status(status):
    return _STATUS_ZH.get(status, status or "")


def schedule_sections(schedule, season_label):
    """進行中學年度：甲級男、女各階段逐場對戰表（隊伍層：日期、時間、對戰、比分或未開打、場館）。"""
    if not schedule:
        return ""
    out = ""
    for key, group_label in (("boys", "男子甲級"), ("girls", "女子甲級")):
        for stage in schedule.get(key) or []:
            games = stage.get("games") or []
            if not games:
                continue
            done = sum(1 for g in games if g.get("status") == "COMPLETED")
            live = sum(1 for g in games if g.get("status") == "IN_PROGRESS")
            # 狀態與完賽數同源（ba.hbl_stage_status），不直接照抄官網 division 的 status。
            status = ba.hbl_stage_status(stage.get("status"), done, len(games), live)
            rows = ""
            for g in games:
                if g.get("status") == "COMPLETED" and g.get("home_score") is not None:
                    score = f'{g.get("home_score")}：{g.get("away_score")}'
                elif g.get("status") in ("POSTPONED", "CANCELLED", "IN_PROGRESS"):
                    score = _stage_status(g.get("status"))
                else:
                    score = "—"
                rows += (f'<tr><td>{html_lib.escape(g.get("date", ""))}</td><td>{html_lib.escape(g.get("time", ""))}</td>'
                         f'<td>{html_lib.escape(g.get("home", ""))} vs {html_lib.escape(g.get("away", ""))}</td>'
                         f'<td>{html_lib.escape(score)}</td><td>{html_lib.escape(g.get("venue", ""))}</td></tr>')
            out += (f'<h3>{html_lib.escape(group_label)}・{html_lib.escape(stage.get("name", ""))}'
                    f'（{html_lib.escape(_stage_status(status))}，已完成 {done}／{len(games)} 場）</h3>'
                    '<div class="tbl-scroll"><table class="hist" data-schedule><thead><tr><th>日期</th><th>時間</th>'
                    '<th>對戰</th><th>比分</th><th>場地</th></tr></thead>'
                    f'<tbody>{rows}</tbody></table></div>')
    if not out:
        return ""
    return ('<section class="blk"><div class="sp"></div>'
            f'<h2>{html_lib.escape(season_label)}逐場對戰與賽果</h2>'
            '<div class="tbl-cap">整理自 hbl.com.tw 官網公開賽程與賽果（台北時間）；未完賽場次比分以「—」表示，'
            '逐場資料以官方公告為準。本頁僅列隊伍層對戰與比分，不列個別球員數據。</div>'
            + out + '</section>')


def previous_section(prev):
    if not prev:
        return ""
    bands = ""
    for key in ("boys", "girls"):
        d = (prev.get("divisions") or {}).get(key)
        if not d:
            continue
        bands += ('<div class="champ-band"><div class="bseal">冠</div><div class="bt">'
                  f'<div class="lbl">{html_lib.escape(prev.get("season_label", ""))}{html_lib.escape(d.get("label", ""))}冠軍</div>'
                  f'<div class="nm">{html_lib.escape(d.get("champion", ""))}</div>'
                  f'<div class="sr">{html_lib.escape(d.get("final_note", ""))}</div></div></div>')
    if not bands:
        return ""
    return ('<section class="blk"><div class="sp"></div>'
            + ba.bb_slabel('上季 <em>冠軍</em>', prev.get("season_label", ""))
            + bands + '</section>')


def current_stage_text(stages):
    """進行中學年度的目前階段一句話（供 hero／meta description／FAQ）。
    stages 必須是 ba.hbl_effective_stages() 的結果：狀態已依完賽數校正，與逐場對戰表的標題同口徑。"""
    parts = []
    for key in ("boys", "girls"):
        group = (stages or {}).get(key) or {}
        divs = group.get("divisions") or []
        cur = ba.hbl_current_stage(divs)
        if not cur:
            continue
        span = cur.get("first_date", "")
        if cur.get("last_date") and cur.get("last_date") != span:
            span += f"～{cur['last_date']}"
        venues = "、".join(cur.get("venues") or [])
        progress = (f'，已完成 {cur.get("completed", 0)}／{cur.get("games", 0)} 場'
                    if cur.get("status") == "IN_PROGRESS" and cur.get("games") else "")
        parts.append(f'{group.get("label", "")}{cur.get("name", "")}{_stage_status(cur.get("status"))}{progress}'
                     + (f"（{span}" + (f"，{venues}" if venues else "") + "）" if span else ""))
    return "；".join(parts)


def _page_faq(season_label, divisions, stages, next_season, final=True, prev=None):
    b = divisions.get("boys", {})
    g = divisions.get("girls", {})
    if final:
        champ_a = (f"男子甲級冠軍為{b.get('champion', '')}（{b.get('final_note', '')}）；"
                   f"女子甲級冠軍為{g.get('champion', '')}（{g.get('final_note', '')}）。")
    else:
        prev_txt = ""
        if prev:
            parts = [f"{'男甲' if k == 'boys' else '女甲'}冠軍為{d['champion']}"
                     for k, d in (prev.get("divisions") or {}).items() if d.get("champion")]
            if parts:
                prev_txt = f"上一學年度（{prev.get('season_label', '')}）" + "、".join(parts) + "。"
        champ_a = (f"{season_label}賽事仍在進行中，本季尚未產生冠軍；目前{current_stage_text(stages) or '各階段依官方賽程進行'}。"
                   "總決賽結束後本頁會更新四強名次與冠軍戰結果。" + prev_txt)
    faq = [
        ("HBL 是什麼？",
         "HBL（高級中等學校籃球聯賽）是由中華民國高級中等學校體育總會主辦的全國高中籃球賽事，"
         "本頁聚焦最高層級的甲級聯賽（男子組與女子組）。賽季約從 10 月打到隔年 3 月，"
         "四強決賽自 103 學年度重返臺北小巨蛋後，近年都在此舉行。"),
        (f"{season_label} HBL 男甲、女甲冠軍是誰？", champ_a),
        ("這個頁面的資料來源是什麼？",
         "整理自 HBL 官方網站（hbl.com.tw）公開賽果；本頁僅整理隊伍層的比分與名次，"
         "不涉及個別球員數據。本站與主辦單位無任何官方關聯，引用請以官方公告為準。"),
        ("哪裡可以看 HBL 比賽轉播？",
         "HBL 新媒體轉播由中華電信 Hami Video（HBLTV）取得授權，部分場次另有電視台轉播；"
         "本站不提供任何賽事影音，請至獲授權平台觀看。"),
    ]
    if next_season:
        counts = "；".join(
            f'{event.get("name", "")} {event.get("squad_count", 0)} 隊'
            for event in next_season.get("events", []))
        label = next_season.get("label", "")
        faq.append((f"{label}有幾隊報名？",
                    f"依本頁快照（{next_season.get("asof", "")}），{counts}。"
                    "資格賽／賽程以高中體總公告為準。"))
    places = []
    for group in stages.values():
        for stage in group.get("divisions", []):
            venues = "、".join(stage.get("venues", []))
            if venues:
                places.append(f'{group.get("label", "")} {stage.get("name", "")}在{venues}')
    if places:
        faq.append((f"{season_label}各階段在哪裡打？", "；".join(places) + "。"))
    return faq


def build_page(snap, hist):
    season_label = snap.get("season_label", "")
    asof = snap.get("asof_taipei_date", "")
    canonical = f"{BASE}/hbl/"
    dvs = snap.get("divisions", {})
    stages = ba.hbl_effective_stages(snap)   # 狀態依完賽數校正；hero、description、FAQ 共用這一份
    results = snap.get("results", {})
    next_season = snap.get("next_season")
    final = bool(snap.get("final"))
    prev = snap.get("previous_season")
    schedule = snap.get("schedule")
    blocks = ""
    for k in ("boys", "girls"):
        if not dvs.get(k) or not dvs[k].get("champion"):
            continue
        band, four = division_block(dvs[k], season_label)
        blocks += (f'<section class="blk"><div class="sp"></div>'
                   + ba.bb_slabel(f'{"男子" if k == "boys" else "女子"} <em>甲級</em>', season_label)
                   + band + f'<div class="four-grid">{four}</div></section>')
    if final:
        cap = (f'<div class="tbl-cap">{season_label}賽事已完賽，表列為總決賽最終名次（快照 {asof}）；'
               '本頁僅整理隊伍層賽果，不列個別球員數據。'
               '本站與中華民國高級中等學校體育總會及各校無任何關聯或授權，引用請以官方公告為準。</div>')
        hero_sub = (f'{season_label} HBL 高中籃球甲級聯賽男子組、女子組總決賽結果、'
                    '各階段賽程與賽果，並收錄下一學年度報名資訊及歷屆冠軍榜。')
        title = f"HBL 高中籃球甲級四強與冠軍（{season_label}）"
        b, g = dvs.get("boys", {}), dvs.get("girls", {})
        desc = (f"{season_label} HBL 高中籃球甲級聯賽：男甲冠軍{b.get('champion', '')}"
                f"（{b.get('final_note', '')}）、女甲冠軍{g.get('champion', '')}"
                f"（{g.get('final_note', '')}），四強最終名次、各階段一覽、準決賽與總決賽賽果"
                "及下一學年度報名資訊。整理自官方公開賽果的非官方頁面。")
    else:
        cur = current_stage_text(stages)
        cap = (f'<div class="tbl-cap">{season_label}賽事進行中（快照 {asof}）：'
               f'{html_lib.escape(cur) or "各階段依官方賽程進行"}。本季尚未產生冠軍與四強名次，總決賽結束後更新；'
               '本頁僅整理隊伍層對戰與賽果，不列個別球員數據。'
               '本站與中華民國高級中等學校體育總會及各校無任何關聯或授權，引用請以官方公告為準。</div>')
        hero_sub = (f'{season_label} HBL 高中籃球甲級聯賽進行中：男子組、女子組各階段逐場對戰表與賽果，'
                    '並收錄上一學年度冠軍與歷屆冠軍榜。')
        title = f"HBL 高中籃球甲級賽程與賽果（{season_label} 進行中）"
        desc = (f"{season_label} HBL 高中籃球甲級聯賽進行中（截至 {asof}）：{cur or '各階段依官方賽程進行'}。"
                "男甲、女甲各階段逐場對戰表與賽果、各階段一覽，並附上一學年度冠軍與歷屆冠軍榜。"
                "整理自官方公開賽果的非官方頁面。")
    data_sections = (next_season_table(next_season) + stages_table(stages, season_label)
                     + schedule_sections(schedule, season_label) + results_table(results)
                     + previous_section(prev))
    hist_sec = history_table(hist) if hist else ""
    faq = _page_faq(season_label, dvs, stages, next_season, final, prev)
    h1 = ('<h1><span class="en">HBL</span> 高中籃球 — 甲級四強與冠軍</h1>' if final
          else '<h1><span class="en">HBL</span> 高中籃球 — 甲級賽程與賽果</h1>')
    body = (
        '<section class="page-hero">' + h1
        + f'<p class="sub">{hero_sub}</p>'
        '</section>'
        + blocks + cap + data_sections + hist_sec + ba.bb_faq_details_html(faq))
    coll = {"@type": "CollectionPage", "@id": canonical, "url": canonical,
            "name": title, "inLanguage": "zh-Hant",
            "isPartOf": {"@id": f"{BASE}/#website"}}
    jsonld = ba.graph_ld([ba.org_node(SITE), ba.website_node(SITE), coll,
                          ba.breadcrumb_node([("首頁", f"{BASE}/"), ("HBL", canonical)]),
                          ba.faq_node(faq, canonical)])
    return _shell(title, desc, canonical, jsonld, body)


def main():
    cands = sorted(glob.glob(str(ROOT / "leagues" / "hbl-*.json")))
    cands = [c for c in cands if "history" not in c]
    if not cands:
        raise SystemExit("❌ leagues/ 下沒有 hbl-*.json；先跑 fetch-hbl.py。")
    snap = json.loads(pathlib.Path(cands[-1]).read_text(encoding="utf-8"))
    hist_p = ROOT / "leagues" / "hbl-history.json"
    hist = json.loads(hist_p.read_text(encoding="utf-8")) if hist_p.exists() else None

    out_dir = ROOT / "public-basketball" / "hbl"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(build_page(snap, hist), encoding="utf-8")
    print("✅ public-basketball/hbl/index.html")

    sm = ROOT / "public-basketball" / "sitemap.xml"
    keep = ([u for u in re.findall(r"<loc>([^<]+)</loc>", sm.read_text(encoding="utf-8"))
             if "/hbl/" not in u] if sm.exists() else [f"{BASE}/"])
    urls = list(dict.fromkeys(keep + [f"{BASE}/hbl/"]))
    body = "".join(f"  <url><loc>{u}</loc></url>\n" for u in urls)
    sm.write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                  '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                  f"{body}</urlset>\n", encoding="utf-8")
    print(f"🗺️  sitemap.xml → {len(urls)} URLs (+/hbl/)")


if __name__ == "__main__":
    main()
