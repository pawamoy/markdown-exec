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

"""Tests for the `validator` function."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from markdown.core import Markdown

from markdown_exec import MARKDOWN_EXEC_AUTO, formatters, validator

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    ("exec_value", "expected"),
    [
        ("yes", True),
        ("YES", True),
        ("on", True),
        ("ON", True),
        ("whynot", True),
        ("true", True),
        ("TRUE", True),
        ("1", True),
        ("-1", True),
        ("0", False),
        ("no", False),
        ("NO", False),
        ("off", False),
        ("OFF", False),
        ("false", False),
        ("FALSE", False),
    ],
)
def test_validate(md: Markdown, exec_value: str, expected: bool) -> None:
    """Assert the validator returns True or False given inputs.

    Parameters:
        md: A Markdown instance.
        exec_value: The exec option value, passed from the code block.
        expected: Expected validation result.
    """
    assert validator("whatever", inputs={"exec": exec_value}, options={}, attrs={}, md=md) is expected


@pytest.mark.parametrize(
    ("environment", "execute"),
    [
        (None, True),
        ("", False),
        ("0", False),
        ("no", False),
        ("OFF", False),
        ("FaLsE", False),
        ("1", True),
        ("yes", True),
        ("ON", True),
        ("true", True),
    ],
)
def test_environment_switch(
    md: Markdown, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, environment: str | None, execute: bool
) -> None:
    """Control direct SuperFences execution with an environment variable."""
    # Change the environment after the Markdown instance has been configured.
    if environment is None:
        monkeypatch.delenv("MARKDOWN_EXEC_ENABLED", raising=False)
    else:
        monkeypatch.setenv("MARKDOWN_EXEC_ENABLED", environment)
    marker = tmp_path / "executed.txt"
    source = f'from pathlib import Path\nPath({str(marker)!r}).write_text("executed")\nprint("**Executed**")'

    html = md.convert(f'```python exec="on"\n{source}\n```')

    assert marker.exists() is execute
    if execute:
        assert html == "<p><strong>Executed</strong></p>"
    else:
        plain_md = Markdown(extensions=["pymdownx.superfences"])
        assert html == plain_md.convert(f"```python\n{source}\n```")


@pytest.mark.parametrize("language", formatters)
def test_environment_overrides_automatic_execution(
    md: Markdown, monkeypatch: pytest.MonkeyPatch, language: str
) -> None:
    """Disable all supported fences before validating their execution options."""
    monkeypatch.setenv("MARKDOWN_EXEC_ENABLED", "0")
    monkeypatch.setattr("markdown_exec._internal.main.MARKDOWN_EXEC_AUTO", [*MARKDOWN_EXEC_AUTO, language])
    source = "example <source> & text"

    html = md.convert(f'```{language} exec="on" source="above" width="invalid" returncode="invalid"\n{source}\n```')

    plain_md = Markdown(extensions=["pymdownx.superfences"])
    assert html == plain_md.convert(f"```{language}\n{source}\n```")


def test_environment_changes_between_conversions(md: Markdown, monkeypatch: pytest.MonkeyPatch) -> None:
    """Apply environment changes when reusing the same Markdown instance."""
    source = 'print("**Executed**")'
    plain_md = Markdown(extensions=["pymdownx.superfences"])
    highlighted = plain_md.convert(f"```python\n{source}\n```")

    for environment, expected in [("0", highlighted), ("1", "<p><strong>Executed</strong></p>"), ("0", highlighted)]:
        monkeypatch.setenv("MARKDOWN_EXEC_ENABLED", environment)

        html = md.reset().convert(f'```python exec="on"\n{source}\n```')

        assert html == expected
