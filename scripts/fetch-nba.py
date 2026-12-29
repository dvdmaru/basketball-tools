#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fetch-nba.py — NBA 戰績快照（主源：ESPN 公開 JSON API）。

為什麼是 ESPN 而不是 NBA 官方源（2026-07-19 實測結論）：
  - stats.nba.com / cdn.nba.com 自 2026-05 起套「瀏覽器 TLS 指紋 + Referer」雙重判定，
    純 curl/requests 403 或 hang；GitHub Actions（Azure IP）另吃 datacenter 封鎖。
  - ESPN site.api.espn.com 是實測唯一「datacenter IP + 零特殊 headers」直通的源。
  - basketball-reference 條款明文禁爬（Sports-Reference data_use），永不使用。
ESPN 同樣是未文件化的私有 API，可能無預警改版 → 本腳本 fail-soft：任何失敗 exit 1，
編排器沿用 repo 內既有快照（頁面 as-of 誠實標示）。

輸出：leagues/nba-standings-<season_label>.json
  { season, asof, final, champion_zh/champion_en/finals_note(奪冠年才有),
    source, standings: [{conference, rank, name, name_zh, abbr, wins, losses, pct, games_back}] }

用法：python3 scripts/fetch-nba.py [--season 2026]   # 2026 = 2025-26 賽季（ESPN 以結束年計）
"""
import argparse
import datetime
import gzip
import json
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import snapshot_guard  # noqa: E402  （同目錄模組；ROOT 定義後才 import）
OUT_DIR = ROOT / "leagues"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) basketball-tools/1.0"


def call(url: str, tries: int = 4):
    """curl 後端（本機 Framework Python 缺 CA cert；同 baseball-tools 慣例）＋指數退避。"""
    delay = 4
    for i in range(tries):
        r = subprocess.run(["curl", "-sS", "--compressed", "--max-time", "25",
                            "-H", f"User-Agent: {UA}", url], capture_output=True)
        raw = r.stdout
        if raw.startswith(b"\x1f\x8b"):
            try:
                raw = gzip.decompress(raw)
            except OSError:
                raw = b""
        if r.returncode == 0 and raw.strip():
            try:
                return json.loads(raw)
            except (UnicodeDecodeError, json.JSONDecodeError):
                pass
        if i < tries - 1:
            print(f"  retry {i + 1}/{tries - 1} in {delay}s: {url}", file=sys.stderr)
            time.sleep(delay)
            delay = min(delay * 2, 30)
    raise RuntimeError(f"fetch failed: {url}")


def load_zh() -> dict:
    p = ROOT / "scripts" / "team-zh.json"
    raw = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    return {k: v for k, v in raw.items() if not k.startswith("_")}


def season_label(season_end_year: int) -> str:
    return f"{season_end_year - 1}-{str(season_end_year)[2:]}"


def conference_of(conf: dict) -> str:
    """分區只認明確的名稱或代號；認不得就中止，不猜。

    舊寫法「名稱沒有 East 就算西區」會在 ESPN 改名時把 30 隊全歸西區，總隊數照樣是 30。
    """
    known = {"eastern conference": "Eastern", "east": "Eastern",
             "western conference": "Western", "west": "Western"}
    hits = {known[v] for v in (str(conf.get(k) or "").strip().lower() for k in ("name", "abbreviation"))
            if v in known}
    if len(hits) != 1:
        raise RuntimeError(f"unknown conference: name={conf.get('name')!r} "
                           f"abbreviation={conf.get('abbreviation')!r} — ESPN shape changed?")
    return hits.pop()


def fetch_standings(season: int, zh: dict, data=None) -> list:
    data = data if data is not None else call(
        f"https://site.api.espn.com/apis/v2/sports/basketball/nba/standings?season={season}&level=2")
    rows = []
    for conf in data.get("children", []):
        cname = conference_of(conf)
        for e in conf.get("standings", {}).get("entries", []):
            team = e.get("team", {})
            stats = {s.get("name"): s for s in e.get("stats", [])}

            def sval(key, default=""):
                return stats.get(key, {}).get("displayValue", default)

            name = team.get("displayName", "")

            def required(key):
                # 缺值不能當 0：少了敗場的球隊會變成全勝、排到分區第一（真的 0 是字串 "0"）
                v = stats.get(key, {}).get("displayValue")
                if v is None or not str(v).strip():
                    raise RuntimeError(f"{name or team.get('abbreviation')}: missing {key} — ESPN shape changed?")
                return str(v).strip()

            rows.append({
                "conference": cname,
                "seed": int(sval("playoffSeed", "0") or 0),
                "name": name,
                "name_zh": zh.get(name, name),
                "abbr": team.get("abbreviation", ""),
                "wins": int(required("wins")),
                "losses": int(required("losses")),
                "pct": required("winPercent"),
                "games_back": "—" if required("gamesBehind") in ("-", "0") else required("gamesBehind"),
            })
    if len(rows) != 30:
        raise RuntimeError(f"expected 30 teams, got {len(rows)} — ESPN shape changed?")
    east = sum(r["conference"] == "Eastern" for r in rows)
    if east != 15:
        raise RuntimeError(f"expected 15 teams per conference, got East {east} / West {len(rows) - east}")
    # ⚠️ ESPN 的 playoffSeed 是「附加賽後的季後賽種子」不是例行賽名次（2026 實例：太陽
    # 例行賽第 7 但附加賽輸給拓荒者 → seed 8）。頁面/文章要的是例行賽終局排名 →
    # 依勝率重排；同勝率之先後以 seed 為次鍵（經 2026 對照附加賽對位「7th vs 8th
    # Place」標籤，可重現官方名次）。seed 欄保留供對照。
    for conf in ("Eastern", "Western"):
        grp = [r for r in rows if r["conference"] == conf]
        grp.sort(key=lambda r: (-(r["wins"] / max(r["wins"] + r["losses"], 1)), r["seed"] or 99))  # 缺 seed＝同勝率時排後面
        for i, r in enumerate(grp):
            r["rank"] = i + 1
    return rows


def regular_season_has_completed_game(data: dict) -> bool:
    """只讓 type=2 且已有實際勝敗的 ESPN standings 覆寫快照。

    ESPN 的 standings 回應把例行賽型別放在各 conference 的 seasonType；熱身賽是 1。
    已有任一隊勝或敗，等價於至少一場例行賽已完成，且避免把季前 0–0 表寫上線。
    """
    types = set()
    games_finished = False
    for conf in data.get("children", []):
        standings = conf.get("standings", {}) or {}
        types.add(standings.get("seasonType"))
        for entry in standings.get("entries", []):
            stats = {s.get("name"): s.get("displayValue", "") for s in entry.get("stats", [])}
            if int(stats.get("wins") or 0) + int(stats.get("losses") or 0) > 0:
                games_finished = True
    return types == {2} and games_finished


def fetch_finals(season: int, zh: dict):
    """總冠軍賽結果（賽季結束後才有）。掃 5/20–7/1 的 scoreboard，鎖 notes 標
    'NBA Finals' 的已完賽場次，4 勝隊＝冠軍。找不到（賽季未打完）回 None。"""
    y = season
    try:
        data = call(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
                    f"?dates={y}0520-{y}0701&limit=100")
    except RuntimeError:
        return None
    wins, last_date = {}, ""
    for ev in data.get("events", []):
        comp = (ev.get("competitions") or [{}])[0]
        note = ((comp.get("notes") or [{}])[0].get("headline") or "")
        if "NBA Finals" not in note:
            continue
        if (ev.get("status", {}).get("type", {}) or {}).get("completed") is False:
            continue
        comps = comp.get("competitors", [])
        if len(comps) != 2 or any(c.get("score") in (None, "") for c in comps):
            continue
        winner = max(comps, key=lambda c: int(c["score"]))
        wname = winner.get("team", {}).get("displayName", "")
        wins[wname] = wins.get(wname, 0) + 1
        last_date = max(last_date, ev.get("date", "")[:10])
    champ = next((t for t, w in wins.items() if w >= 4), None)
    if not champ:
        return None
    loser_wins = sum(w for t, w in wins.items() if t != champ)
    loser = next((t for t in wins if t != champ), "")
    return {
        "champion_en": champ,
        "champion_zh": zh.get(champ, champ),
        "finals_note": f"總冠軍賽 4:{loser_wins} 勝{zh.get(loser, loser)}",
        "final_game_date": last_date,
    }


def default_season() -> int:
    """ESPN 以「結束年」計賽季；NBA 賽季 10 月開打、隔年 6 月結束。
    10 月起視為新賽季（結束年＝隔年），7-9 月休賽季仍指向剛結束的那季。"""
    today = datetime.date.today()
    return today.year + 1 if today.month >= 10 else today.year


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", type=int, default=default_season(),
                    help="賽季結束年（2026 = 2025-26；預設由今天日期推導）")
    args = ap.parse_args()
    zh = load_zh()
    label = season_label(args.season)

    standings_data = call(f"https://site.api.espn.com/apis/v2/sports/basketball/nba/standings"
                         f"?season={args.season}&level=2")
    if not regular_season_has_completed_game(standings_data):
        print(f"⏭️ NBA {label}：例行賽尚未開打，沿用 {season_label(args.season - 1)} 終局快照")
        print("📋 來源狀態｜NBA（ESPN）｜成功但未更新｜尚無已完成的 type=2 例行賽")
        return

    standings = fetch_standings(args.season, zh, standings_data)
    finals = fetch_finals(args.season, zh)

    out = {
        "season": label,
        "asof": (finals or {}).get("final_game_date") or datetime.date.today().isoformat(),
        "final": bool(finals),
        "source": "整理自 ESPN 公開資料（site.api.espn.com）",
        "standings": standings,
    }
    if finals:
        out.update({k: finals[k] for k in ("champion_en", "champion_zh", "finals_note")})

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"nba-standings-{label}.json"
    # 30 隊戰績不可能全空；空＝上游異常 → 拒寫、保留 last-known-good（編排器 fail-soft 沿用舊快照）
    if not snapshot_guard.guarded_write(path, out, lambda d: len((d or {}).get("standings", [])),
                                        label=f"nba-standings-{label}", indent=1):
        sys.exit(2)
    ch = out.get("champion_zh", "（賽季進行中）")
    print(f"✅ NBA {label}: 30 隊 standings + 冠軍 {ch} → {path}")
    print("📋 來源狀態｜NBA（ESPN）｜成功｜已寫入例行賽快照")


if __name__ == "__main__":
    main()
