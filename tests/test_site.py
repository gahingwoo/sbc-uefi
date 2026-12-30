#!/usr/bin/env python3
"""The site from boards.json and made-up releases; no network.

    python3 -m unittest discover -s tests -v
    python3 -m unittest tests.test_site.Site.test_released -v     one of them

    python3 tests/test_site.py --live     every board marked "released" has a
                                          download in the real releases now, and
                                          windows.toml still agrees with them
    python3 tests/test_site.py --links    every link of the built site/ answers
"""
import datetime
import importlib.util
import json
import os
import re
import sys
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("build_site", os.path.join(ROOT, "scripts", "build_site.py"))
site = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(site)
GROUPS, BOARDS = site.load_boards(os.path.join(ROOT, "boards.json"))
win = site.windows_pages
WINDOWS = win.load()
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
        """The release says it: a pre-release or a full one, whatever boards.json has."""
        for pre, status in ((True, "Pre-release"), (False, "Released")):
            for wrong in site.STATUSES:
                site._cache["o/r"] = [release("1.0", "B-emmc-1.0.img", pre=pre)]
                cells = site.board_row(dict(self.board, name="B", soc="S", status=wrong), win.Page(WINDOWS, "en", site.size))
                self.assertTrue(cells[2].startswith(status), cells[2])

    def test_failed_request(self):
        """GitHub not answering leaves the board without links and does not stop the site."""
        site._cache["o/r"] = None
        self.assertEqual(site.pick_release(self.board), (None, []))


def a_name(pattern):
    """A file name that the pattern takes."""
    for regex, text in ((".*", "1.0"), ("[0-9.]+", "1.0"), ("[^-]*", "1.0")):
        pattern = pattern.replace(regex, text)
    return re.sub(r"\\(.)", r"\1", pattern.strip("^$"))


def offline(url):
    """What the generator reads besides the releases."""
    if url == win.STATUS_URL:
        with open(os.path.join(ROOT, "scripts", "woa-status.toml"), encoding="utf-8") as f:
            return f.read()
    raise AssertionError("no answer made up for " + url)


class Doc(HTMLParser):
    """The ids and links of a page, and whether its tags are closed in order."""
    VOID = {"meta", "link", "img", "br", "input", "hr"}

    def __init__(self, text):
        super().__init__()
        self.ids, self.links, self.open, self.bad, self.headings = [], [], [], [], []
        self.feed(text)
        self.bad += self.open

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag not in self.VOID:
            self.open.append(tag)
        if a.get("id"):
            self.ids.append(a["id"])
        self.links += [a[k] for k in ("href", "src") if a.get(k)]
        if tag == "h1":
            self.headings.append(tag)

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        if not self.open or self.open.pop() != tag:
            self.bad.append("/" + tag)


class Site(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        site._cache.clear()
        wanted = [(b["repo"], a_name(p)) for b in BOARDS for p in b.get("assets", {}).values()]
        wanted += [(WINDOWS["firmware"][b["firmware"]]["repo"], a_name(p)) for b in WINDOWS["boards"] for p in win.patterns(WINDOWS, b).values()]
        wanted.append((WINDOWS["drivers"]["repo"], a_name(WINDOWS["drivers"]["image"])))
        for repo, name in wanted:
            rel = site._cache.setdefault(repo, [release("1.0")])[0]
            if name not in [a["name"] for a in rel["assets"]]:
                rel["assets"] += release("1.0", name)["assets"]
        cls.missing = missing_downloads()
        cls.out, cls.src = site.render(GROUPS, BOARDS, WINDOWS, NOW, offline)
        site._cache.clear()
        cls.page = cls.out["index.html"]
        cls.html = {"/" + n.removesuffix("index.html"): t for n, t in cls.out.items() if n.endswith(".html") and n != "404.html"}
        cls.docs = {path: Doc(text) for path, text in cls.html.items()}

    def test_released(self):
        """Every board marked "released" says what its files are called ("assets"), and gets its links."""
        self.assertEqual(self.missing, [], 'boards.json: "assets" is missing or takes no name')

    def test_every_board(self):
        for b in BOARDS:
            self.assertIn(site.e(b["name"]), self.page)

    def test_every_page(self):
        """One page per board and language, one overview and one front page per language; nothing left to fill in."""
        self.assertEqual(len(self.html), 2 * (3 + len(WINDOWS["boards"])))
        self.assertEqual(self.src.warnings, [])
        for path, text in self.html.items():
            self.assertNotIn("{{", text, path + ": a placeholder of scripts/template.html is not filled in")
            self.assertEqual(re.findall(r"\{\w+\}", text), [], path + ": a word in {} is not filled in")
            self.assertEqual(re.findall("[\u2013\u2014]", text), [], path + ": no dashes in texts")
            self.assertEqual(self.docs[path].bad, [], path + ": tags not closed in order")
            # one h1 for the page, one for each dialog (the language dialog, and the checksums on the front page)
            self.assertEqual(len(self.docs[path].headings), 1 + text.count('class="pf-v6-c-modal-box__title"'), path)

    def test_head(self):
        """Titles and descriptions differ, and each page names itself and its twin."""
        for what in (r"<title>(.*?)</title>", r'<meta name="description" content="(.*?)"', r'<link rel="canonical" href="(.*?)"'):
            found = [re.findall(what, t) for t in self.html.values()]
            self.assertTrue(all(len(f) == 1 for f in found))
            self.assertEqual(len({f[0] for f in found}), len(self.html))
        for path, text in self.html.items():
            self.assertIn('<link rel="canonical" href="%s">' % (win.SITE + path), text)
            twins = re.findall(r'rel="alternate" hreflang="[^"]+" href="([^"]+)"', text)
            self.assertEqual(len(twins), 3)
            for t in twins:
                self.assertIn(t.removeprefix(win.SITE), self.html)
            for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', text):
                json.loads(block)

    def test_never_works_on_a_board_we_have_not_run(self):
        for b in WINDOWS["boards"]:
            if b["support"] == "supported":
                continue
            en, zh = (self.html["%s/windows/%s/" % (base, b["slug"])] for base in ("", "/zh"))
            self.assertIn('data-label="Status"><div>', en)
            self.assertNotRegex(en, r'data-label="Status"><div>(Works|Partly)')
            self.assertNotRegex(zh, r'data-label="状态"><div>(能用|部分能用)')
            self.assertIn(WINDOWS["support"][b["support"]]["name"][0], en)

    def test_links_within(self):
        """Every link to a place or a page of the site leads to one, and no name is there twice."""
        for path, doc in self.docs.items():
            self.assertEqual(sorted({i for i in doc.ids if doc.ids.count(i) > 1}), [], path)
            for link in doc.links:
                page, _, anchor = link.partition("#")
                if page.startswith(win.SITE):
                    page = page.removeprefix(win.SITE)
                if page and (not page.startswith("/") or "." in page.rsplit("/", 1)[1]):
                    continue
                self.assertIn(page or path, self.docs, "%s: %s" % (path, link))
                if anchor:
                    self.assertIn(anchor, self.docs[page or path].ids, "%s: %s" % (path, link))
        opened = set(re.findall(r'data-dialog-open="([^"]+)"', self.page))
        self.assertEqual(sorted(opened - set(self.docs["/"].ids)), [])

    def test_both_languages(self):
        """Every page has its twin in the other language, which links back, and says its own language."""
        for path, text in self.html.items():
            zh = path.startswith("/zh/")
            twin = path[3:] if zh else "/zh" + path
            self.assertIn(twin, self.html, path + " has no counterpart")
            self.assertIn('<html lang="%s">' % ("zh-Hans" if zh else "en"), text)
            self.assertIn('<meta property="og:locale" content="%s">' % ("zh_CN" if zh else "en_US"), text)
            # The masthead button names the current language and is a link to the twin; the dialog lists both.
            self.assertIn('id="lang-open" href="%s" aria-haspopup="dialog" aria-label="%s: %s"' % (twin, "显示语言" if zh else "Display language", "简体中文" if zh else "English"), text,
                          path + ": no language button leading to the counterpart")
            self.assertRegex(text, r'data-current data-href="%s" lang="%s"' % (path, "zh-Hans" if zh else "en"))
            self.assertIn('data-href="%s" lang="%s"' % (twin, "en" if zh else "zh-Hans"), text)
            self.assertEqual(text.count('id="lang-dialog"'), 1)
            self.assertIn('<link rel="alternate" hreflang="x-default" href="%s">' % (win.SITE + (twin if zh else path)), text)
            if zh:
                # no English words of the shell or of the board rows are left
                visible = re.sub(r"<(script|style)\b.*?</\1>|<[^>]+>", " ", text, flags=re.S)
                for word in ("Released", "Pre-release", "Not available", "None yet", "Download", "Checksums", "Skip to content", "On this page"):
                    self.assertNotIn(word, visible, "%s: %r is not translated" % (path, word))
                self.assertNotRegex(re.sub(r'<a [^>]*id="lang-open"[^>]*>', "", text), r'(?<!-)href="/(windows/|docs/|#)', path + ": a link into the English site")
            else:
                self.assertNotRegex(text, r'href="/zh/(?!.*hreflang)[^"]*"[^>]*class="pf-v6-c-nav__link', path)

    def test_documentation_page(self):
        """/docs/ has every project of docs.toml once with the language of its documentation; the old #docs address leads there."""
        groups = site.load_docs(WINDOWS)
        names = [x["link"] for g in groups for x in g["entries"]]
        self.assertEqual(len(names), len(set(names)))
        for path, lang in (("/docs/", "en"), ("/zh/docs/", "zh")):
            whole = self.html[path]
            text = whole.split('class="page-content"')[1].split("<footer")[0]  # the footer links to some of them too
            for g in groups:
                for x in g["entries"]:
                    zh = x.get("zh")
                    self.assertEqual(text.count('>%s</a>' % x["link"]), 1, path + " " + x["link"])
                    full = zh and "what" not in zh
                    main = zh["url"] if lang == "zh" and full else x["url"]
                    self.assertIn('<a href="%s">%s</a>' % (main, x["link"]), text)
                    if zh:
                        self.assertIn(zh["url"], text)
                    self.assertIn(site.e(x["text"][lang == "zh"]), text)
            lines = re.findall(r"<br>([^<]*(?:<a [^>]*>[^<]*</a>[^<]*)*)</span>", text)
            self.assertEqual(len(lines), len(names), path + ": every entry says which language it is in")
            self.assertIn("仅英文" if lang == "zh" else "English only", text)
            self.assertNotIn("（英文）", whole)
            self.assertIn('href="%s/docs/" class="pf-v6-c-nav__link pf-m-current"' % ("/zh" if lang == "zh" else ""), whole)
        for path in ("/", "/zh/"):
            self.assertIn("location.hash === '#docs'", self.html[path])
            self.assertIn("location.replace('%sdocs/')" % path, self.html[path])
            self.assertIn('id="docs"', self.html[path])
        self.assertNotIn("#docs", self.html["/windows/"])

    def test_links_stay_in_the_language(self):
        """From a Chinese page, the site's own links lead to Chinese pages."""
        for path, doc in self.docs.items():
            for link in doc.links:
                page = link.removeprefix(win.SITE)
                if path.startswith("/zh/") and page.startswith("/") and "." not in page.rsplit("/", 1)[1]:
                    self.assertTrue(page.startswith("/zh/") or page == path[3:], "%s: %s" % (path, link))

    def test_not_found_page(self):
        """404.html has both languages for site.js to choose from, and is not in the sitemap."""
        text = self.out["404.html"]
        for lang, (en, zh) in (("en", WINDOWS["t"]["nf_title"]),):
            self.assertIn(en, text)
            self.assertIn(zh, text)
        self.assertEqual(len(re.findall(r"data-notfound=", text)), 2)
        self.assertIn('content="noindex"', text)
        self.assertNotIn("404", self.out["sitemap.xml"])

    def test_script_words_from_the_page(self):
        """site.js has no words of its own: the dialog's buttons carry them."""
        with open(os.path.join(ROOT, "scripts", "site.js"), encoding="utf-8") as f:
            self.assertEqual(re.findall(r"""textContent\s*=\s*'[A-Za-z ]+'""", f.read()), [])
        site._sums["https://example.org/SHA256SUMS.txt"] = ("sums-0", release("1.0"), "abc  file")
        try:
            for lang, word in (("en", "Copied"), ("zh", "已复制")):
                self.assertIn('data-copied="%s"' % word, site.render_dialogs(win.Page(WINDOWS, lang, site.size)))
        finally:
            site._sums.clear()

    def test_sitemap(self):
        found = re.findall(r"<loc>(.*?)</loc>", self.out["sitemap.xml"])
        self.assertEqual(sorted(found), sorted(win.SITE + p for p in self.html))
        for loc in re.findall(r"<url>(.*?)</url>", self.out["sitemap.xml"]):
            self.assertEqual(len(re.findall(r"<xhtml:link ", loc)), 2)
        self.assertIn(win.SITE + "/sitemap.xml", self.out["robots.txt"])

    def test_boards_json(self):
        """No board twice, and each group has one."""
        names = [b["name"] for b in BOARDS]
        self.assertEqual(len(names), len(set(names)))
        slugs = [b["slug"] for b in WINDOWS["boards"]]
        for b in BOARDS:
            self.assertTrue(b.get("docs", "https://").startswith("https://"), b["name"])
            self.assertIn(b.get("windows", slugs[0]), slugs)


class Texts(unittest.TestCase):
    """The texts of both languages: nothing without a translation."""

    def pairs(self):
        yield from WINDOWS["t"].items()
        yield from (("storage." + k, v) for k, v in WINDOWS["storage"].items())
        for b in WINDOWS["boards"]:
            for n in b.get("notes", []):
                yield b["slug"] + ".notes", n
        for k, v in WINDOWS["support"].items():
            yield "support." + k, v["name"]
            yield "support." + k + ".means", v["means"]
        for b in BOARDS:
            if b.get("notes"):
                yield b["name"] + ".notes", b["notes"]

    def test_both_filled_in(self):
        cjk = re.compile("[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]")
        for key, (en, zh) in self.pairs():
            self.assertTrue(en.strip() and zh.strip(), key)
            self.assertEqual(sorted(re.findall(r"\{\w+\}", en)), sorted(re.findall(r"\{\w+\}", zh)), key + ": different {names}")
            self.assertEqual(re.findall("[\u2013\u2014]", en + zh), [], key + ": no dashes")
            if key != "other_language":  # the name of the other language
                self.assertIsNone(cjk.search(en), key + ": Chinese in the English text")
            # A text that is only names, numbers or one link needs no Chinese; one with English words does.
            words = re.sub(r"`[^`]*`", "", re.sub(r"\]\([^)]*\)", "]", en))
            if key not in WINDOWS["same"] and not key.startswith(("support.", "storage.")) and re.search(r"\b[a-z]{2,}\s+[a-z]{2,}\b", words):
                self.assertTrue(cjk.search(zh), key + ": the Chinese text has no Chinese in it")

    def test_listed_as_same_are_the_same(self):
        for key in WINDOWS["same"]:
            self.assertEqual(*WINDOWS["t"][key], key)

    def test_names_of_boards_json_known(self):
        for b in BOARDS:
            self.assertIn("g_" + site.slug(b["group"]), WINDOWS["t"], b["group"] + ": no name for the group in texts.toml")
            for storage in b.get("assets", {}):
                self.assertIn(storage, WINDOWS["storage"], storage + ": no label in texts.toml [storage]")

    def test_templates_use_known_words(self):
        with open(os.path.join(ROOT, "scripts", "template.html"), encoding="utf-8") as f:
            for key in re.findall(r"\{\{t:(\w+)\}\}", f.read()):
                self.assertIn(key, WINDOWS["t"], key)


class Fallback(unittest.TestCase):
    """GitHub does not answer: the pages are there with the fixed release, and a --strict build knows."""

    def test_no_answer(self):
        def nothing(url):
            raise OSError("no network")
        src = win.Sources(WINDOWS, lambda b: (None, []), nothing)
        pages = win.pages(WINDOWS, src, site.size)
        self.assertEqual(len(pages), 2 * (1 + len(WINDOWS["boards"])))  # the front pages are not made here
        self.assertEqual(src.failed, [win.STATUS_URL])
        for b in WINDOWS["boards"]:
            fb = WINDOWS["firmware"][b["firmware"]]["fallback"]
            for (_, a), p in zip(src.firmware(b)[1], win.patterns(WINDOWS, b).values()):
                self.assertRegex(a["name"], p)
                self.assertIn(fb["tag"], a["browser_download_url"])

    def test_npu_from_the_release(self):
        """FEATURES.json of the release decides, found by file name."""
        b = next(b for b in WINDOWS["boards"] if b["slug"] == "mixtile-blade-3")
        name = a_name(win.patterns(WINDOWS, b)["blade3"])
        text = json.dumps({"boards": {"other-key": {"features": {"npu": {"built": True, "defaultMHz": 1000}}, "images": [{"file": name, "sha256": "ab"}]}}})
        rel = release("9", name, "FEATURES.json")
        src = win.Sources(WINDOWS, lambda x: (rel, [("blade3", rel["assets"][0])]), lambda url: text)
        f = win.facts(WINDOWS, b, src, None)
        self.assertEqual((f["npu"], f["files"][0][2], len(src.warnings)), (1000, "ab", 1))


def answers(url, method="HEAD", tries=3):
    req = urllib.request.Request(url, method=method, headers={"User-Agent": "sbc-uefi-site"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as ex:
        if ex.code == 429 and tries:  # GitHub: too many at once
            time.sleep(min(int(ex.headers.get("Retry-After") or 20), 90))
            return answers(url, method, tries - 1)
        if method == "HEAD" and ex.code in (403, 405, 429):
            return answers(url, "GET", tries)
        return ex.code
    except OSError as ex:
        return str(ex)


def report(problems):
    for p in problems:
        print("::error::" + p)
    return len(problems)


def live():
    """What the releases and woa-rockchip say now, against boards.json and windows.toml."""
    bad = ['%s has no release with a file that its "assets" in boards.json take: the site says "Not available"' % n for n in missing_downloads()]
    src = win.Sources(WINDOWS, site.pick_release)
    status, drv = src.status(), src.drivers()
    urls = [drv[1]["browser_download_url"]]
    for b in WINDOWS["boards"]:
        f = win.facts(WINDOWS, b, src, status)
        urls += [a["browser_download_url"] for _, a, _ in f["files"]]
        # The fixed release has to stay there as well.
        fw = WINDOWS["firmware"][b["firmware"]]
        urls += [a["browser_download_url"] for _, a in win.fallback(fw["fallback"], fw["repo"], [
            (n, x.replace("{image}", n)) for n in win.files(b) for x in fw["fallback"]["files"]])[1]]
    bad += src.warnings
    # The table of RK3588 boards in docs/other-boards.md of woa-rockchip: | name | chip | GPU | video | NPU | USB 2.0 | Ethernet |
    readme = win.fetch("https://raw.githubusercontent.com/gahingwoo/woa-rockchip/main/docs/other-boards.md")
    ours = {b["name"]: b for b in WINDOWS["boards"] if not b.get("status")}
    rows = {r[0]: r for r in ([c.strip() for c in line.strip("| \n").split("|")] for line in readme.splitlines()) if len(r) == 7 and r[1].startswith("RK3588")}
    ethernet = {"gmac": "worproject's driver", "pcie": "the network chip maker's driver", "none": "no port"}
    for name in sorted(set(rows) ^ set(ours)):
        bad.append("%s is only in %s" % (name, "docs/other-boards.md of woa-rockchip" if name in rows else "windows.toml"))
    for name in set(rows) & set(ours):
        b, r = ours[name], rows[name]
        if (r[1], r[4], r[6]) != (b["chip"], "driver" if "npu_mhz" in b else "-", ethernet[b["ethernet"]]):
            bad.append("%s: windows.toml and docs/other-boards.md of woa-rockchip differ: %s" % (name, r))
    urls = sorted(set(urls))
    with ThreadPoolExecutor(8) as pool:
        bad += ["%s: %s" % (u, a) for u, a in zip(urls, pool.map(answers, urls)) if a != 200]
    n = report(bad)
    print("%d and %d boards and %d files looked up, %d problems" % (len(BOARDS), len(WINDOWS["boards"]), len(urls), n))
    return n or None in site._cache.values()


def links():
    """Every address in the built site/, other sites' too."""
    urls = {}
    for folder, _, names in os.walk(os.path.join(ROOT, "site")):
        for name in names:
            if name.endswith(".html"):
                path = os.path.join(folder, name)
                with open(path, encoding="utf-8") as f:
                    for link in Doc(f.read()).links:
                        if link.startswith("https://") and not link.startswith(win.SITE):
                            urls.setdefault(link.split("#")[0], os.path.relpath(path, ROOT))
    with ThreadPoolExecutor(6) as pool:
        got = list(zip(urls, pool.map(answers, urls)))
    n = report(["%s: %s (in %s)" % (u, a, urls[u]) for u, a in got if a != 200])
    print("%d links looked up, %d problems" % (len(urls), n))
    return n


if __name__ == "__main__":
    if "--live" in sys.argv:
        sys.exit(1 if live() else 0)
    if "--links" in sys.argv:
        sys.exit(1 if links() else 0)
    unittest.main()
