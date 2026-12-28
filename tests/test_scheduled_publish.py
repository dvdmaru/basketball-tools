#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""到日期才上線（build-articles 的排程 gate）——壞掉時不會報錯，只會提早曝光或永遠不上線。"""
import contextlib
import importlib.util
import io
import os
import pathlib
import shutil
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location("build_articles_sched", ROOT / "scripts" / "build-articles.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ba = _load()
ART = """---
slug: "{slug}"
title: "{slug} 標題"
subtitle: "副標"
lede: "摘要"
competition: "nba"
topic: "nba-guide"
type: "feature"
date: "{date}"
---

內文第一段，連到[{other}那篇](/articles/{other}/)。
"""


class ScheduledPublishTests(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        for slug, date, other in (("live-one", "2026-12-01", "later-one"), ("later-one", "2027-01-05", "live-one")):
            d = self.tmp / "articles" / slug
            d.mkdir(parents=True)
            (d / "index.md").write_text(ART.format(slug=slug, date=date, other=other), encoding="utf-8")
        self.pub = self.tmp / "public-basketball"

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _build(self, as_of):
        with mock.patch.object(ba, "ROOT", self.tmp), mock.patch.object(ba, "SRC", self.tmp / "articles"), \
                mock.patch.object(ba, "OUT", self.tmp / "public" / "articles"), \
                contextlib.redirect_stdout(io.StringIO()):
            ba.build(as_of=as_of)

    def _surfaces(self):
        return {n: (self.pub / n).read_text(encoding="utf-8")
                for n in ("index.html", "articles/index.html", "sitemap.xml", "feed.xml", "llms.txt",
                          "articles/live-one/index.html")}

    def test_future_article_is_nowhere_and_links_to_it_become_text(self):
        self._build("2027-01-04")
        self.assertFalse((self.pub / "articles" / "later-one").exists())
        for name, html in self._surfaces().items():
            self.assertNotIn("/articles/later-one/", html, name)
        self.assertIn("later-one那篇", self._surfaces()["articles/live-one/index.html"])

    def test_goes_live_on_the_day(self):
        self._build("2027-01-05")
        self.assertTrue((self.pub / "articles" / "later-one" / "index.html").exists())
        for name, html in self._surfaces().items():
            self.assertIn("/articles/later-one/", html, name)

    def test_full_preview_output_is_removed_by_the_next_dated_build(self):
        """CI 先跑測試（會產出全部文章）再正式重建；提早產出的頁必須被清掉，不能跟著部署。"""
        self._build("9999-12-31")
        self.assertTrue((self.pub / "articles" / "later-one").exists())
        self._build("2027-01-04")
        self.assertFalse((self.pub / "articles" / "later-one").exists())

    def test_as_of_override_and_bad_values(self):
        with mock.patch.dict(os.environ, {"ARTICLES_AS_OF": "2027-02-01"}):
            self.assertEqual(ba.build_as_of(), "2027-02-01")
        with mock.patch.dict(os.environ, {"ARTICLES_AS_OF": "tomorrow"}), self.assertRaises(ValueError):
            ba.build_as_of()
        self.assertFalse(ba.is_scheduled({}, "2026-12-28"))
        self.assertFalse(ba.is_scheduled({"date": "2026-12-28"}, "2026-12-28"))


if __name__ == "__main__":
    unittest.main()
