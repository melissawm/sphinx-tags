"""Sphinx extension to create tags for documentation pages."""

import json
import os
import re
from fnmatch import fnmatch
from pathlib import Path
from typing import List, Optional

from docutils import nodes
from sphinx import addnodes
from sphinx.errors import ExtensionError
from sphinx.util.docutils import SphinxDirective
from sphinx.util.logging import getLogger
from sphinx.util.matching import get_matching_files
from sphinx.util.rst import textwidth

__version__ = "0.4"

logger = getLogger("sphinx-tags")


class _TagsIntroText(nodes.inline, addnodes.translatable):
    """Inline node holding the intro text of the tags paragraph.

    The paragraph itself cannot be translated as a whole, because that would
    replace the generated tag links and badges with plain text. Only this
    intro text is extracted and translated.
    """

    def preserve_original_messages(self):
        self["raw_text"] = self.astext()

    def extract_original_messages(self):
        text = self.get("raw_text", self.astext())
        return [text] if text else []

    def apply_translated_message(self, original_message, translated_message):
        self.children = []
        self += nodes.Text(translated_message)
        self["translated"] = True


def _visit_tags_intro_text(self, node):
    self.visit_inline(node)


def _depart_tags_intro_text(self, node):
    self.depart_inline(node)


class TagLinks(SphinxDirective):
    """Custom directive for adding tags to Sphinx-generated files.

    Loosely based on https://stackoverflow.com/questions/18146107/how-to-add-blog-style-tags-in-restructuredtext-with-sphinx

    See also https://docutils.sourceforge.io/docs/howto/rst-directives.html

    This directive can be used with arguments and with content.

    1. With arguments:

        .. raw:: rst
            .. tags:: tag1, tag2, tag3

    2. With (multiline) content:

        .. raw:: rst
            .. tags::

                tag1, tag2,
                tag3
    """

    # Sphinx directive class attributes
    required_arguments = 0
    optional_arguments = 1  # Arbitrary, split on separator
    final_argument_whitespace = True
    has_content = True
    final_argument_whitespace = True
    # Custom attributes
    separator = ","

    def run(self):
        if not (self.arguments or self.content):
            raise ExtensionError("No tags passed to 'tags' directive.")

        # self.content: StringList(['different, tags,', 'separated'],
        #                          items=[(path, lineno), (path, lineno)])
        page_tags = _split_tags([*self.arguments, *self.content])

        # validate if tags meet the requirements set by config
        self.validate(page_tags)

        tag_dir = Path(self.env.app.srcdir) / self.env.app.config.tags_output_dir
        result = nodes.paragraph()
        result["classes"] = ["tags"]
        # The paragraph contains generated tag links/badges, so it must not be
        # translated as a whole; tag names are not translated either. Only the
        # intro text comes from configuration and is translatable.
        result["translatable"] = False
        intro = _TagsIntroText(text=self.env.app.config.tags_intro_text)
        self.set_source_info(intro)
        result += intro
        result += nodes.Text(" ")
        count = 0

        current_doc_dir = Path(self.env.doc2path(self.env.docname)).parent
        relative_tag_dir = Path(os.path.relpath(tag_dir, current_doc_dir))

        for tag in page_tags:
            count += 1
            # We want the link to be the path to the _tags folder, relative to
            # this document's path where
            #
            #  - self.env.app.config.tags_output_dir
            # |
            #  - subfolder
            #   |
            #    - current_doc_path

            file_basename = _normalize_tag(tag, dashes=True)

            if self.env.app.config.tags_create_badges:
                result += self._get_badge_node(tag, file_basename, relative_tag_dir)
                tag_separator = " "
            else:
                result += self._get_plaintext_node(tag, file_basename)
                tag_separator = f"{self.separator} "
            if not count == len(page_tags):
                result += nodes.inline(text=tag_separator)

        # register tags to global metadata for document
        self.env.metadata[self.env.docname]["tags"] = page_tags

        return [result]

    def validate(self, page_tags):
        """Validate each tag against the allowed tag names and tag count constraints."""

        tags_allowed_tag_names_regex = self.env.app.config.tags_allowed_tag_names_regex
        minimum_tag_count = self.env.app.config.tags_minimum_tag_count
        maximum_tag_count = self.env.app.config.tags_maximum_tag_count

        logger.verbose(
            f"Validating tags {page_tags} with constraints: regex {tags_allowed_tag_names_regex}, min {minimum_tag_count}, max {maximum_tag_count}"
        )
        count = len(page_tags)

        if minimum_tag_count >= 0 and count < minimum_tag_count:
            raise ExtensionError(
                f"Minimum tag count of {minimum_tag_count} not met for tags {page_tags} (count: {count})."
            )

        if 0 <= maximum_tag_count < count:
            raise ExtensionError(
                f"Maximum tag count of {maximum_tag_count} exceeded for tags {page_tags} (count: {count})."
            )

        if tags_allowed_tag_names_regex:
            for tag in page_tags:
                if not any(
                    re.fullmatch(pattern, tag)
                    for pattern in tags_allowed_tag_names_regex
                ):
                    raise ExtensionError(
                        f"Tag '{tag}' is not in the list of allowed tag names."
                    )

    def _get_plaintext_node(self, tag: str, file_basename: str) -> List[nodes.Node]:
        """Get a plaintext reference link for the given tag"""
        link = Path(self.env.app.config.tags_output_dir) / f"{file_basename}/"
        return nodes.reference(refuri="/" + str(link), text=tag)

    def _get_badge_node(
        self, tag: str, file_basename: str, relative_tag_dir: Path
    ) -> List[nodes.Node]:
        """Get a sphinx-design reference badge for the given tag"""
        from sphinx_design.badges_buttons import XRefBadgeRole

        # Required to set Inliner state, since we're directly creating a role object.
        # Typically this would be done when parsing the role from document text.
        text_nodes, messages = self.state.inline_text("", self.lineno)

        # Ref paths always use forward slashes, even on Windows
        tag_ref = f"{tag} <{relative_tag_dir.as_posix()}/{file_basename}>"
        tag_color = self._get_tag_color(tag)
        tag_badge = XRefBadgeRole(tag_color)
        return tag_badge(
            name=f"bdg-ref-{tag_color}",
            rawtext=tag,
            text=tag_ref,
            lineno=self.lineno,
            inliner=self.state.inliner,
        )[0]

    def _get_tag_color(self, tag: str) -> str:
        """Check for a matching user-defined color for a given tag.
        Defaults to theme's primary color.
        """
        tag_colors = self.env.app.config.tags_badge_colors or {}
        for pattern, color in tag_colors.items():
            if fnmatch(tag, pattern):
                return color
        return "primary"


class Tag:
    """A tag contains entries"""

    def __init__(self, name):
        self.items = []
        self.name = _normalize_display_tag(name)
        self.file_basename = _normalize_tag(name, dashes=True)

    def create_file(
        self,
        items,
        extension,
        tags_output_dir,
        srcdir,
        tags_page_title,
        tags_page_header,
    ):
        """Create file with list of documents associated with a given tag using the :doc: reference.

        This file is reached as a link from the tag name in each documentation
        file, or from the tag overview page.

        If we are using md files, generate and md file; otherwise, go with rst.

        Parameters
        ----------

        tags_output_dir : Path
            path where the file for this tag will be created
        items : list
            list of files associated with this tag (instance of Entry)
        extension : {["rst"], ["md"], ["rst", "md"]}
            list of file extensions used.
        srcdir : str
            root folder for the documentation (usually, project/docs)
        tags_page_title: str
            the title of the tag page, after which the tag is listed (e.g. "Tag: programming")
        tags_page_header: str
            the words after which the pages with the tag are listed (e.g. "With this tag: Hello World")
        tag_intro_text: str
            the words after which the tags of a given page are listed (e.g. "Tags: programming, python")


        """
        # Get sorted file paths for tag pages, relative to /docs/_tags
        tag_page_paths = sorted([i.relpath(srcdir) for i in items])
        ref_label = f"sphx_tag_{self.file_basename}"

        content = []
        if "md" in extension:
            filename = f"{self.file_basename}.md"
            content.append(f"({ref_label})=")
            content.append(f"# {tags_page_title}: {self.name}")
            content.append("")
            content.append(f"{tags_page_header}")
            content.append("")
            for path in tag_page_paths:
                content.append(
                    f"- {{doc}}`/{path.as_posix().removesuffix(path.suffix)}`"
                )
        else:
            filename = f"{self.file_basename}.rst"
            header = f"{tags_page_title}: {self.name}"
            content.append(f".. _{ref_label}:")
            content.append("")
            content.append(header)
            content.append("#" * textwidth(header))
            content.append("")
            content.append(f"{tags_page_header}")
            content.append("")
            for path in tag_page_paths:
                content.append(f"- :doc:`/{path.as_posix().removesuffix(path.suffix)}`")

        content.append("")
        with open(
            os.path.join(srcdir, tags_output_dir, filename), "w", encoding="utf8"
        ) as f:
            f.write("\n".join(content))


class Entry:
    """Tags to pages map"""

    def __init__(self, entrypath: Path):
        self.filepath = entrypath
        # self.tags = tags
        # Read tags (for the first time) to create the tag pages
        text = self.filepath.read_text(encoding="utf8")
        lines = text.split("\n")
        if self.filepath.suffix == ".rst":
            self.tags = _read_rst_tags(lines)
        elif self.filepath.suffix == ".md":
            self.tags = _read_md_tags(lines)
        elif self.filepath.suffix == ".ipynb":
            self.tags = _read_ipynb_tags(text)
        else:
            raise ValueError(
                "Unknown file extension. Currently, only .rst, .md .ipynb are supported."
            )

    def assign_to_tags(self, tag_dict):
        """Append ourself to tags"""
        for tag in self.tags:
            if tag not in tag_dict:
                tag_dict[tag] = Tag(tag)
            tag_dict[tag].items.append(self)

    def relpath(self, root_dir) -> Path:
        """Get this entry's path relative to the given root directory"""
        return Path(os.path.relpath(self.filepath, root_dir))


# Directives whose content is not parsed as markup, so a tags directive inside one of
# these is only an example, not a real tag
LITERAL_DIRECTIVES = {
    "code",
    "code-block",
    "code-cell",
    "doctest",
    "ipython",
    "literalinclude",
    "math",
    "parsed-literal",
    "raw",
    "sourcecode",
    "testcleanup",
    "testcode",
    "testoutput",
    "testsetup",
}

RST_DIRECTIVE_RE = re.compile(r"^\.\.\s+(?P<name>[\w:-]+)::(?P<args>.*)$")
# Leading whitespace and any bullets or enumerators, e.g. "- " or "  1. "
LIST_PREFIX_RE = re.compile(r"^\s*(?:(?:[-*+•]|\(?(?:\d+|[a-zA-Z#])[.)])\s+)*")
MD_FENCE_RE = re.compile(r"^(?P<marker>`{3,}|~{3,}|:{3,})(?P<info>.*)$")
MD_DIRECTIVE_RE = re.compile(r"^\{(?P<name>[^}]+)\}(?P<args>.*)$")


def _split_tags(lines: List[str]) -> List[str]:
    """Split comma-separated tags spread over one or more lines, and normalize them for
    display
    """
    tags = [_normalize_display_tag(tag) for tag in ",".join(lines).split(",")]
    return [tag for tag in tags if tag]


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def _content_indent(line: str) -> int:
    """Get the column where a line's content starts, after any list markers"""
    return LIST_PREFIX_RE.match(line).end()


def _is_rst_comment(text: str, next_line: str) -> bool:
    """Check if (stripped) text that isn't a directive starts an rst comment, i.e. explicit
    markup that is not a target, footnote/citation, or substitution definition
    """
    if text == "..":
        # If followed by a blank line, this is an empty comment, which has no content
        return bool(next_line.strip())
    return text.startswith(".. ") and not text[3:].lstrip().startswith(("_", "[", "|"))


def _rst_directive_content(lines: List[str], start: int, indent: int) -> List[str]:
    """Get the content lines of a directive with the given indent, beginning at ``start``"""
    content = []
    for line in lines[start:]:
        if line.strip() and _indent(line) <= indent:
            break
        content.append(line)
    return content


def _read_rst_tags(lines: List[str]) -> List[str]:
    """Get tags from the first ``.. tags::`` directive in an rst document, ignoring any
    inside literal blocks, literal directives (like ``code-block``), and comments
    """
    # While set, skip lines indented past this level (content of a literal block or comment)
    skip_indent: Optional[int] = None

    for i, line in enumerate(lines):
        if skip_indent is not None:
            if not line.strip() or _indent(line) > skip_indent:
                continue
            skip_indent = None

        indent = _content_indent(line)
        text = line[indent:].strip()
        directive = RST_DIRECTIVE_RE.match(text)
        if directive:
            if directive["name"] == "tags":
                content = _rst_directive_content(lines, i + 1, indent)
                return _split_tags([directive["args"], *content])
            is_literal = directive["name"] in LITERAL_DIRECTIVES
        else:
            next_line = lines[i + 1] if i + 1 < len(lines) else ""
            is_literal = text.endswith("::") or _is_rst_comment(text, next_line)

        if is_literal:
            skip_indent = indent

    return []


def _match_md_fence(text: str) -> Optional[re.Match]:
    """Match (stripped) text that opens or closes a backtick, tilde, or colon fence"""
    fence = MD_FENCE_RE.match(text)
    # Backtick fence info strings can't contain backticks; otherwise it's inline code
    if fence and fence["marker"][0] == "`" and "`" in fence["info"]:
        return None
    return fence


def _closes_md_fence(line: str, opening_marker: str) -> bool:
    """Check if a line closes the fence that was opened with the given marker"""
    fence = _match_md_fence(line.strip())
    return (
        fence is not None
        and fence["marker"].startswith(opening_marker)
        and not fence["info"]
    )


def _md_fence_content(lines: List[str], start: int, opening_marker: str) -> List[str]:
    """Get the content lines of a fence, beginning at ``start``"""
    content = []
    for line in lines[start:]:
        if _closes_md_fence(line, opening_marker):
            break
        content.append(line)
    return content


def _read_md_tags(lines: List[str]) -> List[str]:
    """Get tags from the first ``{tags}`` directive in a MyST document, ignoring any inside
    code blocks, literal directives (like ``{code-block}``), and HTML comments.
    Also finds ``.. tags::`` directives inside ``{eval-rst}``.
    """
    # Markers of the currently open fences, innermost last
    open_markers: List[str] = []
    # Whether the innermost open fence is literal, i.e. its content isn't parsed
    in_literal = False
    in_comment = False
    # Content indents of the current (nested) list items, after the document's own indent
    list_indents = [0]

    for i, line in enumerate(lines):
        if in_comment:
            in_comment = "-->" not in line
            continue
        if open_markers and _closes_md_fence(line, open_markers[-1]):
            open_markers.pop()
            in_literal = False
            continue
        if in_literal or not line.strip():
            continue

        while _indent(line) < list_indents[-1]:
            list_indents.pop()
        # Indented code block
        if _indent(line) - list_indents[-1] >= 4:
            continue
        indent = _content_indent(line)
        if indent > _indent(line):
            list_indents.append(indent)

        text = line[indent:].strip()
        if text.startswith("<!--"):
            in_comment = "-->" not in text
            continue
        fence = _match_md_fence(text)
        if not fence:
            continue

        marker = fence["marker"]
        directive = MD_DIRECTIVE_RE.match(fence["info"].strip())
        name = directive["name"] if directive else None
        if name == "tags":
            content = _md_fence_content(lines, i + 1, marker)
            return _split_tags([directive["args"], *content])
        if name == "eval-rst":
            if tags := _read_rst_tags(_md_fence_content(lines, i + 1, marker)):
                return tags

        open_markers.append(marker)
        in_literal = name is None or name == "eval-rst" or name in LITERAL_DIRECTIVES

    return []


def _read_ipynb_tags(text: str) -> List[str]:
    """Get tags from the first ``.. tags::`` directive in a notebook's raw rst cells,
    ignoring all other cells, which nbsphinx doesn't parse as rst
    """
    for cell in json.loads(text).get("cells", []):
        mimetype = cell.get("metadata", {}).get("raw_mimetype", "")
        if (
            cell.get("cell_type") != "raw"
            or mimetype.lower() != "text/restructuredtext"
        ):
            continue
        # Cell source may be either a single string or a list of lines
        source = "".join(cell.get("source", []))
        if tags := _read_rst_tags(source.split("\n")):
            return tags
    return []


def _normalize_tag(tag: str, dashes: bool = False) -> str:
    """Normalize a tag name to use in output filenames and tag URLs.
    Replace whitespace and other non-alphanumeric characters with dashes.

    Example: 'Tag:with (special   characters) ' -> 'tag-with-special-characters'
    """
    char = " "
    if dashes:
        char = "-"
    return re.sub(r"[\s\W]+", char, tag).lower().strip(char)


def _normalize_display_tag(tag: str) -> str:
    """Strip extra whitespace from a tag name for display purposes.

    Example: '  Tag:with (extra   whitespace) ' -> 'Tag:with (extra whitespace)'
    """
    tag = tag.replace("\\n", "\n").strip('"').strip()
    return re.sub(r"\s+", " ", tag)


def tagpage(tags, outdir, title, extension, tags_index_head):
    """Creates Tag overview page.

    This page contains a list of all available tags.

    """

    tags = list(tags.values())

    if "md" in extension:
        content = []
        content.append("---")
        content.append("orphan: true")
        content.append("---")
        content.append("")
        content.append("(tagoverview)=")
        content.append("")
        content.append(f"# {title}")
        content.append("")
        # toctree for this page
        content.append("```{toctree}")
        content.append("---")
        content.append(f"caption: {tags_index_head}")
        content.append("maxdepth: 1")
        content.append("---")
        for tag in sorted(tags, key=lambda t: t.name):
            content.append(f"{tag.name} ({len(tag.items)}) <{tag.file_basename}>")
        content.append("```")
        content.append("")
        filename = os.path.join(outdir, "tagsindex.md")
    else:
        content = []
        content.append(":orphan:")
        content.append("")
        content.append(".. _tagoverview:")
        content.append("")
        content.append(title)
        content.append("#" * textwidth(title))
        content.append("")
        # toctree for the page
        content.append(".. toctree::")
        content.append(f"    :caption: {tags_index_head}")
        content.append("    :maxdepth: 1")
        content.append("")
        for tag in sorted(tags, key=lambda t: t.name):
            content.append(
                f"    {tag.name} ({len(tag.items)}) <{tag.file_basename}.rst>"
            )
        content.append("")
        filename = os.path.join(outdir, "tagsindex.rst")

    with open(filename, "w", encoding="utf8") as f:
        f.write("\n".join(content))


def assign_entries(app):
    """Assign all found entries to their tag."""
    pages = []
    tags = {}

    # Get document paths in the project that match specified file extensions
    doc_paths = get_matching_files(
        app.srcdir,
        include_patterns=[f"**.{extension}" for extension in app.config.tags_extension],
        exclude_patterns=app.config.exclude_patterns,
    )

    for path in doc_paths:
        entry = Entry(Path(app.srcdir) / path)
        entry.assign_to_tags(tags)
        pages.append(entry)

    return tags, pages


def update_tags(app):
    """Update tags according to pages found"""
    if app.config.tags_create_tags:
        tags_output_dir = Path(app.config.tags_output_dir)

        if not os.path.exists(os.path.join(app.srcdir, tags_output_dir)):
            os.makedirs(os.path.join(app.srcdir, tags_output_dir))

        for file in os.listdir(os.path.join(app.srcdir, tags_output_dir)):
            if file.endswith("md") or file.endswith("rst"):
                os.remove(os.path.join(app.srcdir, tags_output_dir, file))

        # Create pages for each tag
        tags, pages = assign_entries(app)

        for tag in tags.values():
            tag.create_file(
                [item for item in pages if tag.name in item.tags],
                app.config.tags_extension,
                tags_output_dir,
                app.srcdir,
                app.config.tags_page_title,
                app.config.tags_page_header,
            )

        # Create tags overview page
        tagpage(
            tags,
            os.path.join(app.srcdir, tags_output_dir),
            app.config.tags_overview_title,
            app.config.tags_extension,
            app.config.tags_index_head,
        )
        logger.info("Tags updated", color="white")
    else:
        logger.info(
            "Tags were not created (tags_create_tags=False in conf.py)", color="white"
        )


def setup(app):
    """Setup for Sphinx."""

    # Create config keys (with default values)
    # These values will be updated after config-inited

    app.add_config_value("tags_create_tags", False, "html")
    app.add_config_value("tags_output_dir", "_tags", "html")
    app.add_config_value("tags_overview_title", "Tags overview", "html")
    app.add_config_value("tags_extension", ["rst"], "html")
    app.add_config_value("tags_intro_text", "Tags:", "html")
    app.add_config_value("tags_page_title", "My tags", "html")
    app.add_config_value("tags_page_header", "With this tag", "html")
    app.add_config_value("tags_index_head", "Tags", "html")
    app.add_config_value("tags_create_badges", False, "html")
    app.add_config_value("tags_badge_colors", {}, "html")
    app.add_config_value("tags_allowed_tag_names_regex", [], "html")
    app.add_config_value("tags_minimum_tag_count", -1, "html")
    app.add_config_value("tags_maximum_tag_count", -1, "html")

    # internal config values
    app.add_config_value(
        "remove_from_toctrees",
        [
            app.config.tags_output_dir,
        ],
        "html",
    )

    # Update tags
    # TODO: tags should be updated after sphinx-gallery is generated, and the
    # gallery is also connected to builder-inited. Are there situations when
    # this will not work?
    app.connect("builder-inited", update_tags)
    app.add_directive("tags", TagLinks)
    app.add_node(
        _TagsIntroText,
        html=(_visit_tags_intro_text, _depart_tags_intro_text),
        latex=(_visit_tags_intro_text, _depart_tags_intro_text),
        text=(_visit_tags_intro_text, _depart_tags_intro_text),
        man=(_visit_tags_intro_text, _depart_tags_intro_text),
        texinfo=(_visit_tags_intro_text, _depart_tags_intro_text),
        xml=(_visit_tags_intro_text, _depart_tags_intro_text),
        pseudoxml=(_visit_tags_intro_text, _depart_tags_intro_text),
    )

    return {
        "version": __version__,
        "parallel_read_safe": True,
        "parallel_write_safe": True,
        "env_version": 1,
    }
