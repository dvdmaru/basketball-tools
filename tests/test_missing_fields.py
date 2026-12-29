#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""上游缺欄位時不准猜值（2026-12-29 外部審查，四項都在舊程式重現過）。

1. NBA 戰績缺敗場 → 舊程式當 0，該隊變全勝、分區第一。
2. NBA 盃延長賽缺一節得分 → 舊程式當 0，算出假的前四節總分。
3. NBA 分區名稱認不得 → 舊程式全歸西區，總隊數仍是 30。
4. 切到背景再回來 → 版位還在畫面上，曝光卻不再計時。
另鎖一條：季中只剩上季 NBA 快照時禁止部署（repo 內只有上季終局，沿用它會蓋掉線上正確的頁面）。

跑法：python3 -m unittest discover -s tests -v
"""
import datetime
import importlib.util
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load(name, fname):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / fname)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


nba = _load("fetch_nba_missing_t", "fetch-nba.py")
cup = _load("fetch_nba_cup_missing_t", "fetch-nba-cup.py")
ub = _load("update_basketball_missing_t", "update-basketball.py")
ads = _load("adslots_missing_t", "adslots.py")


def _standings():
    """形狀同 ESPN level=2 回應：兩區各 15 隊，第 i 隊 20-i 勝 i 敗。"""
    def entry(conf, i):
        vals = {"wins": 20 - i, "losses": i, "winPercent": f".{(20 - i) * 50:03d}",
                "playoffSeed": i + 1, "gamesBehind": "-" if i == 0 else str(i)}
        return {"team": {"displayName": f"{conf} {i}", "abbreviation": f"{conf[0]}{i}"},
                "stats": [{"name": k, "displayValue": str(v)} for k, v in vals.items()]}
    return {"children": [{"name": f"{c} Conference", "abbreviation": c[:4],
                          "standings": {"seasonType": 2, "entries": [entry(c, i) for i in range(15)]}}
                         for c in ("Eastern", "Western")]}


def _drop(data, conf, team, stat):
    e = data["children"][conf]["standings"]["entries"][team]
    e["stats"] = [s for s in e["stats"] if s["name"] != stat]


class NbaStandingsTests(unittest.TestCase):
    def test_complete_response_keeps_real_zero(self):
        rows = nba.fetch_standings(2027, {}, _standings())
        top = next(r for r in rows if r["name"] == "Eastern 0")
        self.assertEqual((top["wins"], top["losses"], top["rank"], top["games_back"]), (20, 0, 1, "—"))
        self.assertEqual(sum(r["conference"] == "Western" for r in rows), 15)

    def test_missing_required_stat_is_refused(self):
        for stat in ("wins", "losses", "winPercent", "gamesBehind"):
            data = _standings()
            _drop(data, 0, 9, stat)
            with self.subTest(stat=stat), self.assertRaisesRegex(RuntimeError, stat):
                nba.fetch_standings(2027, {}, data)

    def test_blank_required_stat_is_refused(self):
        data = _standings()
        for s in data["children"][1]["standings"]["entries"][3]["stats"]:
            if s["name"] == "losses":
                s["displayValue"] = ""
        with self.assertRaisesRegex(RuntimeError, "losses"):
            nba.fetch_standings(2027, {}, data)

    def test_missing_seed_does_not_jump_the_tie(self):
        data = _standings()
        a, b = data["children"][0]["standings"]["entries"][4:6]
        for s in b["stats"]:  # 與第 5 隊同勝敗、但缺 seed
            s["displayValue"] = next(x["displayValue"] for x in a["stats"] if x["name"] == s["name"])
        _drop(data, 0, 5, "playoffSeed")
        rank = {r["name"]: r["rank"] for r in nba.fetch_standings(2027, {}, data)}
        self.assertLess(rank["Eastern 4"], rank["Eastern 5"])

    def test_unknown_conference_is_refused(self):
        for name, abbr in ((None, None), ("Conference A", "A"), ("Eastern Conference", "West")):
            data = _standings()
            data["children"][0].update(name=name, abbreviation=abbr)
            with self.subTest(name=name), self.assertRaisesRegex(RuntimeError, "conference"):
                nba.fetch_standings(2027, {}, data)

    def test_short_names_are_still_recognised(self):
        data = _standings()
        for c, n in zip(data["children"], ("East", "West")):
            c.update(name=n, abbreviation=None)
        rows = nba.fetch_standings(2027, {}, data)
        self.assertEqual(sum(r["conference"] == "Eastern" for r in rows), 15)

    def test_uneven_conferences_are_refused(self):
        data = _standings()
        moved = data["children"][0]["standings"]["entries"].pop()
        data["children"][1]["standings"]["entries"].append(moved)
        with self.assertRaisesRegex(RuntimeError, "15 teams"):
            nba.fetch_standings(2027, {}, data)


class CupOvertimeTests(unittest.TestCase):
    CFG = json.loads((ROOT / "config" / "nba-cup-2026.json").read_text(encoding="utf-8"))

    def _west_a(self, home_ls, away_ls):
        def side(abbr, ha, score, ls):
            return {"homeAway": ha, "score": str(score), "linescores": ls,
                    "team": {"abbreviation": abbr, "displayName": abbr}}
        ev = {"id": "1", "date": "2026-10-30T23:00Z", "shortName": "HOU @ DEN", "competitions": [{
            "competitors": [side("DEN", "home", 110, home_ls), side("HOU", "away", 108, away_ls)],
            "status": {"period": 5, "type": {"completed": True, "state": "post"}},
            "notes": [{"headline": "NBA Cup - Group Play"}]}]}
        groups, _ = cup.build_groups(self.CFG, [cup.game_row(ev, {})], {})
        g = next(g for g in groups if any(r["abbr"] == "DEN" for r in g["standings"]))
        return {r["abbr"]: r for r in g["standings"]}, g["tie_note"]

    @staticmethod
    def _ls(*vals):
        return [{"value": v} for v in vals]

    def test_complete_quarters_count_regulation_points(self):
        rec, note = self._west_a(self._ls(25, 25, 25, 25, 10), self._ls(30, 20, 30, 20, 8))
        self.assertEqual((rec["DEN"]["points"], rec["HOU"]["points"], note), (100, 100, ""))

    def test_real_zero_quarter_still_counts(self):
        self.assertEqual(cup._regulation_points({"linescores": self._ls(0, 25, 25, 25, 10)}, 5), 75)

    def test_missing_quarter_is_not_zero(self):
        good = self._ls(25, 25, 25, 25, 8)
        for bad in (self._ls(25, None, 25, 25, 10), [{"value": 25}, {}, {"value": 25}, {"value": 25}, {"value": 10}]):
            for home, away in ((bad, good), (good, bad), (bad, bad)):
                rec, note = self._west_a(home, away)
                self.assertEqual((rec["DEN"]["points"], rec["HOU"]["points"]), (0, 0))
                self.assertEqual(rec["DEN"]["wins"], 1)  # 勝負仍照最終比分
                self.assertIn("總得分未計入", note)

    def test_dropped_quarter_is_not_filled_by_overtime(self):
        # 少了第 3 節、兩隊誤算後恰好同分（25+25+25+10），只比同分擋不住
        for keep_period in (True, False):
            ls = [{"value": v, "period": p} for p, v in ((1, 25), (2, 25), (4, 25), (5, 10))]
            if not keep_period:
                ls = [{"value": x["value"]} for x in ls]
            with self.subTest(keep_period=keep_period):
                rec, note = self._west_a(ls, ls)
                self.assertEqual((rec["DEN"]["points"], rec["HOU"]["points"]), (0, 0))
                self.assertIn("總得分未計入", note)

    def test_dropped_quarter_in_double_overtime(self):
        ls = [{"value": v, "period": p} for p, v in ((1, 25), (2, 25), (4, 25), (5, 10), (6, 10))]
        self.assertIsNone(cup._regulation_points({"linescores": ls}, 5))

    def test_regulation_must_be_tied_to_reach_overtime(self):
        rec, note = self._west_a(self._ls(25, 25, 25, 24, 11), self._ls(25, 25, 25, 25, 8))
        self.assertEqual((rec["DEN"]["points"], rec["HOU"]["points"]), (0, 0))
        self.assertIn("總得分未計入", note)


class SeasonRegressionGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        (self.tmp / "nba-standings-2025-26.json").write_text(json.dumps({"season": "2025-26"}), encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp)
        ub.FAILED.clear()

    def _check(self, y, m, d):
        return ub.nba_season_regression(datetime.date(y, m, d), self.tmp)

    def test_last_season_snapshot_is_blocked_mid_season(self):
        for day in ((2026, 10, 25), (2026, 12, 29), (2027, 1, 1), (2027, 6, 30)):
            with self.subTest(day=day):
                self.assertIn("2026-27", self._check(*day))

    def test_offseason_and_opening_week_are_not_blocked(self):
        for day in ((2026, 6, 14), (2026, 8, 15), (2026, 10, 1), (2026, 10, 20), (2026, 10, 24)):
            with self.subTest(day=day):
                self.assertIsNone(self._check(*day))

    def test_current_season_snapshot_passes(self):
        (self.tmp / "nba-standings-2026-27.json").write_text(json.dumps({"season": "2026-27"}), encoding="utf-8")
        self.assertIsNone(self._check(2026, 12, 29))

    def test_main_does_not_deploy_when_blocked(self):
        for reason, deploys in (("NBA 戰績快照是 2025-26", 0), (None, 1)):
            calls = []
            with self.subTest(reason=reason), \
                    mock.patch.object(ub, "run", side_effect=lambda a, label, soft=False: calls.append(label) or 0), \
                    mock.patch.object(ub, "nba_season_regression", return_value=reason), \
                    mock.patch.object(ub, "indexnow_after_deploy"), \
                    mock.patch.object(ub, "freshness_failures", return_value=[]), \
                    mock.patch.object(sys, "argv", ["update-basketball.py", "--deploy"]):
                if reason:
                    with self.assertRaises(SystemExit) as cm:
                        ub.main()
                    self.assertEqual(cm.exception.code, 1)
                else:
                    ub.main()
                self.assertEqual(calls.count("wrangler deploy"), deploys)


# 最小的瀏覽器替身：假時鐘＋照規格「observe 後一定先回報一次目前狀態」的 IntersectionObserver
_HARNESS = r"""
const src=process.argv[1], scenario=JSON.parse(process.argv[2]);
let now=0,timers=[],vis=[],sent=0,ratio=0,ios=[];
globalThis.setTimeout=(f,ms)=>{const t={f,at:now+ms};timers.push(t);return t;};
globalThis.clearTimeout=t=>{timers=timers.filter(x=>x!==t);};
const tick=ms=>{now+=ms;const due=timers.filter(t=>t.at<=now);timers=timers.filter(t=>t.at>now);due.forEach(t=>t.f());};
class IO{constructor(cb){this.cb=cb;this.on=false;ios.push(this);}
  fire(){if(this.on)this.cb([{isIntersecting:ratio>0,intersectionRatio:ratio}]);}
  observe(){if(!this.on){this.on=true;this.fire();}} unobserve(){this.on=false;} disconnect(){this.on=false;}}
const el={dataset:{},addEventListener(){}};
globalThis.document={hidden:false,addEventListener:(n,f)=>{if(n==='visibilitychange')vis.push(f);}};
globalThis.window={IntersectionObserver:IO};globalThis.IntersectionObserver=IO;
const watch=new Function('ga',src+';return watch;')(n=>{if(n==='view_promotion')sent++;});
watch(el);
for(const [op,v] of scenario){
  if(op==='ratio'){ratio=v;ios.forEach(i=>i.fire());}
  if(op==='hidden'){document.hidden=v;vis.forEach(f=>f());}
  if(op==='wait')tick(v);
}
console.log(sent);
"""


@unittest.skipUnless(shutil.which("node"), "需要 node")
class AdImpressionTests(unittest.TestCase):
    def _sent(self, *scenario):
        js = ads.JS_TEXT
        src = js[js.index("function watch(s){"):js.index("function okUrl(")]
        r = subprocess.run(["node", "-e", _HARNESS, src, json.dumps(scenario)],
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return int(r.stdout)

    def test_counts_after_returning_to_tab(self):
        self.assertEqual(self._sent(["ratio", .75], ["wait", 500], ["hidden", True], ["wait", 5000],
                                    ["hidden", False], ["wait", 1000]), 1)

    def test_background_time_does_not_count(self):
        self.assertEqual(self._sent(["ratio", .75], ["wait", 500], ["hidden", True], ["wait", 5000],
                                    ["hidden", False], ["wait", 900]), 0)

    def test_counts_only_once(self):
        self.assertEqual(self._sent(["ratio", .75], ["wait", 1000], ["hidden", True], ["hidden", False],
                                    ["wait", 3000]), 1)

    def test_below_half_visible_never_counts(self):
        self.assertEqual(self._sent(["ratio", .4], ["hidden", True], ["hidden", False], ["wait", 3000]), 0)


if __name__ == "__main__":
    unittest.main()
