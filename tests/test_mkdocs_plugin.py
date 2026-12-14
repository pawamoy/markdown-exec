# SPDX-License-Identifier: ISC
#
# ISC License
#
# Copyright (c) 2022, Timothée Mazzucotelli and contributors
#
# Permission to use, copy, modify, and/or distribute this software for any
# purpose with or without fee is hereby granted, provided that the above
# copyright notice and this permission notice appear in all copies.
#
# THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
# WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
# MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
# ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
# WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
# ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
# OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

"""Tests for execution control through the MkDocs plugin."""

from __future__ import annotations

from io import StringIO
from typing import TYPE_CHECKING

import pytest
from markdown import Markdown
from mkdocs.config import load_config

from markdown_exec import MARKDOWN_EXEC_AUTO, formatters

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path


@pytest.fixture
def plugin_options() -> dict[str, bool]:
    """Disable execution unless a test supplies other plugin options."""
    return {"enabled": False}


@pytest.fixture
def mkdocs_md(tmp_path: Path, plugin_options: dict[str, bool]) -> Iterator[Markdown]:
    """Configure Markdown through MkDocs, including its plugin loading logic."""
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    config = load_config(
        StringIO(""),
        config_file_path=str(tmp_path / "mkdocs.yml"),
        site_name="Execution control",
        docs_dir=str(docs_dir),
        plugins=[{"markdown-exec": plugin_options}],
        markdown_extensions=["pymdownx.superfences", "attr_list"],
    )
    config = config.plugins.on_config(config)

    try:
        yield Markdown(extensions=config.markdown_extensions, extension_configs=config.mdx_configs)
    finally:
        config.plugins.on_post_build(config=config)


@pytest.mark.parametrize(
    ("plugin_options", "environment", "execute"),
    [
        ({}, None, True),
        ({"enabled": True}, None, True),
        ({"enabled": False}, None, False),
        ({}, "0", False),
        ({"enabled": True}, "0", False),
        ({"enabled": False}, "0", False),
        ({"enabled": True}, "1", True),
        ({"enabled": False}, "1", False),
    ],
)
def test_execution_switch(
    mkdocs_md: Markdown, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, environment: str | None, execute: bool
) -> None:
    """Execute only when both the plugin and the environment allow it."""
    if environment is None:
        monkeypatch.delenv("MARKDOWN_EXEC_ENABLED", raising=False)
    else:
        monkeypatch.setenv("MARKDOWN_EXEC_ENABLED", environment)

    # A file records execution independently of the rendered output.
    marker = tmp_path / "executed.txt"
    source = f'from pathlib import Path\nPath({str(marker)!r}).write_text("executed")\nprint("**Executed**")'

    html = mkdocs_md.convert(f'```python exec="on"\n{source}\n```')

    assert marker.exists() is execute
    if execute:
        assert html == "<p><strong>Executed</strong></p>"
    else:
        assert "<code>" in html
        assert "<strong>Executed</strong>" not in html


@pytest.mark.parametrize("language", formatters)
def test_disabled_languages(mkdocs_md: Markdown, language: str) -> None:
    """Render every supported language like an ordinary code block."""
    source = "example <source> & text"
    options = (
        'source="tabbed-left" result="text" session="example" html="on" returncode="1" width="80" workdir="missing"'
    )

    html = mkdocs_md.convert(f'```{language} exec="on" {options}\n{source}\n```')

    # Execution settings disappear; the result matches a block without the plugin.
    plain_md = Markdown(extensions=["pymdownx.superfences", "attr_list"])
    assert html == plain_md.convert(f"```{language}\n{source}\n```")


@pytest.mark.parametrize("exec_option", ["", 'exec="off"', 'exec="on"'])
def test_disabled_automatic_execution(
    mkdocs_md: Markdown,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    exec_option: str,
) -> None:
    """Disabling the plugin overrides automatic execution and block options."""
    monkeypatch.setattr("markdown_exec._internal.main.MARKDOWN_EXEC_AUTO", [*MARKDOWN_EXEC_AUTO, "python"])
    marker = tmp_path / "automatically-executed.txt"
    source = f'from pathlib import Path\nPath({str(marker)!r}).write_text("executed")'

    html = mkdocs_md.convert(f'```python {exec_option} source="above"\n{source}\n```')

    assert not marker.exists()
    assert "<code>" in html


@pytest.mark.parametrize("exec_option", ['exec="off"', 'exec="on"'])
def test_disabled_highlighting(mkdocs_md: Markdown, exec_option: str) -> None:
    """Preserve titles, line numbers, and highlighted lines without execution."""
    source = 'print("first")\nprint("second")'
    highlighting = 'title="example.py" linenums="1" hl_lines="2"'

    html = mkdocs_md.convert(f'```python {exec_option} source="above" {highlighting}\n{source}\n```')

    plain_md = Markdown(extensions=["pymdownx.superfences", "attr_list"])
    assert html == plain_md.convert(f"```python {highlighting}\n{source}\n```")


@pytest.mark.parametrize("use_pygments", [True, False])
@pytest.mark.parametrize(
    ("plugin_options", "environment"),
    [({"enabled": False}, "1"), ({"enabled": True}, "0")],
)
def test_disabled_attributes(
    mkdocs_md: Markdown, monkeypatch: pytest.MonkeyPatch, environment: str, use_pygments: bool
) -> None:
    """Keep ordinary fence attributes when execution is disabled."""
    monkeypatch.setenv("MARKDOWN_EXEC_ENABLED", environment)
    highlight_config = {"pymdownx.highlight": {"use_pygments": use_pygments}}
    mkdocs_md.registerExtensions(["pymdownx.highlight"], highlight_config)
    source = 'print("source")'
    attributes = '.python .example #snippet title="example.py" data-test="kept" data-result="source"'

    html = mkdocs_md.convert(f'```{{{attributes} exec="on" source="above"}}\n{source}\n```')

    plain_md = Markdown(
        extensions=["pymdownx.highlight", "pymdownx.superfences", "attr_list"], extension_configs=highlight_config
    )
    assert html == plain_md.convert(f"```{{{attributes}}}\n{source}\n```")
    assert 'data-test="kept"' in html
    assert 'data-result="source"' in html


@pytest.mark.parametrize(
    ("language", "options"),
    [
        ("tree", 'icons="on"'),
        ("pyodide", 'install="numpy" theme="monokai" height="10" version="0.27.0" assets="off"'),
        ("python", 'exec="on" width="ignored" returncode="ignored"'),
    ],
)
def test_disabled_formatter_options(mkdocs_md: Markdown, language: str, options: str) -> None:
    """Ignore language-specific options and skip execution option validation."""
    source = "example <source> & text"

    html = mkdocs_md.convert(f"```{language} {options}\n{source}\n```")

    plain_md = Markdown(extensions=["pymdownx.superfences", "attr_list"])
    assert html == plain_md.convert(f"```{language}\n{source}\n```")
