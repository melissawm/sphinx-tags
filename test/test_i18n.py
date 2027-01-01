"""Tests for gettext extraction and translation of the tags directive"""

import re
from pathlib import Path

import pytest

from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po
from sphinx.testing.util import SphinxTestApp

DOCUMENTS = [
    "rst_argument",
    "rst_content",
    "md_argument",
    "md_content",
    "ipynb_argument",
    "ipynb_content",
]


def run_with_badges(buildername: str, **confoverrides):
    """Run a test with tags_create_badges disabled (links) and enabled (badges)."""
    params = []
    for badges, name in ((False, "links"), (True, "badges")):
        overrides = {"tags_create_badges": badges, **confoverrides}
        params.append(
            pytest.param(
                marks=pytest.mark.sphinx(
                    buildername,
                    testroot="i18n",
                    srcdir=f"i18n-{buildername}-{name}",
                    confoverrides=overrides,
                )
            )
        )
    return pytest.mark.parametrize((), params, ids=["links", "badges"])


def _compile_catalogs(srcdir: Path) -> None:
    for po_path in (srcdir / "locale").rglob("*.po"):
        with open(po_path, "rb") as po_file:
            catalog = read_po(po_file)
        with open(po_path.with_suffix(".mo"), "wb") as mo_file:
            write_mo(mo_file, catalog)


@run_with_badges("gettext")
def test_gettext_extracts_only_intro_text(app: SphinxTestApp):
    app.build(force_all=True)

    for docname in DOCUMENTS:
        pot_path = Path(app.outdir) / f"{docname}.pot"
        assert pot_path.is_file()
        with open(pot_path, encoding="utf8") as f:
            msgids = [message.id for message in read_po(f)]

        assert "Tags in this page:" in msgids
        # The tag names and the combined paragraph are not extracted.
        assert "tag_1" not in msgids
        assert "tag2" not in msgids
        assert "Tags in this page: tag_1" not in msgids


@run_with_badges("html", language="zh_TW")
def test_translated_intro_keeps_links_and_badges(app: SphinxTestApp):
    _compile_catalogs(Path(app.srcdir))
    app.build(force_all=True)

    for docname in DOCUMENTS:
        html = (Path(app.outdir) / f"{docname}.html").read_text(encoding="utf8")
        assert "本頁標記：" in html
        # Tag names stay untranslated even though the catalog has entries.
        assert "TAG1_TRANSLATED" not in html
        assert "TAG2_TRANSLATED" not in html
        assert "tag_1" in html
        assert "tag2" in html
        assert "_tags/tag_1" in html
        assert "_tags/tag2" in html
        if app.config.tags_create_badges:
            assert html.count("sd-badge") >= 2
        else:
            assert html.count('class="reference external"') >= 2


@pytest.mark.sphinx("xml", testroot="i18n", srcdir="i18n-xml")
def test_xml_builder_visits_intro_text(app: SphinxTestApp):
    app.build(force_all=True)

    for docname in DOCUMENTS:
        xml = (Path(app.outdir) / f"{docname}.xml").read_text(encoding="utf8")
        assert "<_TagsIntroText" in xml
        assert "Tags in this page:" in xml
        assert "tag_1" in xml
        assert "tag2" in xml


@pytest.mark.sphinx(
    "xml",
    testroot="i18n",
    srcdir="i18n-xml-translated",
    confoverrides={"language": "zh_TW"},
)
def test_translated_intro_is_marked_translated(app: SphinxTestApp):
    _compile_catalogs(Path(app.srcdir))
    app.build(force_all=True)

    for docname in DOCUMENTS:
        xml = (Path(app.outdir) / f"{docname}.xml").read_text(encoding="utf8")
        assert re.search(r'<_TagsIntroText[^>]*translated="1"', xml)
        assert "本頁標記：" in xml
        # Tag names stay untranslated even though the catalog has entries.
        assert "TAG1_TRANSLATED" not in xml
        assert "tag_1" in xml
        assert "tag2" in xml
