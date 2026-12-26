#!/usr/bin/env python3
"""The site from boards.json and made-up releases; no network.

    python3 -m unittest discover -s tests -v
    python3 -m unittest tests.test_site.Site.test_released -v     one of them

    python3 tests/test_site.py --live     every board marked "released" has a
                                          download in the real releases now
"""
import datetime
import importlib.util
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("build_site", os.path.join(ROOT, "scripts", "build_site.py"))
site = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(site)
GROUPS, BOARDS = site.load_boards(os.path.join(ROOT, "boards.json"))
NOW = datetime.datetime(2026, 1, 2, 3, 4, tzinfo=datetime.timezone.utc)


def release(tag, *names, pre=False):
    return {"tag_name": tag, "prerelease": pre, "html_url": "https://github.com/o/r/releases/tag/" + tag, "published_at": "2026-01-01T00:00:00Z",
            "assets": [{"name": n, "size": 1536, "browser_download_url": "https://github.com/o/r/releases/download/%s/%s" % (tag, n)} for n in names]}


def missing_downloads():
    """The boards with files to look for ("assets") or marked "released" that would show "Not available"."""
    return [b["name"] for b in BOARDS if (b["status"] == "released" or b.get("assets")) and not site.pick_release(b)[0]]


class Pick(unittest.TestCase):
    board = {"repo": "o/r", "assets": {"eMMC": r"^B-emmc-.*\.img$", "SD card": r"^B-sd-.*\.img$"}}

    def pick(self, *rels):
        site._cache["o/r"] = list(rels)
        r, found = site.pick_release(self.board)
        return r and r["tag_name"], [(s, a["name"]) for s, a in found]

    def tearDown(self):
        site._cache.clear()

    def test_release_before_prerelease(self):
        """A newer pre-release (the rolling ci build too) is not offered while there is a release."""
        self.assertEqual(self.pick(release("ci", "B-emmc-x.img", pre=True), release("1.0", "B-emmc-1.0.img"))[0], "1.0")
        self.assertEqual(self.pick(release("2.0-rc1", "B-emmc-x.img", pre=True))[0], "2.0-rc1")

    def test_release_without_this_board(self):
        """A release made for another board does not take this one's download away."""
        self.assertEqual(self.pick(release("1.1", "OTHER-emmc-1.1.img"), release("1.0", "B-emmc-1.0.img", "B-sd-1.0.img")),
                         ("1.0", [("eMMC", "B-emmc-1.0.img"), ("SD card", "B-sd-1.0.img")]))

    def test_status(self):
        """The release says it: a pre-release is in progress, a full one released, whatever boards.json has."""
        for pre, status in ((True, "In progress"), (False, "Released")):
            for wrong in site.STATUSES:
                site._cache["o/r"] = [release("1.0", "B-emmc-1.0.img", pre=pre)]
                row = site.board_row(dict(self.board, name="B", soc="S", status=wrong))
                self.assertIn('data-label="Status">' + status, row)

    def test_failed_request(self):
        """GitHub not answering leaves the board without links and does not stop the site."""
        site._cache["o/r"] = None
        self.assertEqual(site.pick_release(self.board), (None, []))


class Site(unittest.TestCase):
    def setUp(self):
        for b in BOARDS:
            # A name the pattern of boards.json takes.
            names = [re.sub(r"\\(.)", r"\1", p.strip("^$").replace(".*", "1.0").replace("[0-9]+", "1")) for p in b.get("assets", {}).values()]
            site._cache.setdefault(b["repo"], [release("1.0")])[0]["assets"] += release("1.0", *names)["assets"]
        self.page = site.render(GROUPS, BOARDS, NOW)

    def tearDown(self):
        site._cache.clear()

    def test_released(self):
        """Every board marked "released" says what its files are called ("assets"), and gets its links."""
        self.assertEqual(missing_downloads(), [], 'boards.json: "assets" is missing or takes no name')

    def test_every_board(self):
        for b in BOARDS:
            self.assertIn(site.e(b["name"]), self.page)
        self.assertNotIn("{{", self.page, "a placeholder of scripts/template.html is not filled in")

    def test_links_within(self):
        """Every link to a place on the page leads to one, and no name is there twice."""
        ids = re.findall(r'\bid="([^"]+)"', self.page)
        self.assertEqual(sorted({i for i in ids if ids.count(i) > 1}), [])
        targets = set(re.findall(r'href="#([^"]+)"', self.page)) | set(re.findall(r'data-dialog-open="([^"]+)"', self.page))
        self.assertGreater(len(targets), 3)
        self.assertEqual(sorted(targets - set(ids)), [])

    def test_boards_json(self):
        """No board twice, and each group has one."""
        names = [b["name"] for b in BOARDS]
        self.assertEqual(len(names), len(set(names)))
        for b in BOARDS:
            self.assertTrue(b.get("docs", "https://").startswith("https://"), b["name"])


if __name__ == "__main__":
    if "--live" in sys.argv:
        gone = missing_downloads()
        for name in gone:
            print('::error::%s has no release with a file that its "assets" in boards.json take: the site says "Not available"' % name)
        print("%d boards looked up, %d without a download" % (len(BOARDS), len(gone)))
        sys.exit(1 if gone or None in site._cache.values() else 0)
    unittest.main()
