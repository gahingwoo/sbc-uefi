#!/usr/bin/env python3
"""Render site/ from boards.json and the latest GitHub release of each repo.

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
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.environ.get("GITHUB_API_URL", "https://api.github.com")
STATUSES = ("released", "in progress")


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
        if not isinstance(b.get("os", []), list):
            fail("%s: 'os' must be a list" % where)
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


def render_dialogs():
    out = []
    for url, (did, rel, text) in _sums.items():
        repo = rel["html_url"].split("/")[4]
        out.append(
            '<div class="pf-v6-c-backdrop dialog-backdrop" id="%s" hidden><div class="pf-v6-l-bullseye">'
            '<div class="pf-v6-c-modal-box pf-m-md" role="dialog" aria-modal="true" aria-labelledby="%s-title">'
            '<div class="pf-v6-c-modal-box__close"><button class="pf-v6-c-button pf-m-plain" type="button" data-dialog-close aria-label="Close">'
            '<span class="pf-v6-c-button__icon"><svg class="pf-v6-svg" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true" role="img" width="1em" height="1em"><path d="M17.8 16.2 11.59 10l6.21-6.21c.42-.46.39-1.17-.07-1.59-.43-.4-1.09-.4-1.52 0l-6.2 6.2-6.22-6.19c-.44-.44-1.15-.44-1.59 0-.44.44-.44 1.15 0 1.59l6.2 6.21-6.2 6.2c-.42.46-.39 1.17.07 1.59.43.4 1.09.4 1.52 0L10 11.59l6.2 6.2c.44.44 1.15.44 1.59 0 .44-.45.44-1.16 0-1.6Z"/></svg></span></button></div>'
            '<header class="pf-v6-c-modal-box__header"><h1 class="pf-v6-c-modal-box__title" id="%s-title">Checksums</h1>'
            '<div class="pf-v6-c-modal-box__description">SHA-256 of every file in %s %s. Compare with <code>sha256sum</code> after downloading.</div></header>'
            '<div class="pf-v6-c-modal-box__body"><pre class="sums" tabindex="0">%s</pre></div>'
            '<footer class="pf-v6-c-modal-box__footer">'
            '<a class="pf-v6-c-button pf-m-primary" href="%s"><span class="pf-v6-c-button__text">Download SHA256SUMS.txt</span></a>'
            '<button class="pf-v6-c-button pf-m-link" type="button" data-copy><span class="pf-v6-c-button__text">Copy</span></button>'
            '</footer></div></div></div>' % (
                did, did, did, e(repo), e(rel["tag_name"]), e(text.rstrip()), e(url)))
    return "\n".join(out)


def board_row(b):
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
    status = "Released" if done else "In progress"
    if rel:
        date = rel.get("published_at") or rel.get("created_at") or ""
        version = '<a href="%s">%s</a><div class="subtle">%s%s</div>' % (
            e(rel["html_url"]), e(rel["tag_name"]), e(date[:10]),
            '</div><div class="subtle">pre-release' if rel.get("prerelease") else "")
        links = "".join(
            '<li><a href="%s" title="%s">%s image</a> <span class="subtle">%s</span></li>' % (
                e(a["browser_download_url"]), e(a["name"]), e(storage), size(a["size"]))
            for storage, a in found)
        sums = [a for a in rel.get("assets", []) if a["name"] == "SHA256SUMS.txt"]
        if sums:
            did = sums_dialog(rel, sums[0])
            if did:
                links += ('<li><button class="pf-v6-c-button pf-m-link pf-m-inline" type="button" '
                          'data-dialog-open="%s"><span class="pf-v6-c-button__text">Checksums</span></button></li>' % did)
            else:
                links += '<li><a href="%s">Checksums</a></li>' % e(sums[0]["browser_download_url"])
        downloads = '<ul class="downloads">%s</ul>' % links
    else:
        version = '<span class="subtle">None yet</span>'
        downloads = '<span class="subtle">Not available</span>'
    notes = '<div class="subtle">%s</div>' % e(b["notes"]) if b.get("notes") else ""
    os_line = '<div class="subtle">%s</div>' % e(", ".join(b["os"])) if b.get("os") else ""
    repo = '<div class="subtle">from <a href="%s">%s</a></div>' % (e(repo_url), e(b["repo"].split("/")[1]))
    return (
        '<tr class="pf-v6-c-table__tr">'
        '<td class="pf-v6-c-table__td" data-label="Board">%s%s</td>'
        '<td class="pf-v6-c-table__td nowrap" data-label="SoC">%s</td>'
        '<td class="pf-v6-c-table__td" data-label="Status">%s%s</td>'
        '<td class="pf-v6-c-table__td nowrap" data-label="Release">%s%s</td>'
        '<td class="pf-v6-c-table__td" data-label="Download">%s</td>'
        "</tr>"
    ) % (name, notes, e(b["soc"]), status, os_line, version, repo, downloads)


HEADS = ("Board", "SoC", "Status", "Release", "Download")


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def jump_link(anchor, text):
    return (
        '<li class="pf-v6-c-jump-links__item"><span class="pf-v6-c-jump-links__link">'
        '<a class="pf-v6-c-button pf-m-link" href="#%s"><span class="pf-v6-c-button__text">'
        '<span class="pf-v6-c-jump-links__link-text">%s</span></span></a></span></li>'
    ) % (e(anchor), e(text))


def render(groups, boards, now):
    cards = []
    links = [jump_link("about", "About")]
    for g in groups:
        rows = [board_row(b) for b in boards if b["group"] == g]
        if not rows:
            continue
        links.append(jump_link(slug(g), g))
        cards.append(
            '<div class="pf-v6-c-card" id="%s">'
            '<div class="pf-v6-c-card__title"><h2 class="pf-v6-c-card__title-text">%s</h2></div>'
            '<div class="table-wrap"><table class="pf-v6-c-table pf-m-compact pf-m-grid-md boards" role="grid" aria-label="%s boards">'
            '<thead class="pf-v6-c-table__thead"><tr class="pf-v6-c-table__tr">%s</tr></thead>'
            '<tbody class="pf-v6-c-table__tbody">%s</tbody></table></div></div>' % (
                e(slug(g)), e(g), e(g),
                "".join('<th class="pf-v6-c-table__th" scope="col">%s</th>' % h for h in HEADS),
                "".join(rows)))
    with open(os.path.join(ROOT, "scripts", "template.html"), encoding="utf-8") as f:
        tpl = f.read()
    for anchor, text in (("docs", "Docs"), ("installing", "Installing"), ("shared-modules", "Shared modules"),
                         ("adding-a-board", "Adding a board")):
        links.append(jump_link(anchor, text))
    return (tpl.replace("{{boards}}", "\n".join(cards))
               .replace("{{jumplinks}}", "\n".join(links))
               .replace("{{dialogs}}", render_dialogs())
               .replace("{{year}}", now.strftime("%Y"))
               .replace("{{generated}}", now.strftime("%Y-%m-%d %H:%M UTC")))


def main():
    groups, boards = load_boards(os.path.join(ROOT, "boards.json"))
    out = os.path.join(ROOT, "site")
    if os.path.isdir(out):
        shutil.rmtree(out)
    # Vendored PatternFly CSS and fonts, built by assets/patternfly/build.sh.
    shutil.copytree(os.path.join(ROOT, "assets", "patternfly"), os.path.join(out, "patternfly"),
                    ignore=shutil.ignore_patterns("build.sh", "package.json"))
    page = render(groups, boards, datetime.datetime.now(datetime.timezone.utc))
    if "--strict" in sys.argv and None in _cache.values():
        sys.exit("error: no answer from GitHub for %s" % ", ".join(r for r, v in _cache.items() if v is None))
    # Cache busting: each asset link carries a hash of the file, so a browser
    # or the CDN never pairs new markup with an old stylesheet.
    for name, src in (("patternfly/patternfly-site.css", os.path.join(ROOT, "assets", "patternfly", "patternfly-site.css")),
                      ("site.css", os.path.join(ROOT, "scripts", "site.css")),
                      ("site.js", os.path.join(ROOT, "scripts", "site.js")),
                      ("avatar.png", os.path.join(ROOT, "assets", "avatar.png")),
                      ("apple-touch-icon.png", os.path.join(ROOT, "assets", "apple-touch-icon.png"))):
        with open(src, "rb") as f:
            v = hashlib.sha256(f.read()).hexdigest()[:8]
        page = page.replace('"%s"' % name, '"%s?v=%s"' % (name, v))
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as f:
        f.write(page)
    for name in ("avatar.png", "apple-touch-icon.png"):
        shutil.copyfile(os.path.join(ROOT, "assets", name), os.path.join(out, name))
    for name in ("site.css", "site.js"):
        shutil.copyfile(os.path.join(ROOT, "scripts", name), os.path.join(out, name))
    open(os.path.join(out, ".nojekyll"), "w").close()
    print("wrote", os.path.join(out, "index.html"))


if __name__ == "__main__":
    main()
