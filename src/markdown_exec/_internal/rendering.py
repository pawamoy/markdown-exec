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

# Markdown extensions and helpers.

from __future__ import annotations

import re
from contextlib import contextmanager
from functools import cache
from textwrap import indent
from typing import TYPE_CHECKING, Any
from warnings import warn

from markdown import Markdown
from markdown.util import ETX, HTML_PLACEHOLDER_RE, STX
from markupsafe import Markup

from markdown_exec._internal.processors import (
    HeadingReportingTreeprocessor,
    IdPrependingTreeprocessor,
    InsertHeadings,
    RemoveHeadings,
)

if TYPE_CHECKING:
    from collections.abc import Generator
    from xml.etree.ElementTree import Element

    from markdown import Extension


def code_block(language: str, code: str, **options: str) -> str:
    """Format code as a code block.

    Parameters:
        language: The code block language.
        code: The source code to format.
        **options: Additional options passed from the source, to add back to the generated code block.

    Returns:
        The formatted code block.
    """
    opts = " ".join(f'{opt_name}="{opt_value}"' for opt_name, opt_value in options.items())
    # Markdown removes STX and ETX before parsing fences, which can join backtick runs.
    normalized_code = code.replace(STX, "").replace(ETX, "")
    longest_run = max((len(match[0]) for match in re.finditer(r"`+", normalized_code)), default=0)
    # Keep output inside the code block so it cannot inject executable fences or HTML.
    fence = "`" * max(8, longest_run + 1)
    return f"{fence}{language} {opts}\n{code}\n{fence}"


def tabbed(*tabs: tuple[str, str]) -> str:
    """Format tabs using `pymdownx.tabbed` extension.

    Parameters:
        *tabs: Tuples of strings: title and text.

    Returns:
        The formatted tabs.
    """
    parts = []
    for title, text in tabs:
        title = title.replace(r"\|", "|").strip()  # noqa: PLW2901
        parts.append(f'=== "{title}"')
        parts.append(indent(text, prefix=" " * 4))
        parts.append("")
    return "\n".join(parts)


def _hide_lines(source: str) -> str:
    """Remove marked lines and ranges from the displayed source."""
    lines = []
    hidden = False
    for line in source.split("\n"):
        # Range markers contain the single-line marker, so check them first.
        if "markdown-exec: hide-start" in line:
            hidden = True
        elif "markdown-exec: hide-end" in line:
            hidden = False
        elif not hidden and "markdown-exec: hide" not in line:
            lines.append(line)
    return "\n".join(lines).strip()


def add_source(
    *,
    source: str,
    location: str,
    output: str,
    language: str,
    tabs: tuple[str, str],
    result: str = "",
    **extra: str,
) -> str:
    """Add source code block to the output.

    Parameters:
        source: The source code block.
        location: Where to add the source (above, below, tabbed-left, tabbed-right, console).
        output: The current output.
        language: The code language.
        tabs: Tabs titles (if used).
        result: Syntax to use when concatenating source and result with "console" location.
        **extra: Extra options added back to source code block.

    Raises:
        ValueError: When the given location is not supported.

    Returns:
        The updated output.
    """
    source = _hide_lines(source)
    if location == "console":
        return code_block(result or language, source + "\n" + output, **extra)

    source_block = code_block(language, source, **extra)
    if location == "above":
        return source_block + "\n\n" + output
    if location == "below":
        return output + "\n\n" + source_block
    if location == "block":
        return source_block + f'\n\n<div class="result" markdown="1" >\n\n{output}\n\n</div>'
    # YORE: Bump 2: Remove block.
    if location == "material-block":
        warn(
            "The `material-block` source display option is deprecated and renamed `block`.",
            DeprecationWarning,
            stacklevel=0,
        )
        return source_block + f'\n\n<div class="result" markdown="1" >\n\n{output}\n\n</div>'

    source_tab_title, result_tab_title = tabs
    if location == "tabbed-left":
        return tabbed((source_tab_title, source_block), (result_tab_title, output))
    if location == "tabbed-right":
        return tabbed((result_tab_title, output), (source_tab_title, source_block))

    raise ValueError(f"unsupported location for sources: {location}")


class MarkdownConfig:
    """This class returns a singleton used to store Markdown extensions configuration.

    You don't have to instantiate the singleton yourself:
    we provide it as [`markdown_config`][markdown_exec.markdown_config].
    """

    _singleton: MarkdownConfig | None = None

    def __new__(cls) -> MarkdownConfig:  # noqa: PYI034
        """Return the singleton instance."""
        if cls._singleton is None:
            cls._singleton = super().__new__(cls)
        return cls._singleton

    def __init__(self) -> None:
        self.exts: list[str] | None = None
        """The Markdown extensions."""
        self.exts_config: dict[str, dict[str, Any]] | None = None
        """The extensions configuration."""

    def save(self, exts: list[str], exts_config: dict[str, dict[str, Any]]) -> None:
        """Save Markdown extensions and their configuration.

        Parameters:
            exts: The Markdown extensions.
            exts_config: The extensions configuration.
        """
        self.exts = exts
        self.exts_config = exts_config

    def reset(self) -> None:
        """Reset Markdown extensions and their configuration."""
        self.exts = None
        self.exts_config = None


markdown_config = MarkdownConfig()
"""This object can be used to save the configuration of your Markdown extensions.

For example, we use it to store the configuration that was read from `mkdocs.yml`
or `zensical.toml`:

```python
from markdown_exec import markdown_config

# ...in relevant events/hooks, access and modify extensions and their configs, then:
markdown_config.save(extensions, extensions_config)
```

See the actual event hook: [`on_config`][markdown_exec.MarkdownExecPlugin.on_config].
See the [`save`][markdown_exec.MarkdownConfig.save]
and [`reset`][markdown_exec.MarkdownConfig.reset] methods.

Without it, Markdown Exec will rely on the `registeredExtensions` attribute
of the original Markdown instance, which does not forward everything
that was configured, notably extensions like `tables`. Other extensions
such as `attr_list` are visible, but fail to register properly when
reusing their instances. It means that the rendered HTML might differ
from what you expect (tables not rendered, attribute lists not injected,
emojis not working, etc.).
"""


@cache
def _register_headings_processors(md: Markdown) -> None:
    md.treeprocessors.register(
        InsertHeadings(md),
        InsertHeadings.name,
        priority=75,  # right before markdown.blockprocessors.HashHeaderProcessor
    )
    md.treeprocessors.register(
        RemoveHeadings(md),
        RemoveHeadings.name,
        priority=4,  # right after toc
    )


def _mimic(md: Markdown, headings: list[Element], *, update_toc: bool = True) -> Markdown:
    new_md = Markdown()
    extensions: list[Extension | str] = markdown_config.exts or list(md.registeredExtensions)  # ty:ignore[invalid-assignment]
    extensions_config: dict[str, dict[str, Any]] = markdown_config.exts_config or {}

    # Zensical's preview extension requires the page's link processor.
    # Inner renderers do not inherit that processor because Zensical already
    # rewrites links in the generated HTML when rendering the page.
    extensions = [ext for ext in extensions if getattr(ext, "name", ext) != "zensical.extensions.preview"]

    # Needed for Zensical. TODO: not anymore since Zensical 0.0.57.
    if "tables" not in extensions:
        extensions.append("tables")
    if "md_in_html" not in extensions:
        extensions.append("md_in_html")

    new_md.registerExtensions(extensions, extensions_config)
    new_md.treeprocessors.register(
        IdPrependingTreeprocessor(md, ""),
        IdPrependingTreeprocessor.name,
        priority=4,  # right after 'toc' (needed because that extension adds ids to headings)
    )
    new_md._original_md = md  # ty:ignore[missing-attribute]

    if update_toc:
        _register_headings_processors(md)
        new_md.treeprocessors.register(
            HeadingReportingTreeprocessor(new_md, headings),
            HeadingReportingTreeprocessor.name,
            priority=1,  # Close to the end.
        )

    return new_md


@contextmanager
def _id_prefix(md: Markdown, prefix: str | None) -> Generator[None]:
    MarkdownConverter.counter += 1
    id_prepending_processor = md.treeprocessors[IdPrependingTreeprocessor.name]
    id_prepending_processor.id_prefix = prefix if prefix is not None else f"exec-{MarkdownConverter.counter}--"  # ty:ignore[missing-attribute]
    try:
        yield
    finally:
        id_prepending_processor.id_prefix = ""  # ty:ignore[missing-attribute]


class MarkdownConverter:
    """Helper class to avoid breaking the original Markdown instance state."""

    counter: int = 0
    """A counter to generate unique IDs for code blocks."""

    def __init__(self, md: Markdown, *, update_toc: bool = True) -> None:
        self._md_ref: Markdown = md
        self._headings: list[Element] = []
        self._update_toc = update_toc

    @property
    def _original_md(self) -> Markdown:
        return getattr(self._md_ref, "_original_md", self._md_ref)

    def _report_headings(self, markup: Markup, md: Markdown) -> None:
        def restash(match: re.Match[str]) -> str:
            html = md.postprocessors["raw_html"].run(match.group(0))
            return self._original_md.htmlStash.store(html)

        # Resolve placeholders in their own stash before passing heading copies to the outer conversion.
        for heading in self._headings:
            for element in heading.iter():
                # Preserve AtomicString values so inline processing does not reinterpret code.
                if element.text:
                    element.text = type(element.text)(HTML_PLACEHOLDER_RE.sub(restash, element.text))
                if element.tail:
                    element.tail = type(element.tail)(HTML_PLACEHOLDER_RE.sub(restash, element.tail))

        self._original_md.treeprocessors[InsertHeadings.name].headings[markup] = self._headings  # ty:ignore[missing-attribute]
        self._headings = []

    def convert(self, text: str, stash: dict[str, str] | None = None, id_prefix: str | None = None) -> Markup:
        """Convert Markdown text to safe HTML.

        Parameters:
            text: Markdown text.
            stash: An HTML stash.

        Returns:
            Safe HTML.
        """
        md = _mimic(self._original_md, self._headings, update_toc=self._update_toc)

        # convert markdown to html
        with _id_prefix(md, id_prefix):
            converted = md.convert(text)

        # restore html from stash
        for placeholder, stashed in (stash or {}).items():
            converted = converted.replace(placeholder, stashed)

        markup = Markup(converted)  # noqa: S704

        # pass headings to upstream conversion layer
        if self._update_toc:
            self._report_headings(markup, md)

        return markup
