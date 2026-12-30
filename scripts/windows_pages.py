"""The pages below /windows/ and /zh/windows/, from windows.toml.

One page per board, one overview, in two languages. What a release knows (the
file, its size and checksum, whether the NPU is in it) is read from the release;
what works on the boards we have is read from woa-rockchip's status.toml.
Python standard library only.
"""
import html
import json
import os
import re
import sys
import tomllib
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://uefi.gahingwoo.com"
LANGS = ("en", "zh")
HTML_LANG = {"en": "en", "zh": "zh-Hans"}
LANG_NAME = {"en": "English", "zh": "简体中文"}  # each in its own language
BASE = {"en": "", "zh": "/zh"}
STATUS_URL = "https://raw.githubusercontent.com/gahingwoo/woa-rockchip/main/docs/dev/status.toml"
STATUS_DOCS = "https://github.com/gahingwoo/woa-rockchip/blob/main/docs/"
AUTHOR = {"@type": "Person", "name": "Ga Hing Woo (Jiaxing Hu)", "url": "https://gahingwoo.com/"}
CELLS = {"yes": "s_yes", "part": "s_part", "untested": "s_untested", "no": "s_no", "none": "s_none"}
FEATURE_3D = "3D: Direct3D, OpenGL"


def e(s):
    return html.escape(str(s), quote=True)


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "sbc-uefi-site"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8")


def check_pair(x, where):
    if not (isinstance(x, list) and len(x) == 2 and all(isinstance(s, str) and s for s in x)):
        sys.exit("%s: needs [\"English\", \"Chinese\"]" % where)


def load(path=os.path.join(ROOT, "windows.toml")):
    """windows.toml, with every reference and every text pair checked."""
    with open(path, "rb") as f:
        d = tomllib.load(f)

    def bad(msg):
        sys.exit("windows.toml: " + msg)

    pair = check_pair

    # The texts of the front page and the rest, in their own file.
    with open(os.path.join(os.path.dirname(path), "texts.toml"), "rb") as f:
        more = tomllib.load(f)
    for k in more["t"]:
        if k in d["t"]:
            bad("t.%s is in windows.toml and in texts.toml" % k)
    d["t"].update(more["t"])
    d["same"] = more["same"]
    d["storage"] = more["storage"]
    for k, v in d["t"].items():
        pair(v, "t." + k)
    for k, v in d["storage"].items():
        pair(v, "storage." + k)
    seen = set()
    for b in d["boards"]:
        where = b.get("slug") or b.get("name") or "a board"
        for key in ("slug", "name", "chip", "support", "firmware", "image", "install"):
            if not b.get(key):
                bad("%s: missing '%s'" % (where, key))
        if b["slug"] in seen or not re.fullmatch(r"[a-z0-9-]+", b["slug"]):
            bad("%s: the slug is there twice, or is not a-z, 0-9 and -" % where)
        seen.add(b["slug"])
        for key, table in (("support", d["support"]), ("firmware", d["firmware"]), ("install", d["install"])):
            if b[key] not in table:
                bad("%s: unknown %s '%s'" % (where, key, b[key]))
        if base_chip(b) not in d["chip"]:
            bad("%s: unknown chip '%s'" % (where, b["chip"]))
        if not b.get("status"):
            for key in ("ethernet", "sound"):
                if b.get(key) not in d[key]:
                    bad("%s: '%s' must be one of %s" % (where, key, ", ".join(d[key])))
            if "npu_mhz" not in b and b.get("npu_off") not in d["npu_off"]:
                bad("%s: needs 'npu_mhz', or 'npu_off' with one of %s" % (where, ", ".join(d["npu_off"])))
        for n in b.get("notes", []):
            pair(n, where + ": notes")
        b.setdefault("title", b["name"])
    return d


def base_chip(b):
    """RK3588S is an RK3588 to the drivers."""
    return b["chip"].removesuffix("S")


def files(b):
    """The board's files: part of the name in the release -> what it is for, or None."""
    return b["image"] if isinstance(b["image"], dict) else {b["image"]: None}


def patterns(d, b):
    fw = d["firmware"][b["firmware"]]
    return {name: fw["pattern"].replace("{image}", re.escape(name)) for name in files(b)}


def fallback(fb, repo, names):
    url = "https://github.com/%s/releases/" % repo
    return ({"tag_name": fb["tag"], "published_at": fb["date"], "html_url": url + "tag/" + fb["tag"], "assets": []},
            [(n, {"name": f, "size": 0, "browser_download_url": url + "download/%s/%s" % (fb["tag"], f)})
             for n, f in names])


class Sources:
    """What is read from GitHub, once per build. `failed` stops a --strict build."""

    def __init__(self, d, pick, get=fetch):
        self.d, self.pick, self.get = d, pick, get
        self.failed, self.warnings, self._features = [], [], {}

    def warn(self, msg):
        self.warnings.append(msg)
        print("warning: " + msg, file=sys.stderr)

    def _get(self, url):
        try:
            return self.get(url)
        except Exception as ex:  # network or HTTP
            self.failed.append(url)
            self.warn("%s: %s" % (url, ex))
            return None

    def firmware(self, b):
        """The newest release that has this board's image, else the fixed one."""
        fw = self.d["firmware"][b["firmware"]]
        rel, found = self.pick({"repo": fw["repo"], "assets": patterns(self.d, b)})
        if rel:
            return rel, found
        self.warn("%s: no release has its image, using %s" % (b["slug"], fw["fallback"]["tag"]))
        return fallback(fw["fallback"], fw["repo"],
                        [(n, f.replace("{image}", n)) for n in files(b) for f in fw["fallback"]["files"]])

    def drivers(self):
        dr = self.d["drivers"]
        rel, found = self.pick({"repo": dr["repo"], "assets": {"zip": dr["image"]}})
        if not rel:
            self.warn("no driver package, using " + dr["fallback"]["tag"])
            rel, found = fallback(dr["fallback"], dr["repo"], [("zip", f) for f in dr["fallback"]["files"]])
        return rel, found[0][1]

    def features(self, rel, names):
        """(features, {file: image}) of the board whose images these are, from the release's FEATURES.json.

        Found by file name: the boards' keys there are not always the names in the files."""
        url = next((a["browser_download_url"] for a in rel["assets"] if a["name"] == "FEATURES.json"), None)
        if not url:
            return None, {}
        if url not in self._features:
            text = self._get(url)
            try:
                self._features[url] = json.loads(text)["boards"].values() if text else []
            except (ValueError, KeyError, AttributeError) as ex:
                self.warn("%s: %r" % (url, ex))
                self._features[url] = []
        for board in self._features[url]:
            images = {i["file"]: i for i in board.get("images", [])}
            if any(n in images for n in names):
                return board.get("features", {}), images
        return None, {}

    def status(self):
        """status.toml of woa-rockchip; the copy in this repository when it cannot be read."""
        text = self._get(STATUS_URL)
        if text:
            try:
                return check_status(tomllib.loads(text))
            except (ValueError, KeyError, IndexError, AttributeError) as ex:
                self.warn("status.toml: %r, using the copy" % ex)
        with open(os.path.join(ROOT, "scripts", "woa-status.toml"), "rb") as f:
            return check_status(tomllib.load(f))


def cell(feature, board):
    """("yes", [note, ...]) of one board in one row of status.toml."""
    word, *notes = feature["cells"].get(board, feature["cells"].get("all", "")).split()
    return word, notes


def check_status(s):
    ids = [b["id"] for b in s["boards"]]
    for f in s["features"]:
        f["name"][1]
        if f.get("dev_only"):
            continue
        for b in ids:
            word, notes = cell(f, b)
            CELLS[word]
            for n in notes:
                s["notes"][n][1]
    if not any(f["name"][0] == FEATURE_3D for f in s["features"]):
        raise KeyError(FEATURE_3D)
    return s


def facts(d, b, src, status):
    """What the board's page and its row in the overview say, without words."""
    rel, found = src.firmware(b)
    feats, images = src.features(rel, [a["name"] for _, a in found])
    f = {"rel": rel, "files": [(n, a, images.get(a["name"], {}).get("sha256") or (a.get("digest") or "").removeprefix("sha256:"))
                              for n, a in sorted(found, key=lambda x: "-from-lba34" in x[1]["name"])]}
    if b.get("status"):
        f["cells"] = [(x, *cell(x, b["status"])) for x in status["features"] if not x.get("dev_only")]
        words = {x["name"][0]: w for x, w, _ in f["cells"]}
        f["gpu"], f["video"], f["npu"], f["ethernet"] = (
            words.get(k) for k in (FEATURE_3D, "Hardware video decoding", "NPU", "Ethernet"))
        return f
    feats = feats or {}
    f["gpu"] = feats.get("gpu", {}).get("built", True)
    f["video"] = feats.get("videoDecoder", {}).get("built", True)
    npu = feats.get("npu")
    if npu is None:
        f["npu"] = b.get("npu_mhz")
    else:
        f["npu"] = npu.get("built") and npu.get("defaultMHz", 750)
    if bool(f["npu"]) != ("npu_mhz" in b):
        src.warn("%s: %s has the NPU %s, windows.toml says otherwise" % (
            b["slug"], rel["tag_name"], "on" if f["npu"] else "off"))
    return f


class Page:
    """One page in one language: words, links and the parts of the layout."""

    def __init__(self, d, lang, size):
        self.d, self.lang, self.i, self.size = d, lang, LANGS.index(lang), size
        self.jump, self.cards = [], []

    def t(self, key, **kw):
        return self.x(self.d["t"][key], **kw)

    def x(self, pair, **kw):
        s = pair[self.i]
        for k, v in kw.items():
            s = s.replace("{%s}" % k, str(v))
        return s

    def link(self, target):
        """A link target of a text: a prefix of windows.toml, a page of woa-rockchip's docs, or a plain one."""
        if target.startswith("/"):
            return BASE[self.lang] + target
        prefix, _, rest = target.partition(":")
        if prefix in self.d["prefixes"]:
            if self.lang == "zh" and rest.endswith(".md") and not rest.endswith(".zh-CN.md"):
                rest = rest[:-3] + ".zh-CN.md"
            return self.d["prefixes"][prefix] + rest
        return urllib.parse.urljoin(STATUS_DOCS, target)

    def md(self, s):
        """[text](link), `code`, **bold** and *emphasis*."""
        s = html.escape(s, quote=True)
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
        s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", s)
        return re.sub(r"\[([^\]]+)\]\(([^)]+)\)",
                      lambda m: '<a href="%s">%s</a>' % (e(self.link(html.unescape(m[2]))), m[1]), s)

    def lede(self, *texts):
        return "".join('<p class="card-lede">%s</p>' % self.md(s) for s in texts)

    def kv(self, rows):
        """(term, html, html below it or None): PatternFly's description list."""
        return '<dl class="pf-v6-c-description-list pf-m-horizontal-on-sm kv">%s</dl>' % "".join(
            '<div class="pf-v6-c-description-list__group"><dt class="pf-v6-c-description-list__term">'
            '<span class="pf-v6-c-description-list__text">%s</span></dt><dd class="pf-v6-c-description-list__description">'
            '<div class="pf-v6-c-description-list__text">%s%s</div></dd></div>' % (
                e(term), text, '<span class="meta">%s</span>' % meta if meta else "")
            for term, text, meta in rows)

    def table(self, label, heads, rows, widths):
        """`widths`: the share of each column in percent, from md up (the stacked layout has none)."""
        assert len(widths) == len(heads) and sum(widths) == 100, label
        cells = "".join('<th class="pf-v6-c-table__th pf-m-wrap" scope="col" style="width:%d%%">%s</th>' % (w, e(h))
                        for h, w in zip(heads, widths))
        # The div keeps text and links together: below md each cell is a grid.
        body = "".join('<tr class="pf-v6-c-table__tr">%s</tr>' % "".join(
            '<td class="pf-v6-c-table__td" data-label="%s"><div>%s</div></td>' % (e(h), c or "-") for h, c in zip(heads, r))
            for r in rows)
        return ('<div class="table-wrap"><table class="pf-v6-c-table pf-m-compact pf-m-grid-md boards" aria-label="%s">'
                '<thead class="pf-v6-c-table__thead"><tr class="pf-v6-c-table__tr">%s</tr></thead>'
                '<tbody class="pf-v6-c-table__tbody">%s</tbody></table></div>' % (e(label), cells, body))

    def card(self, anchor, title, body="", table="", short=None):
        self.jump.append((anchor, short or title))
        self.cards.append(
            '<div class="pf-v6-c-card" id="%s"><div class="pf-v6-c-card__title"><h2 class="pf-v6-c-card__title-text">%s</h2></div>'
            '%s%s</div>' % (anchor, e(title), '<div class="pf-v6-c-card__body">%s</div>' % body if body else "", table))

    def button(self, href, text):
        return '<a class="pf-v6-c-button pf-m-secondary" href="%s"><span class="pf-v6-c-button__text">%s</span></a>' % (e(href), e(text))

    def crumbs(self, trail):
        out = []
        for i, (name, path) in enumerate(trail):
            divider = ('<span class="pf-v6-c-breadcrumb__item-divider"><svg class="pf-v6-svg" viewBox="0 0 20 20" fill="none" '
                       'stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" '
                       'width="1em" height="1em"><path d="m7 3 7 7-7 7"/></svg></span>' if i else "")
            last = i == len(trail) - 1
            out.append('<li class="pf-v6-c-breadcrumb__item">%s<a class="pf-v6-c-breadcrumb__link%s" href="%s"%s>%s</a></li>' % (
                divider, " pf-m-current" if last else "", e(path), ' aria-current="page"' if last else "", e(name)))
        return '<nav class="pf-v6-c-breadcrumb crumbs" aria-label="%s"><ol class="pf-v6-c-breadcrumb__list" role="list">%s</ol></nav>' % (
            e(self.t("crumbs")), "".join(out))

    def content(self, trail, h1, action=""):
        return ('%s<div class="page-head"><h1 class="page-title" id="page-title">%s</h1>%s</div><div class="cards">\n%s\n</div>' % (
            self.crumbs(trail), e(h1), action, "\n".join(self.cards)))


def json_ld(*things):
    text = json.dumps({"@context": "https://schema.org", "@graph": list(things)}, ensure_ascii=False)
    return '<script type="application/ld+json">%s</script>' % text.replace("</", "<\\/")


def breadcrumb_ld(trail):
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": name, "item": SITE + path} for i, (name, path) in enumerate(trail)]}


def result(p, path, title, description, trail, h1, action, ld, date, current="windows"):
    """What build_site.py needs to write the page and its line in the sitemap."""
    return {"lang": p.lang, "path": BASE[p.lang] + path, "alternates": {l: BASE[l] + path for l in LANGS}, "title": title,
            "description": description, "content": p.content(trail, h1, action), "jump": p.jump,
            "head": json_ld(breadcrumb_ld(trail), *ld), "date": date, "current": current}


def chip_label(p, b):
    """The chip in a heading, with the Chinese name before it on a Chinese page: people search for it."""
    return "%s，%s" % (b["zh"], b["chip"]) if p.i and b.get("zh") else b["chip"]


def drivers_kv(p, drv):
    rel = drv[0]
    return '<a href="%s">woa-rockchip %s</a>%s%s' % (e(rel["html_url"]), e(rel["tag_name"]), p.t("comma"), e(rel["published_at"][:10]))


def parts_ours(p, b, f, status):
    rows = []
    gpu = p.d["chip"][base_chip(b)]["gpu"]
    for x, word, notes in f["cells"]:
        if word == "none":
            continue
        said = [p.md(p.x(status["notes"][n])) for n in notes]
        if x["name"][0] == FEATURE_3D:
            said.insert(0, p.md(p.t("n_gpu", gpu=gpu)))
        rows.append((e(p.x(x["name"])), e(p.t(CELLS[word])), ("" if p.i else " ").join(said)))
    return rows


def parts_other(p, b, f):
    d, t, md = p.d, p.t, p.md
    gpu = d["chip"][base_chip(b)]["gpu"]
    eth, snd = d["ethernet"][b["ethernet"]], d["sound"][b["sound"]]
    off, have = t("s_off"), t("s_available")
    npu_note = (t("n_npu", mhz=t("n_npu_750") if f["npu"] == 750 else "%s MHz" % f["npu"]) if f["npu"]
                else p.x(d["npu_off"][b["npu_off"]]) if b.get("npu_off") else "")
    confirmed = b["support"] == "confirmed"
    rows = [
        (t("p_gpu"), (t("s_confirmed") if confirmed else have) if f["gpu"] else off, t("n_gpu", gpu=gpu)),
        (t("p_video"), have if f["video"] else off, t("n_video")),
        (t("p_npu"), have if f["npu"] else off, npu_note),
        (t("p_screen"), p.x(b["display"]), p.x(b["display_note"])) if b.get("display") else (t("p_display"), have, t("n_display")),
        (t("p_usb2"), have, t("n_usb2")),
        (t("p_usb3"), t("s_inbox"), ""),
        (t("p_ethernet"), p.x(eth["status"]), p.x(eth["note"])),
        (t("p_sd"), t("s_worproject"), t("n_sd")),
        (t("p_nvme"), t("s_inbox"), t("n_nvme")),
        (t("p_hdmi_sound"), have if b.get("hdmi_sound") else off, t("n_hdmi_sound" if b.get("hdmi_sound") else "n_no_hdmi_sound")),
        (t("p_sound"), p.x(snd["status"]), p.x(snd["note"])),
        (t("p_wifi"), t("s_depends"), t("n_wifi")),
        (t("p_fan"), t("s_none_driver"), t("n_fan")),
    ]
    return [(e(a), e(s), md(n)) for a, s, n in rows]


def firmware_card(p, b, f):
    rel, t = f["rel"], p.t
    repo = p.d["firmware"][b["firmware"]]["repo"]
    rows = []
    for name, a, sha in f["files"]:
        what = files(b)[name]
        if what:
            label = p.x(what)
        elif len(f["files"]) == 1:
            label = t("fw_image")
        else:
            label = t("fw_update" if "-from-lba34" in a["name"] else "fw_whole")
        meta = [p.size(a["size"])] if a["size"] else []
        if sha:
            meta.append('SHA-256 <code class="sha">%s</code>' % e(sha))
        rows.append((label, '<a href="%s">%s</a>' % (e(a["browser_download_url"]), e(a["name"])), "<br>".join(meta)))
    warning = (
        '<div class="pf-v6-c-alert pf-m-inline pf-m-warning warn"><div class="pf-v6-c-alert__icon">'
        '<svg class="pf-v6-svg" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true" width="1em" height="1em">'
        '<path fill-rule="evenodd" d="M10 1.5c.5 0 .9.25 1.15.68l8 14A1.33 1.33 0 0 1 18 18.2H2a1.33 1.33 0 0 1-1.15-2.02l8-14c.25-.43.65-.68 1.15-.68Zm-1.1 5.2.25 5.8h1.7l.25-5.8H8.9ZM10 13.7a1.1 1.1 0 1 0 0 2.2 1.1 1.1 0 0 0 0-2.2Z"/></svg></div>'
        '<p class="pf-v6-c-alert__title"><span class="pf-v6-screen-reader">%s: </span>%s</p>'
        '<div class="pf-v6-c-alert__description"><p>%s</p></div></div>' % (
            e(t("note")), e(t("warn_title", short=b["title"])), e(t("warn"))))
    lede = p.lede(t("fw_lede", name=b["name"], repo=repo.split("/")[1], tag=rel["tag_name"], url=rel["html_url"], date=rel["published_at"][:10]))
    p.card("firmware", t("fw_title"), lede + warning + p.kv(rows))


def related(p, boards, b):
    def names(some):
        return p.t("list").join('<a href="%s/windows/%s/">%s</a>' % (BASE[p.lang], o["slug"], e(o["title"])) for o in some)
    # "JLCLab (LCKFB) TaishanPi 4M" -> "JLCLab (LCKFB)"
    maker = b.get("maker") or ("Orange Pi" if b["name"].startswith("Orange Pi") else b["name"].removesuffix(b["title"]).strip() or b["name"].split()[0])
    same = [o for o in boards if o is not b and o["name"].startswith(maker)]
    chip = [o for o in boards if base_chip(o) == base_chip(b)]
    at = chip.index(b)
    # The next ones in the list, round and round: every page is linked from others.
    chip = [o for o in chip[at + 1:] + chip[:at] if o not in same][:6]
    rows = [(p.t("o_maker", maker=maker), names(same), None)] if same else []
    if chip:
        rows.append((p.t("o_chip", base=base_chip(b)), names(chip), None))
    rows.append((p.t("o_all"), p.md(p.t("o_all_text", base=SITE + BASE[p.lang])).replace(SITE, ""), None))
    return rows


def board_page(d, b, f, status, drv, lang, size):
    p = Page(d, lang, size)
    t, md, chip = p.t, p.md, d["chip"][base_chip(b)]
    ours, name, gpu = b["support"] == "supported", b["name"], chip["gpu"]
    fwrepo = "https://github.com/" + d["firmware"][b["firmware"]]["repo"]
    level = d["support"][b["support"]]
    has_npu = f["npu"] == "yes" if ours else bool(f["npu"])
    rel = f["rel"]

    lede = t("lede_ours" if ours else "lede_other", name=name, gpu=gpu, base=base_chip(b), fwrepo=fwrepo)
    p.card("overview", t("overview"), p.lede(lede) + p.kv([
        (t("k_support"), "<strong>%s</strong>" % e(p.x(level["name"])), md(p.x(level["means"]))),
        (t("k_chip"), e(b["chip"]), e(t("k_gpu_is", gpu=gpu))),
        (t("k_windows"), md(p.x(chip["windows"])), None),
        (t("k_firmware"), '<a href="#firmware">%s</a>%s%s' % (e(rel["tag_name"]), t("comma"), e(rel["published_at"][:10])), None),
        (t("k_drivers"), drivers_kv(p, drv), None),
    ]))
    rows = parts_ours(p, b, f, status) if ours else parts_other(p, b, f)
    lede = t("works_lede") if ours else t("expect_lede_confirmed" if b["support"] == "confirmed" else "expect_lede")
    title = t("works" if ours else "expect")
    p.card("status", title, p.lede(lede), p.table(title, (t("c_part"), t("c_state"), t("c_notes")), rows, (22, 20, 58)))
    firmware_card(p, b, f)

    link = "[%s](%s)" % (drv[1]["name"], drv[1]["browser_download_url"])
    items = []
    for s in d["install"][b["install"]]:
        item = "<p>%s</p>" % md(p.x(s["text"], drivers=link))
        if s.get("code"):
            item += "<pre><code>%s</code></pre>" % e(s["code"])
        if s.get("after"):
            item += "<p>%s</p>" % md(p.x(s["after"]))
        items.append("<li>%s</li>" % item)
    p.card("install", t("steps_ours" if ours else "steps"), '<div class="pf-v6-c-content steps"><ol>%s</ol></div>' % "".join(items))
    notes = b.get("notes", []) + chip.get("notes", [])
    if notes:
        p.card("notes", t("notes"), '<div class="pf-v6-c-content steps"><ul>%s</ul></div>' % "".join("<li>%s</li>" % md(p.x(n)) for n in notes))
    form = d["report"] + "&" + urllib.parse.urlencode({"title": "Board report: " + name, "board": "%s, %s" % (name, b["chip"])})
    p.card("report", t("report"), p.lede(t("report_ours" if ours else "report_other", name=name)) + '<p class="card-action">%s</p>' % p.button(form, t("report_button")))

    rows = []
    if b.get("docs"):
        en, url, zh = b["docs"]
        rows.append((t("m_board"), md("[%s](%s)" % (zh if p.i else en, url)), None))
    if not ours:
        rows.append((t("m_guide"), md(t("m_guide_text")), md(t("m_guide_meta"))))
    rows += [(t("m_drivers"), md(t("m_drivers_text")), md(t("m_drivers_meta"))),
             (t("m_gpu"), md(t("m_gpu_text")), md(t("m_gpu_meta", gpu=gpu)))]
    if has_npu:
        rows.append((t("m_npu"), md(t("m_npu_text")), md(t("m_npu_meta"))))
    rows += [(t("m_fw"), '<a href="%s">%s</a>' % (e(fwrepo), e(fwrepo.split("/")[-1])), md(t("m_fw_meta"))),
             (t("m_trouble"), md(t("m_trouble_text")), md(t("m_trouble_meta")))]
    p.card("projects", t("more"), p.kv(rows))
    p.card("others", t("others"), p.kv(related(p, d["boards"], b)))

    path = "/windows/%s/" % b["slug"]
    trail = [(t("home"), BASE[lang] + "/"), (t("windows"), BASE[lang] + "/windows/"), (b["title"], BASE[lang] + path)]
    npu = t("desc_npu_try" if b["support"] == "try" else "desc_npu") if has_npu else ""
    kind = {"supported": "desc_ours", "confirmed": "desc_confirmed", "try": "desc_try"}[b["support"]]
    description = t(kind, short=b["title"], chip=chip_label(p, b), gpu=gpu, npu=npu)
    title, h1 = t("title", short=b["title"], chip=chip_label(p, b)), t("h1", name=name, chip=chip_label(p, b))
    date = max(str(d["updated"]), rel["published_at"][:10], drv[0]["published_at"][:10])
    article = {"@type": "TechArticle", "headline": h1, "description": description, "inLanguage": HTML_LANG[lang],
               "url": SITE + BASE[lang] + path, "mainEntityOfPage": SITE + BASE[lang] + path, "dateModified": date, "author": AUTHOR,
               "about": [{"@type": "Thing", "name": name}, {"@type": "Thing", "name": "Windows 11 on Arm"}]}
    return result(p, path, title, description, trail, h1, p.button("#firmware", t("download")), [article], date) | {"type": "article"}


def overview_page(d, all_facts, drv, lang, size):
    p = Page(d, lang, size)
    t, count = p.t, len(d["boards"])
    p.card("about", t("overview"), p.lede(t("all_lede", count=count), t("all_lede2")))
    rows = [(p.x(s["name"]), e(p.x(s["means"])), None) for s in d["support"].values()]
    p.card("levels", t("levels"), p.kv(rows + [(t("port"), e(t("port_means")), None)]))
    for name, chip in d["chip"].items():
        rows = []
        for b in d["boards"]:
            if base_chip(b) != name:
                continue
            f = all_facts[b["slug"]]
            if b.get("status"):
                words = [t(CELLS[f[k]]) for k in ("gpu", "video", "npu", "ethernet")]
            else:
                have, off = t("s_available"), t("s_off")
                gpu = t("s_confirmed") if b["support"] == "confirmed" else have
                words = [gpu if f["gpu"] else off, have if f["video"] else off, have if f["npu"] else off, p.x(d["ethernet"][b["ethernet"]]["status"])]
            label = b["name"] + ("（%s）" % b["zh"] if p.i and b.get("zh") else "")
            rows.append(['<a href="%s/windows/%s/">%s</a>' % (BASE[lang], b["slug"], e(label)), e(b["chip"]), e(p.x(d["support"][b["support"]]["name"]))]
                        + [e(w) for w in words])
        body = p.lede(p.x(chip["overview"]), "Windows 11: " + p.x(chip["windows"]))
        p.card(name.lower(), name, body, p.table(name, (t("c_board"), t("k_chip"), t("k_support"), t("p_gpu"), t("p_video"), t("p_npu"), t("p_ethernet")), rows, (20, 12, 15, 15, 10, 9, 19)))
    path = "/windows/"
    trail = [(t("home"), BASE[lang] + "/"), (t("windows"), BASE[lang] + path)]
    date = max([str(d["updated"]), drv[0]["published_at"][:10]] + [f["rel"]["published_at"][:10] for f in all_facts.values()])
    description = t("all_description", count=count)
    ld = {"@type": "CollectionPage", "name": t("all_h1"), "description": description, "inLanguage": HTML_LANG[lang], "url": SITE + BASE[lang] + path,
          "dateModified": date, "author": AUTHOR, "mainEntity": {"@type": "ItemList", "itemListElement": [
              {"@type": "ListItem", "position": i + 1, "name": b["name"], "url": "%s%s/windows/%s/" % (SITE, BASE[lang], b["slug"])}
              for i, b in enumerate(d["boards"])]}}
    return result(p, path, t("all_title"), description, trail, t("all_h1"), "", [ld], date)


def pages(d, src, size):
    """Every page below /windows/ and /zh/windows/."""
    status, drv = src.status(), src.drivers()
    all_facts = {b["slug"]: facts(d, b, src, status) for b in d["boards"]}
    out = []
    for lang in LANGS:
        out.append(overview_page(d, all_facts, drv, lang, size))
        out += [board_page(d, b, all_facts[b["slug"]], status, drv, lang, size) for b in d["boards"]]
    return out
