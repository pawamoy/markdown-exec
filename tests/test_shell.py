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

"""Tests for the shell formatters."""

from __future__ import annotations

import shlex
from pathlib import Path
from textwrap import dedent
from typing import TYPE_CHECKING

import pytest

from markdown_exec._internal.formatters._shell_session import _close_shell_sessions

if TYPE_CHECKING:
    from collections.abc import Generator

    from markdown import Markdown


@pytest.fixture(autouse=True)
def clean_shell_sessions() -> Generator[None]:
    """Release persistent shells after each test."""
    yield
    _close_shell_sessions()


def test_output_markdown(md: Markdown) -> None:
    """Assert Markdown is converted to HTML.

    Parameters:
        md: A Markdown instance (fixture).
    """
    html = md.convert(
        dedent(
            """
            ```sh exec="yes"
            echo "**Bold!**"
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
            ```sh exec="yes" html="yes"
            echo "**Bold!**"
            ```
            """,
        ),
    )
    assert html == "<p>**Bold!**\n</p>"


def test_error_raised(md: Markdown, caplog: pytest.LogCaptureFixture) -> None:
    """Assert errors properly log a warning and return a formatted traceback.

    Parameters:
        md: A Markdown instance (fixture).
        caplog: Pytest fixture to capture logs.
    """
    html = md.convert(
        dedent(
            """
            ```sh exec="yes"
            echo("wrong syntax")
            ```
            """,
        ),
    )
    assert "error" in html
    assert "Execution of sh code block exited with unexpected code 2" in caplog.text


def test_return_code(md: Markdown, caplog: pytest.LogCaptureFixture) -> None:
    """Assert return code is used correctly.

    Parameters:
        md: A Markdown instance (fixture).
        caplog: Pytest fixture to capture logs.
    """
    html = md.convert(
        dedent(
            """
            ```sh exec="yes" returncode="1"
            echo Not in the mood
            exit 1
            ```
            """,
        ),
    )
    assert "Not in the mood" in html
    assert "exited with" not in caplog.text


@pytest.mark.parametrize("fence_length", [8, 9, 16, 64])
@pytest.mark.parametrize("separator", ["", "\x02", "\x03", "\x02\x03"])
@pytest.mark.parametrize("returncode", [0, 1])
def test_output_cannot_escape_code_block(
    md: Markdown, tmp_path: Path, fence_length: int, separator: str, returncode: int
) -> None:
    """Keep executable fences and HTML from external output inside a code block."""
    # Read the payload from a file so the outer Markdown parser cannot normalize it first.
    marker = tmp_path / "executed"
    fence = separator.join("`" * fence_length)
    payload = (
        f"{fence}\n"
        '```python exec="1"\n'
        "from pathlib import Path\n"
        f"Path({str(marker)!r}).touch()\n"
        "```\n\n"
        "<script>alert('escaped')</script>\n\n"
        f"{fence}\nstill code\n"
    )
    (tmp_path / "output.txt").write_text(payload, encoding="utf8")

    # Failed commands must also keep their error output inert, without requiring result=.
    result = 'result="text"' if returncode == 0 else ""
    html = md.convert(
        f'```sh exec="1" {result} workdir="{tmp_path}"\ncat output.txt\nexit {returncode}\n```',
    )

    assert not marker.exists()
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "still code" in html


@pytest.mark.parametrize("language", ["sh", "bash"])
def test_sessions_preserve_variables_and_functions(md: Markdown, language: str) -> None:
    """Keep shell variables, exported variables, and functions between blocks."""
    # Defining state produces no output of its own.
    setup = md.convert(
        dedent(
            f"""
            ```{language} exec="yes" session="greet"
            name=world
            export greeting=Hello
            greet() {{ printf '%s %s!' "$greeting" "$name"; }}
            ```
            """,
        ),
    )

    html = md.convert(f'```{language} exec="yes" session="greet"\ngreet\n```')
    environment = md.convert(f'```{language} exec="yes" session="greet"\nsh -c \'echo "$greeting"\'\n```')

    assert setup == "<p></p>"
    assert html == "<p>Hello world!</p>"
    assert environment == "<p>Hello</p>"


@pytest.mark.parametrize("language", ["sh", "bash"])
def test_sessions_preserve_working_directory(md: Markdown, tmp_path: Path, language: str) -> None:
    """Keep directory changes in the shell without changing the build directory."""
    # Start the session in an explicit workdir, then move to its subdirectory.
    directory = tmp_path / "session directory"
    directory.mkdir()
    (directory / "location.txt").write_text("subdirectory", encoding="utf8")
    original_directory = Path.cwd()

    md.convert(
        f'```{language} exec="yes" session="directory" workdir="{tmp_path}"\ncd {shlex.quote(directory.name)}\n```'
    )

    # Git Bash and Python can spell the same Windows path differently.
    html = md.convert(f'```{language} exec="yes" session="directory"\ncat location.txt\n```')

    assert html == "<p>subdirectory</p>"
    assert Path.cwd() == original_directory


@pytest.mark.parametrize("language", ["sh", "bash"])
def test_session_workdir_can_be_overridden(md: Markdown, tmp_path: Path, language: str) -> None:
    """Apply an explicit workdir to an existing session and retain the change."""
    # Only the new working directory contains the file.
    (tmp_path / "location.txt").write_text("new directory", encoding="utf8")
    md.convert(f'```{language} exec="yes" session="workdir"\n:\n```')

    overridden = md.convert(f'```{language} exec="yes" session="workdir" workdir="{tmp_path}"\ncat location.txt\n```')
    retained = md.convert(f'```{language} exec="yes" session="workdir"\ncat location.txt\n```')

    assert overridden == "<p>new directory</p>"
    assert retained == overridden


@pytest.mark.parametrize("language", ["sh", "bash", "console"])
def test_session_width(md: Markdown, language: str) -> None:
    """Apply each block's width to commands in an existing session."""
    prompt = "$ " if language == "console" else ""
    md.convert(f'```{language} exec="yes" session="width"\n{prompt}:\n```')

    narrow = md.convert(f'```{language} exec="yes" session="width" width="10"\n{prompt}echo "$COLUMNS"\n```')
    wide = md.convert(f'```{language} exec="yes" session="width" width="1000"\n{prompt}echo "$COLUMNS"\n```')

    assert narrow == "<p>10</p>"
    assert wide == "<p>1000</p>"


@pytest.mark.parametrize("language", ["sh", "bash"])
def test_sessions_are_isolated(md: Markdown, language: str) -> None:
    """Keep separate names and unnamed blocks independent."""
    md.convert(f'```{language} exec="yes" session="first"\nmarkdown_exec_value=first\n```')
    md.convert(f'```{language} exec="yes" session="second"\nmarkdown_exec_value=second\n```')

    first = md.convert(f'```{language} exec="yes" session="first"\necho "$markdown_exec_value"\n```')
    second = md.convert(f'```{language} exec="yes" session="second"\necho "$markdown_exec_value"\n```')
    unnamed = md.convert(f'```{language} exec="yes"\necho "${{markdown_exec_value-unset}}"\n```')

    assert first == "<p>first</p>"
    assert second == "<p>second</p>"
    assert unnamed == "<p>unset</p>"


def test_session_names_are_separate_for_each_shell(md: Markdown) -> None:
    """Use the requested interpreter even when session names match."""
    md.convert('```sh exec="yes" session="shared"\nvalue=sh\n```')
    md.convert('```bash exec="yes" session="shared"\nvalues=(bash)\n```')

    sh_html = md.convert('```sh exec="yes" session="shared"\necho "$value"\n```')
    bash_html = md.convert('```bash exec="yes" session="shared"\necho "${values[0]}"\n```')

    assert sh_html == "<p>sh</p>"
    assert bash_html == "<p>bash</p>"


def test_console_shares_sh_sessions(md: Markdown) -> None:
    """Let console and sh blocks reuse the same shell state."""
    md.convert('```console exec="yes" session="console"\n$ greeting=Hello\n```')
    md.convert('```sh exec="yes" session="console"\nname=world\n```')

    html = md.convert('```console exec="yes" session="console"\n$ echo "$greeting $name"\n```')

    assert html == "<p>Hello world</p>"


@pytest.mark.parametrize("language", ["sh", "bash"])
def test_session_output_belongs_to_each_block(md: Markdown, language: str) -> None:
    """Capture both output streams without requiring a final newline."""
    first = md.convert(f'```{language} exec="yes" session="output"\nprintf "first"\n```')
    second = md.convert(f'```{language} exec="yes" session="output"\nprintf "café"; printf " stderr" >&2\n```')
    empty = md.convert(f'```{language} exec="yes" session="output"\n:\n```')

    assert first == "<p>first</p>"
    assert second == "<p>café stderr</p>"
    assert empty == "<p></p>"


@pytest.mark.parametrize("language", ["sh", "bash"])
def test_sessions_accept_multiline_code(md: Markdown, language: str) -> None:
    """Keep quotes, blank lines, and here-documents intact."""
    html = md.convert(
        dedent(
            f"""
            ```{language} exec="yes" session="multiline"
            cat <<'END'
            It's "quoted".

            Another paragraph.
            END
            ```
            """,
        ),
    )

    assert html == '<p>It\'s "quoted".</p>\n<p>Another paragraph.</p>'


@pytest.mark.parametrize("language", ["sh", "bash"])
def test_session_return_codes(md: Markdown, caplog: pytest.LogCaptureFixture, language: str) -> None:
    """Check each block's exit code while preserving state after a failure."""
    # A failed command does not end the session unless the shell exits.
    expected_failure = md.convert(
        f'```{language} exec="yes" session="errors" returncode="1"\nvalue=kept; echo expected; false\n```'
    )

    assert expected_failure == "<p>expected</p>"
    assert "exited with" not in caplog.text

    unexpected_failure = md.convert(
        f'```{language} exec="yes" session="errors" id="failure"\necho unexpected >&2; false\n```'
    )
    recovered = md.convert(f'```{language} exec="yes" session="errors"\necho "$value"\n```')

    assert "unexpected" in unexpected_failure
    assert f"Execution of {language} code block 'failure' exited with unexpected code 1" in caplog.text
    assert recovered == "<p>kept</p>"


@pytest.mark.parametrize("language", ["sh", "bash"])
def test_exited_sessions_restart(md: Markdown, caplog: pytest.LogCaptureFixture, language: str) -> None:
    """Capture explicit exits and start a fresh shell for the next block."""
    exited = md.convert(
        f'```{language} exec="yes" session="exit" returncode="7"\nmarkdown_exec_value=old; printf goodbye; exit 7\n```'
    )
    restarted = md.convert(f'```{language} exec="yes" session="exit"\necho "${{markdown_exec_value-fresh}}"\n```')

    assert exited == "<p>goodbye</p>"
    assert restarted == "<p>fresh</p>"
    assert "exited with" not in caplog.text


@pytest.mark.parametrize("language", ["sh", "bash"])
def test_sessions_preserve_shell_options(md: Markdown, caplog: pytest.LogCaptureFixture, language: str) -> None:
    """Keep errexit enabled and restart after it terminates the shell."""
    md.convert(f'```{language} exec="yes" session="options"\nset -e\n```')

    failed = md.convert(f'```{language} exec="yes" session="options"\necho before; false; echo after\n```')
    restarted = md.convert(f'```{language} exec="yes" session="options"\necho fresh\n```')

    assert "before" in failed
    assert "after" not in failed
    assert "exited with unexpected code 1" in caplog.text
    assert restarted == "<p>fresh</p>"


@pytest.mark.parametrize("language", ["sh", "bash"])
def test_session_noclobber_does_not_prevent_output_capture(md: Markdown, language: str) -> None:
    """Capture output even when the shell refuses to overwrite existing files."""
    md.convert(f'```{language} exec="yes" session="noclobber"\nset -C\n```')

    html = md.convert(f'```{language} exec="yes" session="noclobber"\necho captured\n```')

    assert html == "<p>captured</p>"


@pytest.mark.parametrize("language", ["sh", "bash"])
def test_session_syntax_errors(md: Markdown, caplog: pytest.LogCaptureFixture, language: str) -> None:
    """Report syntax errors without preventing subsequent blocks from running."""
    html = md.convert(f'```{language} exec="yes" session="syntax"\necho("invalid")\n```')
    recovered = md.convert(f'```{language} exec="yes" session="syntax"\necho recovered\n```')

    assert "error" in html.lower()
    # Bash versions differ in the status they return for an eval syntax error.
    assert any(f"exited with unexpected code {status}" in caplog.text for status in (1, 2))
    assert recovered == "<p>recovered</p>"


@pytest.mark.parametrize("language", ["sh", "bash"])
def test_session_commands_cannot_consume_later_blocks(md: Markdown, language: str) -> None:
    """Give commands empty stdin so they cannot read the session protocol."""
    empty_input = md.convert(f'```{language} exec="yes" session="stdin"\ncat; read value || echo "no input"\n```')
    next_block = md.convert(f'```{language} exec="yes" session="stdin"\necho next\n```')

    assert empty_input == "<p>no input</p>"
    assert next_block == "<p>next</p>"


@pytest.mark.parametrize("language", ["sh", "bash"])
def test_session_tracing(md: Markdown, language: str) -> None:
    """Keep tracing output while hiding the commands that manage the session."""
    md.convert(f'```{language} exec="yes" session="tracing"\nset -x\n```')

    html = md.convert(f'```{language} exec="yes" session="tracing"\necho traced\n```')

    assert "echo traced" in html
    assert "traced" in html
    assert "eval" not in html
    assert "command printf" not in html

    # Disabling tracing in a block also applies to the next block.
    md.convert(f'```{language} exec="yes" session="tracing"\nset +x\n```')
    untraced = md.convert(f'```{language} exec="yes" session="tracing"\necho quiet\n```')

    assert untraced == "<p>quiet</p>"


@pytest.mark.parametrize("language", ["sh", "bash"])
def test_session_output_redirection(md: Markdown, language: str) -> None:
    """Restore output capture when a block redirects the shell's stdout."""
    redirected = md.convert(f'```{language} exec="yes" session="redirect"\nexec >/dev/null; echo hidden\n```')
    captured = md.convert(f'```{language} exec="yes" session="redirect"\necho visible\n```')

    assert redirected == "<p></p>"
    assert captured == "<p>visible</p>"
