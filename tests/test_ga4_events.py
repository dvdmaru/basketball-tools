#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""頁內行為事件（2026-12-24）：事件名是站群日報的對照鍵，改名或漏標賽程表都不會報錯，只會收不到數字。
行為本身（切分頁、停留 3 秒）要真瀏覽器才測得到，這裡只守靜態接線。
跑法：python3 -m unittest discover -s tests -v
"""
import importlib.util
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
PUB = ROOT / "public-basketball"


def _load(name, fname):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / fname)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ba = _load("build_articles_ga4_events", "build-articles.py")


class EventWiringTests(unittest.TestCase):
    def test_event_names(self):
        names = set(re.findall(r'ga\("([^"]+)"', ba.BB_EVENTS_JS))
        self.assertEqual(names, {"standings_tab_switch", "schedule_view"})
        for n in names:
            self.assertRegex(n, r"^[a-z][a-z0-9_]{0,39}$")

    def test_basketball_pages_carry_events_legacy_do_not(self):
        self.assertIn(ba.BB_EVENTS_JS, ba.theme_switch_js({"default_theme": ba.BB_THEME_KEYS[0]}))
        self.assertNotIn("schedule_view", ba.theme_switch_js({"default_theme": "grass"}))

    def test_game_tables_are_marked(self):
        """逐場賽程表都要有 data-schedule；其他表（名次、歷屆）不標，否則 schedule_view 會混進別的意思。"""
        for fname in ("gen-tw-standings.py", "gen-nba-cup.py", "gen-hbl-page.py", "gen-tpbl-schedule.py"):
            src = (ROOT / "scripts" / fname).read_text(encoding="utf-8")
            self.assertEqual(len(re.findall(r'<table class="[^"]*" data-schedule>', src)), 1, fname)

    def test_home_games_are_not_marked(self):
        """首頁賽程在首屏，標了就會每次載入都送 schedule_view；/standings/ 的完整版才標。"""
        snap = {"days": [{"date": "2026-12-24", "games": [{"status": "SCHEDULED", "time": "08:00"}]}]}
        self.assertIn("data-schedule", ba.bb_nba_games_html(snap))
        self.assertNotIn("data-schedule", ba.bb_nba_games_html(snap, compact=True))

    def test_csp_allows_both_ga4_hosts(self):
        """*.analytics.google.com 不涵蓋裸網域；少一個，事件會被瀏覽器擋掉、頁面上看不出來。"""
        csp = next(l for l in (PUB / "_headers").read_text(encoding="utf-8").splitlines()
                   if "Content-Security-Policy:" in l)
        connect = next(d.split()[1:] for d in csp.split(":", 1)[1].split(";")
                       if d.strip().startswith("connect-src"))
        for host in ("https://*.google-analytics.com", "https://*.analytics.google.com",
                     "https://analytics.google.com"):
            self.assertIn(host, connect)

    def test_csp_allows_cloudflare_analytics_script(self):
        """Cloudflare 自動注入的流量統計；少了它後台沒有本站資料，頁面上看不出來。
        回傳走本站 /cdn-cgi/rum（connect-src 'self'），所以只放 script-src。"""
        csp = next(l for l in (PUB / "_headers").read_text(encoding="utf-8").splitlines()
                   if "Content-Security-Policy:" in l)
        d = {x.split()[0]: x.split()[1:] for x in csp.split(":", 1)[1].split(";") if x.strip()}
        host = "https://static.cloudflareinsights.com"
        self.assertEqual([k for k, v in d.items() if host in v], ["script-src"])
        self.assertIn("'self'", d["connect-src"])


if __name__ == "__main__":
    unittest.main()
