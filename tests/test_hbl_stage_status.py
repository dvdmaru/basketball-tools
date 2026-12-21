#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""HBL 階段狀態與完賽數同源（2026-12-21）。

官網 division 的 status 不可靠：2026-12-20 快照男生組複賽 34／34 場已打完、女生組預賽 23／40 場，
官網兩個都標 NOT_STARTED。舊頁面的狀態標籤照抄官網值、完賽數另外逐場數，於是出現
「尚未開打，已完成 34／34 場」，hero、meta description、FAQ 也跟著寫「尚未開打」。
修法＝ba.hbl_stage_status 以完賽數為準，階段標題、摘要、FAQ、首頁分頁共用同一個結果。
跑法：python3 -m unittest discover -s tests -v
"""
import importlib.util
import json
import pathlib
import re
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load(name, fname):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / fname)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


page = _load("gen_hbl_page_stage_status", "gen-hbl-page.py")
ba = _load("build_articles_stage_status", "build-articles.py")


def _games(done, total, day, live=0, venue="新竹縣立體育館"):
    games = []
    for i in range(total):
        if i < done:
            status, hs, as_ = "COMPLETED", 60 + i, 50 + i
        elif i < done + live:
            status, hs, as_ = "IN_PROGRESS", None, None
        else:
            status, hs, as_ = "SCHEDULED", None, None
        games.append({"date": day, "time": "10:00", "venue": venue, "home": f"甲校{i}", "away": f"乙校{i}",
                      "home_score": hs, "away_score": as_, "status": status})
    return games


def _stage(name, official, done, total, first, last, live=0, venue="新竹縣立體育館"):
    overview = {"name": name, "status": official, "games": total, "completed": done,
                "first_date": first, "last_date": last, "venues": [venue] if total else [], "teams": 8}
    schedule = {"name": name, "status": official, "games": _games(done, total, first, live, venue)}
    return overview, schedule


def snapshot(boys, girls):
    """boys／girls：[(overview, schedule), ...]，官網 status 可以故意與完賽數矛盾。"""
    return {
        "asof_taipei_date": "2026-12-20", "season_label": "115學年度", "final": False,
        "divisions": {"boys": {"label": "男子甲級", "final_four": [], "source": "f"},
                      "girls": {"label": "女子甲級", "final_four": [], "source": "f"}},
        "stages": {"boys": {"label": "男子甲級", "divisions": [o for o, _ in boys]},
                   "girls": {"label": "女子甲級", "divisions": [o for o, _ in girls]}},
        "schedule": {"boys": [s for _, s in boys], "girls": [s for _, s in girls]},
        "results": {},
        "previous_season": {"season_label": "114學年度",
                            "divisions": {"boys": {"label": "男子甲級", "champion": "松山高中", "final_note": "x"},
                                          "girls": {"label": "女子甲級", "champion": "陽明高中", "final_note": "y"}}},
    }


def as_of_20261220():
    """重現 2026-12-20 的官網狀態：打完的、打到一半的階段全被標成 NOT_STARTED。"""
    return snapshot(
        boys=[_stage("資格賽", "COMPLETED", 49, 49, "2026-10-27", "2026-10-31"),
              _stage("男生組預賽", "NOT_STARTED", 24, 24, "2026-11-20", "2026-11-23"),
              _stage("男生組複賽", "NOT_STARTED", 34, 34, "2026-12-14", "2026-12-20")],
        girls=[_stage("資格賽", "COMPLETED", 11, 11, "2026-10-27", "2026-10-30"),
               _stage("女生組預賽", "NOT_STARTED", 23, 40, "2026-11-24", "2026-12-23", venue="高雄市鳳山體育館")])


def _text(html):
    return re.sub(r"<[^>]+>", "\n", html)


def _faq_answer(html):
    graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1))["@graph"]
    faq = next(n for n in graph if n.get("@type") == "FAQPage")
    return next(q for q in faq["mainEntity"] if "冠軍是誰" in q["name"])["acceptedAnswer"]["text"]


class StageStatusRuleTests(unittest.TestCase):
    def test_counts_override_unreliable_official_status(self):
        self.assertEqual(ba.hbl_stage_status("NOT_STARTED", 34, 34), "COMPLETED")
        self.assertEqual(ba.hbl_stage_status("NOT_STARTED", 23, 40), "IN_PROGRESS")
        self.assertEqual(ba.hbl_stage_status("", 1, 3), "IN_PROGRESS")

    def test_live_game_counts_as_started(self):
        self.assertEqual(ba.hbl_stage_status("NOT_STARTED", 0, 8, live=1), "IN_PROGRESS")

    def test_genuinely_unstarted_stage_keeps_official_status(self):
        """陽性對照：真的還沒打的階段不能被這條規則改掉。"""
        self.assertEqual(ba.hbl_stage_status("NOT_STARTED", 0, 12), "NOT_STARTED")
        self.assertEqual(ba.hbl_stage_status("NOT_STARTED", 0, 0), "NOT_STARTED")
        self.assertEqual(ba.hbl_stage_status("IN_PROGRESS", 0, 3), "IN_PROGRESS")

    def test_official_completed_is_kept_when_some_games_never_finish(self):
        self.assertEqual(ba.hbl_stage_status("COMPLETED", 48, 49), "COMPLETED")

    def test_current_stage_prefers_in_progress_then_first_unfinished(self):
        done = {"name": "預賽", "status": "COMPLETED"}
        live = {"name": "複賽", "status": "IN_PROGRESS"}
        later = {"name": "準決賽", "status": "NOT_STARTED"}
        final = {"name": "總決賽", "status": "NOT_STARTED"}
        self.assertEqual(ba.hbl_current_stage([done, live, later])["name"], "複賽")
        self.assertEqual(ba.hbl_current_stage([done, later, final])["name"], "準決賽")
        self.assertEqual(ba.hbl_current_stage([done])["name"], "預賽")
        self.assertIsNone(ba.hbl_current_stage([]))


class HblPageStageStatusTests(unittest.TestCase):
    def setUp(self):
        self.snap = as_of_20261220()
        self.html = page.build_page(self.snap, {"seasons": []})

    def test_stage_headings_agree_with_their_own_counts(self):
        text = _text(self.html)
        self.assertIn("男子甲級・男生組預賽（已完賽，已完成 24／24 場）", text)
        self.assertIn("男子甲級・男生組複賽（已完賽，已完成 34／34 場）", text)
        self.assertIn("女子甲級・女生組預賽（進行中，已完成 23／40 場）", text)
        # 不論哪個階段：寫「尚未開打」的標題，完賽數必須是 0。
        for label, done in re.findall(r"（([^（），]+)，已完成 (\d+)／\d+ 場）", text):
            if label == "尚未開打":
                self.assertEqual(done, "0", text)

    def test_summary_description_and_faq_share_the_same_status(self):
        boys = "男子甲級男生組複賽已完賽（2026-12-14～2026-12-20，新竹縣立體育館）"
        girls = "女子甲級女生組預賽進行中，已完成 23／40 場（2026-11-24～2026-12-23，高雄市鳳山體育館）"
        cap = re.search(r'<div class="tbl-cap">115學年度賽事進行中.*?</div>', self.html, re.S).group(0)
        desc = re.search(r'<meta name="description" content="([^"]*)"', self.html).group(1)
        for where, blob in (("hero", cap), ("description", desc), ("faq", _faq_answer(self.html))):
            with self.subTest(where=where):
                self.assertIn(boys, blob)
                self.assertIn(girls, blob)
                self.assertNotIn("尚未開打", blob)

    def test_scores_and_game_rows_are_untouched(self):
        self.assertIn("甲校0 vs 乙校0", self.html)
        self.assertIn("60：50", self.html)
        self.assertEqual(self.html.count("<td>—</td>"), 17)   # 女生組預賽 40 場裡還沒打的 17 場
        self.assertEqual(self.snap["stages"]["boys"]["divisions"][2]["status"], "NOT_STARTED",
                         "快照本身不改：官網原值照留，只在產生頁面時校正")

    def test_unstarted_next_stage_is_still_reported_as_unstarted(self):
        """陽性對照：複賽打完、準決賽已建檔但還沒打 → 摘要要說準決賽尚未開打。"""
        snap = as_of_20261220()
        overview, schedule = _stage("準決賽", "NOT_STARTED", 0, 4, "2027-03-05", "2027-03-06", venue="臺北小巨蛋")
        snap["stages"]["boys"]["divisions"].append(overview)
        snap["schedule"]["boys"].append(schedule)
        html = page.build_page(snap, {"seasons": []})
        self.assertIn("男子甲級・準決賽（尚未開打，已完成 0／4 場）", _text(html))
        self.assertIn("男子甲級準決賽尚未開打（2027-03-05～2027-03-06，臺北小巨蛋）", _faq_answer(html))

    def test_homepage_tab_picks_the_stage_actually_being_played(self):
        """預賽打到一半、後面的複賽 division 已建檔：首頁要顯示預賽，不是空的複賽。"""
        snap = snapshot(
            boys=[_stage("男生組預賽", "NOT_STARTED", 10, 24, "2026-11-20", "2026-11-23"),
                  _stage("男生組複賽", "NOT_STARTED", 0, 34, "2026-12-14", "2026-12-20")],
            girls=[_stage("女生組預賽", "NOT_STARTED", 23, 40, "2026-11-24", "2026-12-23")])
        nba = json.loads((ROOT / "leagues" / "nba-standings-2025-26.json").read_text(encoding="utf-8"))
        tw = json.loads((ROOT / "leagues" / "tw-hoops-2026-07-19.json").read_text(encoding="utf-8"))

        def fake(pattern):
            if pattern.startswith("nba-standings"):
                return nba
            if pattern.startswith("tw-hoops"):
                return tw
            if pattern.startswith("hbl-"):
                return snap
            return None
        with mock.patch.object(ba, "_dash_latest", fake):
            html = ba.render_sport_index([], ba.SITES["basketball"], "籃球")
        self.assertIn('<span class="nm">男生組預賽</span>', html)
        self.assertIn("已完成 10／24 場", html)
        self.assertNotIn("已完成 0／34 場", html)


if __name__ == "__main__":
    unittest.main()
