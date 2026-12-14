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

"""Tests for the Python formatters."""

from __future__ import annotations

import re
from html import unescape
from textwrap import dedent
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from markdown import Markdown


def test_output_markdown(md: Markdown) -> None:
    """Assert Markdown is converted to HTML.

    Parameters:
        md: A Markdown instance (fixture).
    """
    html = md.convert(
        dedent(
            """
            ```python exec="yes"
            print("**Bold!**")
            ```
            """,
        ),
    )
    assert html == "<p><strong>Bold!</strong></p>"


def test_output_html(md: Markdown) -> None:
    """Assert HTML is injected as is.

    Parameters:
        md: A Markdown instance (fixture).
    """
    html = md.convert(
        dedent(
            """
            ```python exec="yes" html="yes"
            print("**Bold!**")
            ```
            """,
        ),
    )
    assert html == "<p>**Bold!**\n</p>"


@pytest.mark.parametrize(("language", "prompt"), [("python", ""), ("pycon", ">>> ")])
@pytest.mark.parametrize("html", [False, True])
def test_hidden_ranges_still_execute(md: Markdown, language: str, prompt: str, html: bool) -> None:
    """Hide setup code from the source while keeping its execution and output."""
    # Console prompts must not prevent range markers from being recognized.
    markdown = dedent(
        f"""
        ```{language} exec="1" source="above" html="{int(html)}"
        {prompt}# markdown-exec: hide-start
        {prompt}greeting = "Hello"
        {prompt}subject = "World"
        {prompt}print("Hidden code ran")
        {prompt}# markdown-exec: hide-end
        {prompt}print(greeting, subject)
        ```
        """,
    )

    rendered = md.convert(markdown)
    rendered_text = unescape(re.sub(r"<[^>]+>", "", rendered))

    # Hidden assignments supply the visible statement, and hidden output remains visible.
    assert "Hello World" in rendered_text
    assert "Hidden code ran" in rendered_text
    assert "print(greeting, subject)" in rendered_text
    assert "greeting =" not in rendered_text
    assert "subject =" not in rendered_text
    assert 'print("Hidden code ran")' not in rendered_text
    assert "markdown-exec: hide" not in rendered_text


def test_error_raised(md: Markdown, caplog: pytest.LogCaptureFixture) -> None:
    """Assert errors properly log a warning and return a formatted traceback.

    Parameters:
        md: A Markdown instance (fixture).
        caplog: Pytest fixture to capture logs.
    """
    html = md.convert(
        dedent(
            """
            ```python exec="yes"
            raise ValueError("oh no!")
            ```
            """,
        ),
    )
    assert "Traceback" in html
    assert "ValueError" in html
    assert "oh no!" in html
    assert "Execution of python code block exited with errors" in caplog.text


def test_can_print_non_string_objects(md: Markdown) -> None:
    """Assert we can print non-string objects.

    Parameters:
        md: A Markdown instance (fixture).
    """
    html = md.convert(
        dedent(
            """
            ```python exec="yes"
            class NonString:
                def __str__(self):
                    return "string"

            nonstring = NonString()
            print(nonstring, nonstring)
            ```
            """,
        ),
    )
    assert "Traceback" not in html


def test_sessions(md: Markdown) -> None:
    """Assert sessions can be reused.

    Parameters:
        md: A Markdown instance (fixture).
    """
    html = md.convert(
        dedent(
            """
            ```python exec="1" session="a"
            a = 1
            ```

            ```pycon exec="1" session="b"
            >>> b = 2
            ```

            ```pycon exec="1" session="a"
            >>> print(f"a = {a}")
            >>> try:
            ...     print(b)
            ... except NameError:
            ...     print("ok")
            ... else:
            ...     print("ko")
            ```

            ```python exec="1" session="b"
            print(f"b = {b}")
            try:
                print(a)
            except NameError:
                print("ok")
            else:
                print("ko")
            ```
            """,
        ),
    )
    assert "a = 1" in html
    assert "b = 2" in html
    assert "ok" in html
    assert "ko" not in html


def test_reporting_errors_in_sessions(md: Markdown, caplog: pytest.LogCaptureFixture) -> None:
    """Assert errors and source lines are correctly reported across sessions.

    Parameters:
        md: A Markdown instance (fixture).
        caplog: Pytest fixture to capture logs.
    """
    html = md.convert(
        dedent(
            """
            ```python exec="1" session="a"
            def fraise():
                raise RuntimeError("strawberry")
            ```

            ```python exec="1" session="a"
            print("hello")
            fraise()
            ```
            """,
        ),
    )
    assert "Traceback" in html
    assert "strawberry" in html
    assert "fraise()" in caplog.text
    assert 'raise RuntimeError("strawberry")' in caplog.text


def test_removing_output_from_pycon_code(md: Markdown) -> None:
    """Assert output lines are removed from pycon snippets.

    Parameters:
        md: A Markdown instance (fixture).
    """
    html = md.convert(
        dedent(
            """
            ```pycon exec="1" source="console"
            >>> print("ok")
            ko
            ```
            """,
        ),
    )
    assert "ok" in html
    assert "ko" not in html


def test_functions_have_a_module_attribute(md: Markdown) -> None:
    """Assert functions have a `__module__` attribute.

    Parameters:
        md: A Markdown instance (fixture).
    """
    html = md.convert(
        dedent(
            """
            ```python exec="1"
            def func():
                pass

            print(f"`{func.__module__}`")
            ```
            """,
        ),
    )
    assert "_code_block_n" in html


def test_future_annotations_do_not_leak_into_user_code(md: Markdown) -> None:
    """Assert future annotations do not leak into user code.

    Parameters:
        md: A Markdown instance (fixture).
    """
    html = md.convert(
        dedent(
            """
            ```python exec="1"
            class Int:
                ...

            def f(x: Int) -> None:
                return x + 1.0

            print(f"`{f.__annotations__['x']}`")
            ```
            """,
        ),
    )
    assert "<code>Int</code>" not in html
    assert re.search(r"class '_code_block_n\d+_\.Int'", html)


def test_interactive_continue_on_error(md: Markdown, caplog: pytest.LogCaptureFixture) -> None:
    """Assert subsequent interactive pycon lines are executed if a line raises an exception.

    Parameters:
        md: A Markdown instance (fixture).
    """
    html = md.convert(
        dedent(
            """
            ```pycon exec="1" interactive="1"
            >>> x = 2
            >>> x / 0
            >>> x + 1
            ```
            """,
        ),
    )

    assert "Traceback" in html
    assert "ZeroDivisionError" in html
    assert "3" in html
    assert "Unexpected exception" in caplog.text


def test_interactive_syntax_error(md: Markdown, caplog: pytest.LogCaptureFixture) -> None:
    """Assert syntax errors in interactive pycon snippets work the same as other exceptions.

    This is worth testing because the handling of syntax errors is slightly different from other errors.

    Parameters:
        md: A Markdown instance (fixture).
    """
    html = md.convert(
        dedent(
            """
            ```pycon exec="1" interactive="1"
            >>> ^123abc_!
            >>> "foo" + "bar"
            ```
            """,
        ),
    )

    assert "SyntaxError" in html
    assert "foobar" in html
    assert "Unexpected exception" in caplog.text


def test_interactive_line_marker_syntax_error(md: Markdown, caplog: pytest.LogCaptureFixture) -> None:
    """Assert that a `...` line not proceeded by a `>>>` line in a pycon snippet generates a syntax error and aborts execution.

    Parameters:
        md: A Markdown instance (fixture).
    """
    html = md.convert(
        dedent(
            """
            ```pycon exec="1" interactive="1"
            ... x = 2
            >>> "foo"
            ```
            """,
        ),
    )

    assert "SyntaxError" in html
    assert "foo" not in html
    assert "Execution of pycon code block exited with errors" in caplog.text


def test_interactive_compound_expressions(md: Markdown) -> None:
    """Assert that interactive pycon snippets execute all expressions in a multi-statement line but only display the last expression.

    Parameters:
        md: A Markdown instance (fixture).
    """
    html = md.convert(
        dedent(
            """
            ```pycon exec="1" interactive="1"
            >>> def pop(x):
            ...     x.pop()
            ...     return x
            >>> x = [1, 2, 3]; pop(x); pop(x)
            ```
            """,
        ),
    )

    assert "[1, 2]" not in html
    assert "[1]" in html


def test_interactive_print_statements(md: Markdown) -> None:
    """Assert that interactive pycon snippets show `print` output before expression output.

    Parameters:
        md: A Markdown instance (fixture).
    """
    html = md.convert(
        dedent(
            """
            ```pycon exec="1" interactive="1"
            >>> def print_and_add(x):
            ...     print(x)
            ...     return x + 1

            >>> print_and_add(4)
            ```
            """,
        ),
    )

    assert (loc1 := html.find("4")) > 0
    assert (loc2 := html.find("5")) > 0
    assert loc1 < loc2
