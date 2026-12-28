#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TPBL 完整賽程表：資料列契約、例行賽判定、頁面列出每一場、不猜場館與比分。"""
import importlib.util
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load(name, fname):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / fname)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


tw = _load("fetch_tw_hoops_sched", "fetch-tw-hoops.py")
gen = _load("gen_tpbl_schedule", "gen-tpbl-schedule.py")
TOP = {"season", "asof_taipei_date", "source", "games", "tickets"}
ROW = {"date", "time", "home", "away", "home_score", "away_score", "venue", "status"}


def _g(div, date, home, away, score=None, venue="甲館", url="https://t.example/a"):
    return {"division_id": div, "game_date": date, "game_time": "19:00:00", "venue": venue,
            "status": "COMPLETED" if score else "NOT_STARTED", "meta": {"ticket_url": url},
            "home_team": {"name": home, "won_score": score[0] if score else 0},
            "away_team": {"name": away, "won_score": score[1] if score else 0}}


GAMES = [_g(1, "2026-10-01", "A隊", "B隊", (80, 70)),                       # 熱身賽 division
         _g(2, "2027-01-02", "B隊", "A隊", venue=""),
         _g(2, "2026-10-17", "A隊", "B隊", (101, 99), venue=" 甲館"),
         _g(2, "2026-12-01", "A隊", "C隊", url="javascript:alert(1)"),       # 日期已過、沒有比分
         _g(2, "2027-01-03", "", "A隊")]                                     # 對手未定


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.s = tw._tpbl_schedule(GAMES, "2026-27", "2026-12-28")
        self.html = gen.build_page(self.s)

    def test_rows(self):
        self.assertEqual(set(self.s), TOP)
        self.assertEqual([g["date"] for g in self.s["games"]], ["2026-10-17", "2026-12-01", "2027-01-02"])
        for g in self.s["games"]:
            self.assertEqual(set(g), ROW)
        self.assertEqual(self.s["games"][0]["venue"], "甲館")
        self.assertIsNone(self.s["games"][1]["home_score"])
        self.assertTrue(all(u.startswith("https://") for u in self.s["tickets"].values()))

    def test_page_lists_every_game_without_guessing(self):
        self.assertEqual(self.html.count("<tr data-h="), 3)
        self.assertIn("101：99", self.html)
        self.assertIn("比分未入庫", self.html)
        self.assertIn("未公布", self.html)
        self.assertNotIn("javascript:alert", self.html)
        for word in ("今天的比賽", "明天"):
            self.assertNotIn(word, self.html)

    def test_page_is_wired(self):
        self.assertEqual(len(re.findall(r'<table class="[^"]*" data-schedule>',
                                        (ROOT / "scripts" / "gen-tpbl-schedule.py").read_text(encoding="utf-8"))), 1)
        self.assertNotIn("/assets/ad-", self.html)   # 數據頁不放版位
        self.assertIn('"FAQPage"', self.html)
        nav = json.loads((ROOT / "config" / "sites.json").read_text(encoding="utf-8"))["basketball"]["nav"]
        self.assertIn("/tpbl-schedule/", [n["href"] for n in nav])

    def test_committed_fallback_snapshot(self):
        """CI 的 checkout 沒有每日快照；官網抓不到時靠這份，否則 generator 會 exit 1 擋下整站部署。"""
        files = sorted((ROOT / "leagues").glob("tpbl-schedule-*.json"))
        self.assertTrue(files)
        s = json.loads(files[-1].read_text(encoding="utf-8"))
        self.assertEqual(set(s), TOP)
        self.assertTrue(all(set(g) == ROW for g in s["games"]))
        self.assertEqual(gen.build_page(s).count("<tr data-h="), len(s["games"]))


if __name__ == "__main__":
    unittest.main()
