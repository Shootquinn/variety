#!/usr/bin/python3
# -*- Mode: Python; coding: utf-8; indent-tabs-mode: nil; tab-width: 4 -*-
### BEGIN LICENSE
# Copyright (c) 2012, Peter Levi <peterlevi@peterlevi.com>
# This program is free software: you can redistribute it and/or modify it
# under the terms of the GNU General Public License version 3, as published
# by the Free Software Foundation.
#
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranties of
# MERCHANTABILITY, SATISFACTORY QUALITY, or FITNESS FOR A PARTICULAR
# PURPOSE.  See the GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along
# with this program.  If not, see <http://www.gnu.org/licenses/>.
### END LICENSE

import os
import unittest
from unittest import mock
from urllib.parse import urlencode

import variety.plugins.builtin.downloaders.APODDownloader as apod
from tests.TestDownloader import get_plugin_downloader, test_download_one_for
from variety.plugins.builtin.downloaders.APODDownloader import APODDownloader, _strip_html

MODULE = "variety.plugins.builtin.downloaders.APODDownloader"


def _item(day, media_type="image", hdurl=True):
    return {
        "date": "2026-11-%02d" % day,
        "title": "Title %d" % day,
        "permalink": "https://science.nasa.gov/image-article/apod-%d/" % day,
        "media_type": media_type,
        "explanation": "<strong>Explanation:</strong> Text %d" % day,
        "credit": "Image Credit &amp; Copyright: <a href='#'>Someone</a>",
        "hdurl": "https://assets.science.nasa.gov/x/pic%%20%d.jpg?w=0&h=0" % day if hdurl else "",
    }


class TestAPODDownloaderOffline(unittest.TestCase):
    def setUp(self):
        self.dl = APODDownloader()
        self.dl.get_variety = lambda: None

    def test_fill_queue_keeps_latest_first_and_skips_non_images(self):
        latest = [_item(d) for d in (11, 10, 9, 8)] + [_item(7, media_type="video")]
        older = [_item(1), _item(2, hdurl=False)]
        with mock.patch(MODULE + ".Util.fetch_json", side_effect=[latest, older]) as fetch:
            with mock.patch(MODULE + ".urlencode", wraps=urlencode) as encode:
                queue = self.dl.fill_queue()
        self.assertEqual(encode.call_args_list[0], mock.call({"page": 1, "per_page": 25}))
        self.assertEqual(fetch.call_args_list[0], mock.call(apod.API_URL + "?page=1&per_page=25"))
        self.assertEqual(queue[:3], latest[:3])
        self.assertCountEqual(queue[3:], [latest[3], older[0]])

    def test_fill_queue_survives_older_page_failure(self):
        with mock.patch(MODULE + ".Util.fetch_json", side_effect=[[_item(11)], Exception("boom")]):
            queue = self.dl.fill_queue()
        self.assertEqual(len(queue), 1)

    def test_item_metadata(self):
        self.assertEqual(
            apod._item_metadata(_item(11)),
            {"headline": "Title 11", "description": "Text 11", "author": "Someone"},
        )
        self.assertEqual(
            apod._item_metadata({"title": "T", "explanation": "", "copyright": "Credit: X"}),
            {"headline": "T", "author": "X"},
        )

    def test_item_filename(self):
        self.assertEqual(apod._item_filename(_item(11)), "2026-11-11_pic 11.jpg")
        self.assertEqual(apod._item_filename({"hdurl": "https://x.org/a.jpg"}), "a.jpg")
        self.assertIsNone(apod._item_filename({"hdurl": "https://x.org/dir/"}))

    def test_strip_html(self):
        self.assertIsNone(_strip_html(None))
        self.assertEqual(_strip_html("NASA, ESA", r"^Credit:\s*"), "NASA, ESA")

    # The explanation strings below are cut from real API items (dates in the comments).
    @staticmethod
    def _description(html):
        return apod._item_metadata({"explanation": html}).get("description")

    def test_description_drops_tomorrow_line(self):
        cases = [
            # 2026-12-30
            (
                "<strong>Explanation:</strong> with limited interference from moonlight."
                "<br><br><strong>Tomorrow's picture:</strong> 2026 Launch Wrapped",
                "with limited interference from moonlight.",
            ),
            # 2026-12-11
            (
                '<a href="#">12 spike diffraction</a> pattern.<br><br>'
                "<strong>Tomorrow's picture: </strong>family portrait<br><br>"
                '<a href="///Users/jtbonnel/Desktop/apodT/ap261210.html"></a>',
                "12 spike diffraction pattern.",
            ),
            # 2026-12-25
            (
                "wings of the Celestial Snow Angel. <br><br>"
                "<strong>Tomorrow's image:</strong> nuit étoilée",
                "wings of the Celestial Snow Angel.",
            ),
            # 2026-12-08
            (
                '<a href="#">supernovas</a>.<br><br><strong>Tomorrow:</strong> Gaia planets',
                "supernovas.",
            ),
            # 2026-12-07
            (
                "with Andromeda.<br><br><strong>Tomorrow's Picture:</strong> Roman Sees<br><br>",
                "with Andromeda.",
            ),
            # 2026-12-20: "Tomorrow" in the text itself stays
            (
                '<a href="#">June solstice</a>. Tomorrow is the <a href="#">December solstice</a>,',
                "June solstice. Tomorrow is the December solstice,",
            ),
        ]
        for html, expected in cases:
            self.assertEqual(self._description(html), expected)

    def test_description_has_no_space_before_punctuation_after_tag(self):
        cases = [
            # 2026-12-14
            ('much smaller: <a href="#">Thor\'s Helmet</a>.', "much smaller: Thor's Helmet."),
            # 2026-12-16
            (
                'cultures. <a href="#">What creature do you see</a>?',
                "cultures. What creature do you see?",
            ),
            # 2026-12-25
            ('(<a href="#">S106</a>), observed in', "(S106), observed in"),
            # 2026-12-22
            ("That’s <a href='#'>parallax</a>!", "That’s parallax!"),
            # 2026-12-09
            ("with the <a href='#'>astrometry method</a>:", "with the astrometry method:"),
        ]
        for html, expected in cases:
            self.assertEqual(self._description(html), expected)

    def test_description_keeps_spaces_between_words(self):
        cases = [
            # 2026-12-21
            (
                'Have you heard of<a href="#"> island universes</a>?',
                "Have you heard of island universes?",
            ),
            # 2026-12-08
            (
                '<a href="#">NASA</a>\'s new <a href="#">Nancy Grace Roman Space Telescope</a>',
                "NASA's new Nancy Grace Roman Space Telescope",
            ),
            # 2026-12-27
            (
                '<a href="#">Geminids 2026</a><br><strong>Jigsaw Challenge:</strong> '
                '<a href="#">Astronomy Puzzle of the Day</a>',
                "Geminids 2026 Jigsaw Challenge: Astronomy Puzzle of the Day",
            ),
        ]
        for html, expected in cases:
            self.assertEqual(self._description(html), expected)


@unittest.skipIf(
    os.getenv("SKIP_DOWNLOADER_TESTS"), "Skipping downloader tests (SKIP_DOWNLOADER_TESTS is set)"
)
class TestAPODDownloader(unittest.TestCase):
    def test_download_one(self):
        dl = get_plugin_downloader("APODDownloader")
        test_download_one_for(self, dl)


if __name__ == "__main__":
    unittest.main()
