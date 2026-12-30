#!/usr/bin/env python3
"""Render site/ from boards.json, windows.toml and the latest GitHub releases.

The front page is made here, the pages below /windows/ in windows_pages.py.
Both go into the frame of template.html.

Python standard library only. Uses GITHUB_TOKEN when set. A missing release
or a failed API call leaves the board without links; an invalid boards.json
fails the build.
"""
import datetime
import hashlib
import html
import json
import os
import re
import shutil
import sys
import tomllib
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import windows_pages  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.environ.get("GITHUB_API_URL", "https://api.github.com")
STATUSES = ("released", "pre-release")


def fail(msg):
    sys.exit("boards.json: " + msg)


def load_boards(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        fail(str(e))
    groups = data.get("groups")
    boards = data.get("boards")
    if not isinstance(groups, list) or not isinstance(boards, list):
        fail("needs a 'groups' list and a 'boards' list")
    for i, b in enumerate(boards):
        where = "board %d (%s)" % (i, b.get("name", "?"))
        for key in ("name", "group", "soc", "repo", "status"):
            if not isinstance(b.get(key), str) or not b[key]:
                fail("%s: missing '%s'" % (where, key))
        if b["group"] not in groups:
            fail("%s: group '%s' not in groups" % (where, b["group"]))
        if b["status"] not in STATUSES:
            fail("%s: status must be one of %s" % (where, ", ".join(STATUSES)))
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", b["repo"]):
            fail("%s: repo must be owner/name" % where)
        notes = b.get("notes")
        if notes is not None and not (isinstance(notes, list) and len(notes) == 2 and all(isinstance(x, str) and x for x in notes)):
            fail('%s: "notes" is ["English", "Chinese"]' % where)
        if not isinstance(b.get("os", []), list):
            fail("%s: 'os' must be a list" % where)
        if not re.fullmatch(r"[a-z0-9-]*", b.get("windows", "")):
            fail("%s: 'windows' must be a slug of windows.toml" % where)
        assets = b.get("assets", {})
        if not isinstance(assets, dict):
            fail("%s: 'assets' must map storage to a regex" % where)
        for storage, pattern in assets.items():
            try:
                re.compile(pattern)
            except (re.error, TypeError) as e:
                fail("%s: bad regex for %s: %s" % (where, storage, e))
    return groups, boards


def api_get(path):
    req = urllib.request.Request(API + path, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "sbc-uefi-site",
    })
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


_cache = {}


def releases(repo):
    if repo not in _cache:
        try:
            rel = api_get("/repos/%s/releases?per_page=30" % repo)
            _cache[repo] = [r for r in rel if not r.get("draft")]
        except Exception as e:  # network, HTTP, JSON: render without links
            print("warning: %s: %s" % (repo, e), file=sys.stderr)
            _cache[repo] = None
    return _cache[repo]


def pick_release(board):
    """Newest full release with an image for this board, else newest pre-release."""
    patterns = board.get("assets", {})
    if not patterns:
        return None, []
    rels = releases(board["repo"])
    if not rels:
        return None, []
    for want_pre in (False, True):
        for r in rels:
            if bool(r.get("prerelease")) != want_pre:
                continue
            found = []
            for storage, pattern in patterns.items():
                for a in r.get("assets", []):
                    if re.search(pattern, a["name"]):
                        found.append((storage, a))
            if found:
                return r, found
    return None, []


def size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            fmt = "%d&nbsp;%s" if unit == "B" else "%.1f&nbsp;%s"
            return fmt % (n, unit)
        n /= 1024.0


def e(s):
    return html.escape(str(s), quote=True)


_sums = {}


def sums_dialog(rel, asset):
    """Register the release's SHA256SUMS.txt for a dialog; return its id."""
    url = asset["browser_download_url"]
    if url not in _sums:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "sbc-uefi-site"})
            with urllib.request.urlopen(req, timeout=30) as r:
                text = r.read(65536).decode("utf-8", "replace")
        except Exception as ex:  # render the plain link instead
            print("warning: %s: %s" % (url, ex), file=sys.stderr)
            return None
        _sums[url] = ("sums-%d" % len(_sums), rel, text)
    return _sums[url][0]


def render_dialogs(p):
    """The checksum dialogs of the releases shown so far, in the page's language."""
    t, out = p.t, []
    for url, (did, rel, text) in _sums.items():
        repo = rel["html_url"].split("/")[4]
        out.append(
            '<div class="pf-v6-c-backdrop dialog-backdrop" id="%s" hidden><div class="pf-v6-l-bullseye">'
            '<div class="pf-v6-c-modal-box pf-m-md" role="dialog" aria-modal="true" aria-labelledby="%s-title">'
            '<div class="pf-v6-c-modal-box__close"><button class="pf-v6-c-button pf-m-plain" type="button" data-dialog-close aria-label="%s">'
            '<span class="pf-v6-c-button__icon"><svg class="pf-v6-svg" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true" role="img" width="1em" height="1em"><path d="M17.8 16.2 11.59 10l6.21-6.21c.42-.46.39-1.17-.07-1.59-.43-.4-1.09-.4-1.52 0l-6.2 6.2-6.22-6.19c-.44-.44-1.15-.44-1.59 0-.44.44-.44 1.15 0 1.59l6.2 6.21-6.2 6.2c-.42.46-.39 1.17.07 1.59.43.4 1.09.4 1.52 0L10 11.59l6.2 6.2c.44.44 1.15.44 1.59 0 .44-.45.44-1.16 0-1.6Z"/></svg></span></button></div>'
            '<header class="pf-v6-c-modal-box__header"><h1 class="pf-v6-c-modal-box__title" id="%s-title">%s</h1>'
            '<div class="pf-v6-c-modal-box__description">%s</div></header>'
            '<div class="pf-v6-c-modal-box__body"><pre class="sums" tabindex="0">%s</pre></div>'
            '<footer class="pf-v6-c-modal-box__footer">'
            '<a class="pf-v6-c-button pf-m-primary" href="%s"><span class="pf-v6-c-button__text">%s</span></a>'
            '<button class="pf-v6-c-button pf-m-link" type="button" data-copy data-copied="%s"><span class="pf-v6-c-button__text">%s</span></button>'
            '</footer></div></div></div>' % (
                did, did, e(t("dlg_close")), did, e(t("dlg_title")),
                p.md(t("dlg_description", repo=repo, tag=rel["tag_name"])), e(text.rstrip()), e(url),
                e(t("dlg_download")), e(t("dlg_copied")), e(t("dlg_copy"))))
    return "\n".join(out)


def board_row(b, p):
    """The five cells of the board's row in the language of `p`."""
    t = p.t
    rel, found = pick_release(b)
    repo_url = "https://github.com/" + b["repo"]
    if b.get("branch"):
        repo_url += "/tree/" + b["branch"]
    name = e(b["name"])
    if b.get("docs"):
        name = '<a href="%s">%s</a>' % (e(b["docs"]), name)
    # From the release itself, so that nothing has to be changed by hand when
    # a board gets its first full one; boards.json only when there is none.
    done = not rel.get("prerelease") if rel else b["status"] == "released"
    status = t("st_released" if done else "st_pre")
    if rel:
        date = rel.get("published_at") or rel.get("created_at") or ""
        version = '<a href="%s">%s</a><div class="subtle">%s%s</div>' % (
            e(rel["html_url"]), e(rel["tag_name"]), e(date[:10]),
            '</div><div class="subtle">%s' % e(t("pre_release")) if rel.get("prerelease") else "")
        links = "".join(
            '<li><a href="%s" title="%s">%s</a> <span class="subtle">%s</span></li>' % (
                e(a["browser_download_url"]), e(a["name"]), e(p.x(p.d["storage"][storage])), size(a["size"]))
            for storage, a in found)
        sums = [a for a in rel.get("assets", []) if a["name"] == "SHA256SUMS.txt"]
        if sums:
            did = sums_dialog(rel, sums[0])
            if did:
                links += ('<li><button class="pf-v6-c-button pf-m-link pf-m-inline" type="button" '
                          'data-dialog-open="%s"><span class="pf-v6-c-button__text">%s</span></button></li>' % (did, e(t("checksums"))))
            else:
                links += '<li><a href="%s">%s</a></li>' % (e(sums[0]["browser_download_url"]), e(t("checksums")))
        downloads = '<ul class="downloads">%s</ul>' % links
    else:
        version = '<span class="subtle">%s</span>' % e(t("no_release"))
        downloads = '<span class="subtle">%s</span>' % e(t("no_download"))
    notes = '<div class="subtle">%s</div>' % p.md(p.x(b["notes"])) if b.get("notes") else ""
    systems = ['<a href="%s/windows/%s/">%s</a>' % (windows_pages.BASE[p.lang], b["windows"], e(o)) if b.get("windows") and o.startswith("Windows") else e(o)
               for o in b.get("os", [])]
    os_line = '<div class="subtle os-line">%s</div>' % ", ".join(systems) if systems else ""
    repo = '<div class="subtle">%s</div>' % p.md(t("from_repo", repo="[%s](%s)" % (b["repo"].split("/")[1], repo_url)))
    return [name + notes, e(b["soc"]), status + os_line, version + repo, downloads]


HEADS = ("c_board", "h_soc", "c_state", "h_release", "h_download")
WIDTHS = (25, 10, 17, 18, 30)


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def jump_link(anchor, text):
    return (
        '<li class="pf-v6-c-jump-links__item"><span class="pf-v6-c-jump-links__link">'
        '<a class="pf-v6-c-button pf-m-link" href="#%s"><span class="pf-v6-c-button__text">'
        '<span class="pf-v6-c-jump-links__link-text">%s</span></span></a></span></li>'
    ) % (e(anchor), e(text))


def read(name):
    with open(os.path.join(ROOT, "scripts", name), encoding="utf-8") as f:
        return f.read()


GLOBE = ('<svg class="pf-v6-svg" viewBox="0 0 496 512" fill="currentColor" aria-hidden="true" role="img" width="1em" height="1em"><path d="M336.5 160C322 70.7 287.8 8 248 8s-74 62.7-88.5 152h177zM152 256c0 22.2 1.2 43.5 3.3 64h185.3c2.1-20.5 3.3-41.8 3.3-64s-1.2-43.5-3.3-64H155.3c-2.1 20.5-3.3 41.8-3.3 64zm324.7-96c-28.6-67.9-86.5-120.4-158-141.6 24.4 33.8 41.2 84.7 50 141.6h108zM177.2 18.4C105.8 39.6 47.8 92.1 19.3 160h108c8.7-56.9 25.5-107.8 49.9-141.6zM487.4 192H372.7c2.1 21 3.3 42.5 3.3 64s-1.2 43-3.3 64h114.6c5.5-20.5 8.6-41.8 8.6-64s-3.1-43.5-8.5-64zM120 256c0-21.5 1.2-43 3.3-64H8.6C3.2 212.5 0 233.8 0 256s3.2 43.5 8.6 64h114.6c-2-21-3.2-42.5-3.2-64zm39.5 96c14.5 89.3 48.7 152 88.5 152s74-62.7 88.5-152h-177zm159.3 141.6c71.4-21.2 129.4-73.7 158-141.6h-108c-8.8 56.9-25.6 107.8-50 141.6zM19.3 352c28.6 67.9 86.5 120.4 158 141.6-24.4-33.8-41.2-84.7-50-141.6h-108z"/></svg>')
TICK = ('<svg class="pf-v6-svg" viewBox="0 0 512 512" fill="currentColor" aria-hidden="true" role="img" width="1em" height="1em"><path d="M173.898 439.404l-166.4-166.4c-9.997-9.997-9.997-26.206 0-36.204l36.203-36.204c9.997-9.998 26.207-9.998 36.204 0L192 312.69 432.095 72.596c9.997-9.997 26.207-9.997 36.204 0l36.203 36.204c9.997 9.997 9.997 26.206 0 36.204l-294.4 294.401c-9.998 9.997-26.207 9.997-36.204-.001z"/></svg>')
CROSS = ('<svg class="pf-v6-svg" viewBox="0 0 352 512" fill="currentColor" aria-hidden="true" role="img" width="1em" height="1em"><path d="M242.72 256l100.07-100.07c12.28-12.28 12.28-32.19 0-44.48l-22.24-22.24c-12.28-12.28-32.19-12.28-44.48 0L176 189.28 75.93 89.21c-12.28-12.28-32.19-12.28-44.48 0L9.21 111.45c-12.28 12.28-12.28 32.19 0 44.48L109.28 256 9.21 356.07c-12.28 12.28-12.28 32.19 0 44.48l22.24 22.24c12.28 12.28 32.2 12.28 44.48 0L176 322.72l100.07 100.07c12.28 12.28 32.2 12.28 44.48 0l22.24-22.24c12.28-12.28 12.28-32.19 0-44.48L242.72 256z"/></svg>')


def language_switch(page, words, i):
    """The masthead button and the display language dialog, as on sbc-mainline.gahingwoo.com.

    The button is a link to the same page in the other language, so it works
    without script; site.js turns it into the dialog."""
    other = windows_pages.LANGS[1 - i]
    t = lambda key: words[key][i]
    name = windows_pages.LANG_NAME[windows_pages.LANGS[i]]
    button = ('      <a class="pf-v6-c-button pf-m-plain lang-button" id="lang-open" href="%s" aria-haspopup="dialog" aria-label="%s: %s">'
              '<span class="pf-v6-c-button__icon pf-m-start">%s</span><span class="pf-v6-c-button__text">%s</span></a>\n' % (
                  e(page["alternates"][other]), e(t("lang_title")), e(name), GLOBE, e(name)))
    items = "".join(
        '<li class="pf-v6-c-menu__list-item" role="none"><button class="pf-v6-c-menu__item%s" type="button" role="option" aria-selected="%s"%s data-href="%s" lang="%s">'
        '<span class="pf-v6-c-menu__item-main"><span class="pf-v6-c-menu__item-text">%s</span><span class="pf-v6-c-menu__item-select-icon">%s</span></span></button></li>' % (
            " pf-m-selected" if code == windows_pages.LANGS[i] else "", "true" if code == windows_pages.LANGS[i] else "false",
            " data-current" if code == windows_pages.LANGS[i] else "", e(page["alternates"][code]), windows_pages.HTML_LANG[code],
            e(windows_pages.LANG_NAME[code]), TICK)
        for code in windows_pages.LANGS)
    dialog = (
        '<div class="pf-v6-c-backdrop site-dialog" id="lang-dialog" hidden>\n  <div class="pf-v6-l-bullseye">\n'
        '  <div class="pf-v6-c-modal-box pf-m-sm" role="dialog" aria-modal="true" aria-labelledby="lang-dialog-title">\n'
        '    <div class="pf-v6-c-modal-box__close"><button class="pf-v6-c-button pf-m-plain" type="button" data-dialog-close aria-label="%s"><span class="pf-v6-c-button__icon">%s</span></button></div>\n'
        '    <header class="pf-v6-c-modal-box__header"><h1 class="pf-v6-c-modal-box__title" id="lang-dialog-title"><span class="pf-v6-c-modal-box__title-text">%s</span></h1></header>\n'
        '    <div class="pf-v6-c-modal-box__body">\n'
        '      <div class="pf-v6-c-menu pf-m-plain"><div class="pf-v6-c-menu__content"><ul class="pf-v6-c-menu__list" role="listbox" aria-labelledby="lang-dialog-title">%s</ul></div></div>\n'
        '    </div>\n'
        '    <footer class="pf-v6-c-modal-box__footer">\n'
        '      <button class="pf-v6-c-button pf-m-primary" type="button" id="lang-select"><span class="pf-v6-c-button__text">%s</span></button>\n'
        '      <button class="pf-v6-c-button pf-m-link" type="button" data-dialog-close><span class="pf-v6-c-button__text">%s</span></button>\n'
        '    </footer>\n  </div>\n  </div>\n</div>' % (e(t("dlg_close")), CROSS, e(t("lang_title")), items, e(t("lang_select")), e(t("lang_cancel"))))
    return button, dialog


def shell(page, words, now):
    """A whole document: the page in the frame of template.html, in its language."""
    lang, path = page["lang"], page["path"]
    i = windows_pages.LANGS.index(lang)
    url = windows_pages.SITE + path
    head = [] if page.get("noindex") else ['<link rel="canonical" href="%s">' % url]
    if page.get("noindex"):
        head.append('<meta name="robots" content="noindex">')
    langlink = langdialog = ""
    if page["alternates"]:
        for code in windows_pages.LANGS:
            head.append('<link rel="alternate" hreflang="%s" href="%s">' % (
                windows_pages.HTML_LANG[code], windows_pages.SITE + page["alternates"][code]))
        head.append('<link rel="alternate" hreflang="x-default" href="%s">' % (windows_pages.SITE + page["alternates"]["en"]))
        langlink, langdialog = language_switch(page, words, i)
    for name, value in (("og:type", page.get("type", "website")), ("og:site_name", "SBC UEFI"),
                        ("og:title", page["title"]), ("og:description", page["description"]), ("og:url", url),
                        ("og:locale", ("en_US", "zh_CN")[i])):
        if not (page.get("noindex") and name == "og:url"):
            head.append('<meta property="%s" content="%s">' % (name, e(value)))
    head.append('<meta name="twitter:card" content="summary">')
    head.append(page["head"])
    current = ' pf-m-current" aria-current="page"'
    # The mail address stays on the front page only.
    contact = "" if page["current"] != "front" else '<a href="mailto:gahing@gahingwoo.com">gahing@gahingwoo.com</a><br>\n                  '
    out = re.sub(r"\{\{t:(\w+)\}\}", lambda m: e(words[m[1]][i]), read("template.html"))
    for key, value in (("lang", windows_pages.HTML_LANG[lang]), ("title", e(page["title"])), ("description", e(page["description"])),
                       ("head", "\n".join(h for h in head if h)), ("base", windows_pages.BASE[lang]), ("langlink", langlink), ("langdialog", langdialog), ("contact", contact),
                       ("redirect", page.get("redirect", "")),
                       ("cur:front", current if page["current"] == "front" else '"'),
                       ("cur:windows", current if page["current"] == "windows" else '"'),
                       ("cur:docs", current if page["current"] == "docs" else '"'),
                       ("jumplinks", "\n".join(jump_link(a, x) for a, x in page["jump"])),
                       ("year", now.strftime("%Y")), ("dialogs", page.get("dialogs", "")), ("content", page["content"])):
        out = out.replace("{{%s}}" % key, value)
    if page.get("norail"):
        out = re.sub(r'<aside class="page-rail">.*?</aside>', "", out, flags=re.S)
    return out.replace("{when}", now.strftime("%Y-%m-%d %H:%M UTC"))


def front_page(p, groups, boards, windows):
    """The page at / or /zh/: the boards of boards.json, each with its newest release."""
    t, d, lang = p.t, p.d, p.lang
    base = windows_pages.BASE[lang]
    dates = [str(windows["updated"])]
    p.card("about", t("about"), p.lede(t("about_1"), t("about_2")))
    for g in groups:
        rows = [board_row(b, p) for b in boards if b["group"] == g]
        if not rows:
            continue
        if "g_" + slug(g) not in d["t"]:
            sys.exit("texts.toml: no group name g_%s" % slug(g))
        name = t("g_" + slug(g))
        p.card(slug(g), name, table=p.table(t("boards_of", group=name), [t(h) for h in HEADS], rows, WIDTHS))
    for b in boards:
        rel, _ = pick_release(b)
        if rel:
            dates.append((rel.get("published_at") or rel.get("created_at") or "")[:10])
    # The boards we do not have are linked here only, and on /windows/.
    tried = [b for b in windows["boards"] if b["support"] == "try"]
    names = t("list").join("[%s](/windows/%s/)" % (b["title"], b["slug"]) for b in tried[:8])
    p.card("windows", t("win_title"), p.lede(t("win_1", count=len(windows["boards"])),
                                            t("win_2", list=names, rest=len(tried) - 8)), short=t("win_jump"))
    # The documentation has its own page; the section stays for the links that end in #docs.
    p.card("docs", t("docs_title"), p.lede(t("docs_line")))
    p.card("installing", t("installing_title"), p.kv([
        (t("i_browser"), p.md("[flash.gahingwoo.com](https://flash.gahingwoo.com)"), p.md(t("i_browser_meta"))),
        (t("i_desktop"), p.md("[Maskrom Studio](https://github.com/gahingwoo/maskrom-studio)"), p.md(t("i_desktop_meta"))),
        (t("i_hand"), p.md(t("i_hand_text")), None),
    ]))
    p.card("shared-modules", t("shared_title"), p.lede(t("shared_text")))
    p.card("adding-a-board", t("adding_title"), p.lede(t("adding_text")))
    head = ('<div class="page-head"><h1 class="page-title" id="page-title">%s <span class="subtitle">%s</span></h1>%s</div>'
            '<div class="cards">\n%s\n</div>' % (
                e(t("front_h1")), e(t("front_sub")), p.button("https://flash.gahingwoo.com", t("flash_browser")), "\n".join(p.cards)))
    return {"lang": lang, "path": base + "/", "alternates": {l: windows_pages.BASE[l] + "/" for l in windows_pages.LANGS},
            "title": t("front_title"), "description": t("front_description"),
            "content": head, "jump": p.jump, "current": "front", "dialogs": render_dialogs(p), "date": max(dates),
            "redirect": "if (location.hash === '#docs') { location.replace('%s/docs/'); return; }\n    " % base,
            "head": windows_pages.json_ld({"@type": "WebSite", "name": "SBC UEFI", "url": windows_pages.SITE + base + "/",
                                           "inLanguage": windows_pages.HTML_LANG[lang], "author": windows_pages.AUTHOR})}


def load_docs(d):
    """docs.toml, checked: every entry has both texts, and the links are the project's own."""
    with open(os.path.join(ROOT, "docs.toml"), "rb") as f:
        groups = tomllib.load(f)["groups"]
    for g in groups:
        windows_pages.check_pair(g["name"], "docs.toml group")
        for x in g["entries"]:
            for key in ("name", "text"):
                windows_pages.check_pair(x[key], "docs.toml " + x.get("link", "?"))
            if not x["url"].startswith("https://github.com/") or not x.get("link"):
                sys.exit("docs.toml: %s needs a GitHub url and a link text" % x.get("link"))
            if "zh" in x:
                if not x["zh"]["url"].startswith("https://github.com/") or x["zh"]["url"] == x["url"]:
                    sys.exit("docs.toml: %s: zh needs the url of the Chinese document" % x["link"])
                if "what" in x["zh"]:
                    windows_pages.check_pair(x["zh"]["what"], "docs.toml what")
    return groups


def docs_page(p, groups, windows):
    """/docs/ and /zh/docs/: one entry for each project, in groups, with the language of its documentation."""
    t, lang, base = p.t, p.lang, windows_pages.BASE[p.lang]
    for n, g in enumerate(groups):
        rows = []
        for x in g["entries"]:
            zh = x.get("zh")
            if not zh:
                line, url = t("doc_none"), x["url"]
            elif "what" in zh:
                line, url = p.md(t("doc_part", what=p.x(zh["what"]), other=zh["url"])), x["url"]
            elif lang == "zh":
                line, url = p.md(t("doc_zh", other=x["url"])), zh["url"]
            else:
                line, url = p.md(t("doc_zh", other=zh["url"])), x["url"]
            rows.append((p.x(x["name"]), '<a href="%s">%s</a>' % (e(url), e(x["link"])), e(p.x(x["text"])) + "<br>" + (line if zh else e(line))))
        p.card("docs-%d" % (n + 1), p.x(g["name"]), p.kv(rows))
    path = "/docs/"
    trail = [(t("home"), base + "/"), (t("docs"), base + path)]
    return windows_pages.result(p, path, t("docs_page_title"), t("docs_page_description"), trail, t("docs_title"), "", [], str(windows["updated"]), "docs")


def not_found_page(d, size):
    """404.html: GitHub Pages serves one file for every missing address, so it holds both languages and site.js shows one."""
    sections = []
    for lang in windows_pages.LANGS:
        p, base = windows_pages.Page(d, lang, size), windows_pages.BASE[lang]
        sections.append(
            '<section lang="%s" data-notfound="%s"><div class="page-head"><h1 class="page-title">%s</h1></div><div class="cards"><div class="pf-v6-c-card">'
            '<div class="pf-v6-c-card__body"><p class="card-lede">%s</p><p class="card-action">%s %s</p></div></div></div></section>' % (
                windows_pages.HTML_LANG[lang], lang, e(p.t("nf_title")), e(p.t("nf_text")),
                p.button(base + "/", p.t("nf_boards")), p.button(base + "/windows/", p.t("nf_windows"))))
    en, zh = d["t"]["nf_title"]
    return {"lang": "en", "path": "/404.html", "alternates": None, "title": "%s | %s" % (en, zh), "description": en,
            "content": "\n".join(sections), "jump": [], "current": "", "date": "", "head": "", "noindex": True, "norail": True}


def sitemap(pages):
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for p in pages:
        links = "".join('<xhtml:link rel="alternate" hreflang="%s" href="%s"/>' % (windows_pages.HTML_LANG[l], windows_pages.SITE + path)
                        for l, path in (p["alternates"] or {}).items())
        out.append("<url><loc>%s</loc><lastmod>%s</lastmod>%s</url>" % (windows_pages.SITE + p["path"], p["date"], links))
    return "\n".join(out + ["</urlset>", ""])


ROBOTS = "User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n" % windows_pages.SITE


def render(groups, boards, windows, now, get=windows_pages.fetch):
    """({file below site/: text}, what could not be read)."""
    src = windows_pages.Sources(windows, pick_release, get)
    pages = [front_page(windows_pages.Page(windows, lang, size), groups, boards, windows) for lang in windows_pages.LANGS]
    groups_of_docs = load_docs(windows)
    pages += [docs_page(windows_pages.Page(windows, lang, size), groups_of_docs, windows) for lang in windows_pages.LANGS]
    pages += windows_pages.pages(windows, src, size)
    out = {(p["path"] + "index.html").lstrip("/"): shell(p, windows["t"], now) for p in pages}
    out["404.html"] = shell(not_found_page(windows, size), windows["t"], now)
    out["sitemap.xml"] = sitemap(pages)
    out["robots.txt"] = ROBOTS
    return out, src


def main():
    groups, boards = load_boards(os.path.join(ROOT, "boards.json"))
    windows = windows_pages.load()
    out = os.path.join(ROOT, "site")
    if os.path.isdir(out):
        shutil.rmtree(out)
    # Vendored PatternFly CSS and fonts, built by assets/patternfly/build.sh.
    shutil.copytree(os.path.join(ROOT, "assets", "patternfly"), os.path.join(out, "patternfly"),
                    ignore=shutil.ignore_patterns("build.sh", "package.json"))
    pages, src = render(groups, boards, windows, datetime.datetime.now(datetime.timezone.utc))
    failed = [r for r, v in _cache.items() if v is None] + src.failed
    if "--strict" in sys.argv and failed:
        sys.exit("error: no answer from GitHub for %s" % ", ".join(failed))
    # Cache busting: each asset link carries a hash of the file, so a browser
    # or the CDN never pairs new markup with an old stylesheet.
    assets = {"site.css": "scripts", "site.js": "scripts", "avatar.png": "assets", "apple-touch-icon.png": "assets"}
    versions = {"patternfly/patternfly-site.css": os.path.join(ROOT, "assets", "patternfly", "patternfly-site.css")}
    for name, folder in assets.items():
        versions[name] = os.path.join(ROOT, folder, name)
        shutil.copyfile(versions[name], os.path.join(out, name))
    for name, path in versions.items():
        with open(path, "rb") as f:
            versions[name] = hashlib.sha256(f.read()).hexdigest()[:8]
    for name, page in pages.items():
        if name.endswith(".html"):
            for asset, v in versions.items():
                page = page.replace('"/%s"' % asset, '"/%s?v=%s"' % (asset, v))
        path = os.path.join(out, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(page)
    open(os.path.join(out, ".nojekyll"), "w").close()
    print("wrote %d pages to %s" % (sum(n.endswith(".html") for n in pages), out))


if __name__ == "__main__":
    main()
