#!/bin/sh
# Assemble patternfly-site.css from the parts of @patternfly/patternfly this
# site uses, so the page does not ship the 1.8 MB full bundle. Run from the
# repo root; it fetches the pinned package from the npm registry:
#   sh assets/patternfly/build.sh
# To upgrade, change VERSION and re-run. The output is committed; never edit
# it by hand.
set -e
VERSION=6.7.0
OUT=assets/patternfly
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
curl -fsSL "https://registry.npmjs.org/@patternfly/patternfly/-/patternfly-$VERSION.tgz" | tar xz -C "$TMP"
PKG="$TMP/package"
{
  echo "/* Built by assets/patternfly/build.sh from @patternfly/patternfly $VERSION. Do not edit. */"
  cat "$PKG/patternfly-base.css"
  for c in Page/page Masthead/masthead Button/button Card/card Backdrop/backdrop Content/content \
           DescriptionList/description-list Nav/nav JumpLinks/jump-links Alert/alert Breadcrumb/breadcrumb SkipToContent/skip-to-content \
           Table/table Table/table-grid Title/title ModalBox/modal-box Menu/menu; do
    cat "$PKG/components/$c.css"
  done
  for l in Grid/grid Bullseye/bullseye; do cat "$PKG/layouts/$l.css"; done
} > "$OUT/patternfly-site.css"
cp "$PKG/package.json" "$OUT/package.json"
# The fonts the page uses; base.css refers to them relative to the CSS file.
for f in RedHatDisplay/RedHatDisplayVF RedHatText/RedHatTextVF RedHatText/RedHatTextVF-Italic; do
  mkdir -p "$OUT/assets/fonts/$(dirname $f)"
  cp "$PKG/assets/fonts/$f.woff2" "$OUT/assets/fonts/$f.woff2"
done
wc -c "$OUT/patternfly-site.css"
