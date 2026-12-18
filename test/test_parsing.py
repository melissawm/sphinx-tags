"""Tests for detecting tags directives in source files"""

from __future__ import annotations

import json
from pathlib import Path
from textwrap import dedent

import pytest

from sphinx_tags import Entry


def _get_tags(tmp_path: Path, filename: str, source: str) -> list[str]:
    path = tmp_path / filename
    path.write_text(dedent(source), encoding="utf8")
    return Entry(path).tags


@pytest.mark.parametrize(
    "source, expected_tags",
    [
        pytest.param(
            """
            .. tags:: tag 1, tag 2
            """,
            ["tag 1", "tag 2"],
            id="arguments",
        ),
        pytest.param(
            """
            .. tags::

               tag 1, tag 2,
               tag 3

            Text after tags.
            """,
            ["tag 1", "tag 2", "tag 3"],
            id="content",
        ),
        pytest.param(
            """
            .. only:: html

               .. tags:: tag 1, tag 2

            Text after tags.
            """,
            ["tag 1", "tag 2"],
            id="nested_in_directive",
        ),
        pytest.param(
            """
            .. code-block:: rst

               .. tags:: fake 1, fake 2

            .. tags:: tag 1
            """,
            ["tag 1"],
            id="after_code_block",
        ),
        pytest.param(
            """
            .. code-block:: rst

               .. tags:: fake 1, fake 2
            """,
            [],
            id="code_block",
        ),
        pytest.param(
            """
            .. code-block:: rst
               :caption: Example

               .. tags::

                  fake 1, fake 2
            """,
            [],
            id="code_block_with_options",
        ),
        pytest.param(
            """
            .. raw:: rst

               .. tags:: fake 1, fake 2
            """,
            [],
            id="raw",
        ),
        pytest.param(
            """
            Example usage::

               .. tags:: fake 1, fake 2
            """,
            [],
            id="literal_block",
        ),
        pytest.param(
            """
            ..
               .. tags:: fake 1, fake 2
            """,
            [],
            id="comment",
        ),
        pytest.param(
            """
            This sentence mentions the ``.. tags::`` directive in prose, and continues,
            with more words.
            """,
            [],
            id="prose",
        ),
        pytest.param(
            """
            - .. tags:: tag 1, tag 2
            """,
            ["tag 1", "tag 2"],
            id="list_item",
        ),
        pytest.param(
            """
            - Example::

                .. tags:: fake 1

              .. tags:: tag 1
            """,
            ["tag 1"],
            id="list_item_after_literal_block",
        ),
        pytest.param(
            """
            - .. code-block:: rst

                 .. tags:: fake 1, fake 2
            """,
            [],
            id="list_item_code_block",
        ),
        pytest.param(
            """
            1. .. code-block:: rst

                  .. tags:: fake 1, fake 2
            """,
            [],
            id="enumerated_list_item_code_block",
        ),
        pytest.param(
            """
            ..

               .. tags:: tag 1, tag 2
            """,
            ["tag 1", "tag 2"],
            id="after_empty_comment",
        ),
        pytest.param(
            """
            .. This is a comment

               .. tags:: fake 1, fake 2
            """,
            [],
            id="text_comment",
        ),
        pytest.param(
            """
            .. math::

               .. tags:: fake 1, fake 2
            """,
            [],
            id="math",
        ),
    ],
)
def test_rst(tmp_path: Path, source: str, expected_tags: list[str]):
    assert _get_tags(tmp_path, "page.rst", source) == expected_tags


@pytest.mark.parametrize(
    "source, expected_tags",
    [
        pytest.param(
            """
            ```{tags} tag 1, tag 2
            ```
            """,
            ["tag 1", "tag 2"],
            id="arguments",
        ),
        pytest.param(
            """
            ```{tags}
            tag 1, tag 2,
            tag 3
            ```

            Text after tags.
            """,
            ["tag 1", "tag 2", "tag 3"],
            id="content",
        ),
        pytest.param(
            """
            ````{tags} tag 1, tag 2
            ````
            """,
            ["tag 1", "tag 2"],
            id="long_backtick_fence",
        ),
        pytest.param(
            """
            ~~~{tags} tag 1, tag 2
            ~~~
            """,
            ["tag 1", "tag 2"],
            id="tilde_fence",
        ),
        pytest.param(
            """
            :::{tags} tag 1, tag 2
            :::
            """,
            ["tag 1", "tag 2"],
            id="colon_fence",
        ),
        pytest.param(
            """
            :::{tags}
            tag 1, tag 2,
            tag 3
            :::
            """,
            ["tag 1", "tag 2", "tag 3"],
            id="colon_fence_content",
        ),
        pytest.param(
            """
            ````{note}
            ```{tags} tag 1, tag 2
            ```
            ````
            """,
            ["tag 1", "tag 2"],
            id="nested_in_directive",
        ),
        pytest.param(
            """
            ::::{note}
            :::{tags} tag 1, tag 2
            :::
            ::::
            """,
            ["tag 1", "tag 2"],
            id="nested_in_colon_directive",
        ),
        pytest.param(
            """
            ````md
            ```{tags} fake 1, fake 2
            ```
            ````

            ```{tags} tag 1
            ```
            """,
            ["tag 1"],
            id="after_code_fence",
        ),
        pytest.param(
            """
            ````md
            ```{tags} fake 1, fake 2
            ```
            ````
            """,
            [],
            id="code_fence",
        ),
        pytest.param(
            """
            ~~~
            ```{tags} fake 1, fake 2
            ```
            ~~~
            """,
            [],
            id="tilde_code_fence",
        ),
        pytest.param(
            """
            ```text
            :::{tags} fake 1, fake 2
            :::
            ```
            """,
            [],
            id="colon_fence_in_code_fence",
        ),
        pytest.param(
            """
            ````{code-block} md
            ```{tags} fake 1, fake 2
            ```
            ````
            """,
            [],
            id="code_block_directive",
        ),
        pytest.param(
            """
            :::{code-block} md
            ```{tags} fake 1, fake 2
            ```
            :::
            """,
            [],
            id="colon_code_block_directive",
        ),
        pytest.param(
            """
            This sentence mentions the ```{tags}``` directive in prose.

            ```{tags}``` at the start of a line is inline code, not a fence.
            """,
            [],
            id="prose",
        ),
        pytest.param(
            """
            - ```{tags} tag 1, tag 2
              ```
            """,
            ["tag 1", "tag 2"],
            id="list_item",
        ),
        pytest.param(
            """
            - Item

              - Nested item

                ```{tags} tag 1, tag 2
                ```
            """,
            ["tag 1", "tag 2"],
            id="nested_list_item",
        ),
        pytest.param(
            """
            - ````md
              ```{tags} fake 1, fake 2
              ```
              ````
            """,
            [],
            id="list_item_code_fence",
        ),
        pytest.param(
            """
            ```{eval-rst}
            .. tags:: tag 1, tag 2
            ```
            """,
            ["tag 1", "tag 2"],
            id="eval_rst",
        ),
        pytest.param(
            """
            ```{eval-rst}
            .. code-block:: rst

               .. tags:: fake 1
            ```

            ```{tags} tag 1
            ```
            """,
            ["tag 1"],
            id="eval_rst_code_block",
        ),
        pytest.param(
            """
            ````{math}
            ```{tags} fake 1, fake 2
            ```
            ````
            """,
            [],
            id="math",
        ),
        pytest.param(
            """
            Example:

                ```{tags} fake 1, fake 2
                ```
            """,
            [],
            id="indented_code_block",
        ),
        pytest.param(
            """
            <!--
            ```{tags} fake 1, fake 2
            ```
            -->

            ```{tags} tag 1
            ```
            """,
            ["tag 1"],
            id="html_comment",
        ),
        pytest.param(
            """
            <!-- Comment -->

            ```{tags} tag 1
            ```
            """,
            ["tag 1"],
            id="after_single_line_html_comment",
        ),
    ],
)
def test_md(tmp_path: Path, source: str, expected_tags: list[str]):
    assert _get_tags(tmp_path, "page.md", source) == expected_tags


def _notebook(
    *cells: tuple[str, str], raw_mimetype: str | None = "text/restructuredtext"
) -> str:
    """Make notebook JSON from (cell_type, source) pairs"""
    raw_metadata = {"raw_mimetype": raw_mimetype} if raw_mimetype else {}
    return json.dumps(
        {
            "cells": [
                {
                    "cell_type": cell_type,
                    "metadata": raw_metadata if cell_type == "raw" else {},
                    "source": source.splitlines(keepends=True),
                }
                for cell_type, source in cells
            ],
            "metadata": {},
            "nbformat": 4,
            "nbformat_minor": 2,
        },
        indent=1,
    )


@pytest.mark.parametrize(
    "source, expected_tags",
    [
        pytest.param(
            _notebook(("raw", ".. tags:: tag 1, tag 2")),
            ["tag 1", "tag 2"],
            id="arguments",
        ),
        pytest.param(
            _notebook(("raw", ".. tags::\n\n   tag 1, tag 2,\n   tag 3\n")),
            ["tag 1", "tag 2", "tag 3"],
            id="content",
        ),
        pytest.param(
            _notebook(
                ("markdown", "# Title"),
                ("raw", "Text before tags.\n\n.. tags:: tag 1\n"),
            ),
            ["tag 1"],
            id="after_other_cells",
        ),
        pytest.param(
            _notebook(("raw", ".. code-block:: rst\n\n   .. tags:: fake 1, fake 2\n")),
            [],
            id="code_block",
        ),
        pytest.param(
            _notebook(
                ("markdown", "```rst\n.. tags:: fake 1, fake 2\n```"),
                ("raw", ".. tags:: tag 1"),
            ),
            ["tag 1"],
            id="markdown_cell",
        ),
        pytest.param(
            _notebook(("code", 'print(""".. tags:: fake 1, fake 2""")')),
            [],
            id="code_cell",
        ),
        pytest.param(
            _notebook(("raw", ".. tags:: fake 1, fake 2"), raw_mimetype=None),
            [],
            id="raw_cell_without_mimetype",
        ),
        pytest.param(
            _notebook(("raw", ".. tags:: fake 1, fake 2"), raw_mimetype="text/html"),
            [],
            id="raw_html_cell",
        ),
    ],
)
def test_ipynb(tmp_path: Path, source: str, expected_tags: list[str]):
    assert _get_tags(tmp_path, "page.ipynb", source) == expected_tags
