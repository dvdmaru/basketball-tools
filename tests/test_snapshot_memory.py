#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨次部署記住最後一份好快照（2026-12-29）。

每日快照不 commit，repo 內 NBA／台灣職籃／HBL 都只有舊快照；來源斷線一次，
「沿用既有快照」就會退回上季。這裡鎖：取回的一定比 repo 新、壞檔不取、
沿用中的聯盟會照資料真正的日期報過期。

跑法：python3 -m unittest discover -s tests -v
"""
import datetime
import importlib.util
import json
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("update_basketball_memory_t", ROOT / "scripts" / "update-basketball.py")
ub = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ub)


class SnapshotMemoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.leagues, self.cache = self.tmp / "leagues", self.tmp / "cache"
        self.leagues.mkdir()
        self.cache.mkdir()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    @staticmethod
    def _put(d, name, **data):
        (d / name).write_text(json.dumps(data), encoding="utf-8")

    def _names(self, d):
        return sorted(p.name for p in d.iterdir())

    def test_yesterday_beats_last_season_for_every_league(self):
        self._put(self.leagues, "nba-standings-2025-26.json", season="2025-26", asof="2026-06-14")
        self._put(self.leagues, "tw-hoops-2026-07-19.json", season="2025-26", asof_taipei_date="2026-07-19")
        self._put(self.leagues, "hbl-114-2026-10-13.json", season_label="114學年度", asof_taipei_date="2026-10-13")
        self._put(self.cache, "nba-standings-2026-27.json", season="2026-27", asof="2026-12-28")
        self._put(self.cache, "tw-hoops-2026-12-28.json", season="2026-27", asof_taipei_date="2026-12-28")
        self._put(self.cache, "hbl-115-2026-12-28.json", season_label="115學年度", asof_taipei_date="2026-12-28")
        self.assertEqual(len(ub.restore_snapshots(self.cache, self.leagues)), 3)
        for pattern, key, want in (("nba-standings-*.json", "season", "2026-27"),
                                   ("tw-hoops-*.json", "season", "2026-27"),
                                   ("hbl-[0-9]*.json", "season_label", "115學年度")):
            self.assertEqual(ub._latest_snapshot(pattern, self.leagues)[key], want)
        self.assertIsNone(ub.nba_season_regression(datetime.date(2026, 12, 29), self.leagues))

    def test_repo_wins_when_newer_or_equal(self):
        self._put(self.leagues, "tpbl-schedule-2026-27.json", asof_taipei_date="2026-12-29", who="repo")
        self._put(self.leagues, "nba-standings-2026-27.json", asof="2026-12-29", who="repo")
        self._put(self.cache, "tpbl-schedule-2026-27.json", asof_taipei_date="2026-12-28", who="cache")
        self._put(self.cache, "nba-standings-2026-27.json", asof="2026-12-29", who="cache")
        self.assertEqual(ub.restore_snapshots(self.cache, self.leagues), [])
        self.assertEqual(ub._latest_snapshot("nba-standings-*.json", self.leagues)["who"], "repo")

    def test_same_file_with_newer_date_is_restored(self):
        self._put(self.leagues, "tpbl-schedule-2026-27.json", asof_taipei_date="2026-10-26", who="repo")
        self._put(self.cache, "tpbl-schedule-2026-27.json", asof_taipei_date="2026-12-28", who="cache")
        ub.restore_snapshots(self.cache, self.leagues)
        self.assertEqual(ub._latest_snapshot("tpbl-schedule-*.json", self.leagues)["who"], "cache")

    def test_broken_or_undated_cache_is_ignored(self):
        (self.cache / "nba-standings-2026-27.json").write_text("{壞掉", encoding="utf-8")
        (self.cache / "nba-cup-2026-27.json").write_text("[]", encoding="utf-8")
        self._put(self.cache, "tw-hoops-2026-12-28.json", season="2026-27")
        self.assertEqual(ub.restore_snapshots(self.cache, self.leagues), [])
        self.assertEqual(self._names(self.leagues), [])

    def test_missing_cache_dir_is_harmless(self):
        self.assertEqual(ub.restore_snapshots(self.tmp / "none", self.leagues), [])

    def test_remember_keeps_one_per_family_and_skips_other_files(self):
        self._put(self.cache, "nba-games-2026-12-28.json", asof_taipei_date="2026-12-28")
        self._put(self.leagues, "nba-games-2026-12-29.json", asof_taipei_date="2026-12-29", v=2)
        self._put(self.leagues, "hbl-history.json", asof_taipei_date="2026-12-29")
        ub.remember_snapshots(self.leagues, self.cache)
        self.assertEqual(self._names(self.cache), ["nba-games-2026-12-29.json"])

    def test_remember_overwrites_same_day_snapshot(self):
        self._put(self.cache, "nba-games-2026-12-29.json", asof_taipei_date="2026-12-29", v="早")
        self._put(self.leagues, "nba-games-2026-12-29.json", asof_taipei_date="2026-12-29", v="晚")
        ub.remember_snapshots(self.leagues, self.cache)
        self.assertEqual(ub._latest_snapshot("nba-games-*.json", self.cache)["v"], "晚")

    def test_failed_build_is_not_remembered(self):
        def run(args, label, soft=False):
            if label.startswith("gen TW"):
                ub.FAILED.append(label)
            return 0
        self.addCleanup(ub.FAILED.clear)
        with mock.patch.dict(ub.os.environ, {"SNAPSHOT_CACHE_DIR": str(self.cache)}), \
                mock.patch.object(ub, "restore_snapshots", return_value=[]), \
                mock.patch.object(ub, "remember_snapshots") as remember, \
                mock.patch.object(ub, "run", side_effect=run), \
                mock.patch.object(sys, "argv", ["update-basketball.py"]), self.assertRaises(SystemExit):
            ub.main()
        remember.assert_not_called()

    def test_main_restores_before_fetch_and_remembers_after_build(self):
        for env, want in (({"SNAPSHOT_CACHE_DIR": str(self.cache)}, ["restore", "fetch", "build", "remember"]), ({}, ["fetch", "build"])):
            order = []

            def log(name, value):
                if order[-1:] != [name]:
                    order.append(name)
                return value
            with self.subTest(env=bool(env)), mock.patch.dict(ub.os.environ, env, clear=False), \
                    mock.patch.object(ub, "restore_snapshots", side_effect=lambda *a: log("restore", [])), \
                    mock.patch.object(ub, "remember_snapshots", side_effect=lambda *a: log("remember", [])), \
                    mock.patch.object(ub, "run", side_effect=lambda a, label, soft=False:
                                      log("fetch" if label.startswith("fetch ") else "build", 0)), \
                    mock.patch.object(ub, "freshness_failures", return_value=[]), \
                    mock.patch.object(sys, "argv", ["update-basketball.py"]):
                for k in ("CLOUDFLARE_API_TOKEN",) + (() if env else ("SNAPSHOT_CACHE_DIR",)):
                    ub.os.environ.pop(k, None)
                ub.main()
            self.assertEqual(order, want)


class CarriedLeagueFreshnessTests(unittest.TestCase):
    def _tw_failures(self, **plg):
        with tempfile.TemporaryDirectory() as d:
            snap = {"season": "2026-27", "asof_taipei_date": "2026-12-29", "leagues": {"tpbl": {}, "plg": plg}}
            (pathlib.Path(d) / "tw-hoops-2026-12-29.json").write_text(json.dumps(snap), encoding="utf-8")
            return [x for x in ub.freshness_failures(datetime.date(2026, 12, 29), d) if "TPBL" in x]

    def test_long_carried_league_is_reported(self):
        self.assertIn("19 天", self._tw_failures(carried_from="2026-12-10")[0])

    def test_short_carry_or_none_is_green(self):
        self.assertEqual(self._tw_failures(carried_from="2026-12-27"), [])
        self.assertEqual(self._tw_failures(), [])


if __name__ == "__main__":
    unittest.main()
