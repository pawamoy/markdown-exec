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

"""Tests for source rendering helpers."""

import pytest

from markdown_exec import add_source


@pytest.mark.parametrize("location", ["above", "below", "block", "tabbed-left", "tabbed-right", "console"])
@pytest.mark.parametrize(
    ("source", "expected_source"),
    [
        pytest.param("\nvisible\n\n    indented\n", "visible\n\n    indented", id="unchanged-source"),
        pytest.param("before\nhidden  # markdown-exec: hide\nafter", "before\nafter", id="single-line"),
        pytest.param(
            "before\n# markdown-exec: hide-start\nhidden\n\n    hidden too\n# markdown-exec: hide-end\nafter",
            "before\nafter",
            id="range",
        ),
        pytest.param(
            "# markdown-exec: hide-start\nhidden\n# markdown-exec: hide-end",
            "",
            id="entire-source",
        ),
        pytest.param(
            "before\n# markdown-exec: hide-start\n# markdown-exec: hide-end\nafter",
            "before\nafter",
            id="empty-range",
        ),
        pytest.param(
            "# markdown-exec: hide-start\nhidden\n# markdown-exec: hide-end\nvisible\n"
            "hidden too  # markdown-exec: hide\n"
            "# markdown-exec: hide-start\nalso hidden\n# markdown-exec: hide-end\nafter",
            "visible\nafter",
            id="multiple-ranges-and-single-line",
        ),
        pytest.param("before\n# markdown-exec: hide-start\nhidden", "before", id="unclosed-range"),
        pytest.param("before\n# markdown-exec: hide-end\nafter", "before\nafter", id="unmatched-end"),
    ],
)
def test_hiding_source_lines(location: str, source: str, expected_source: str) -> None:
    """Remove hidden lines and range markers from each source display layout."""
    # Build the expected layout with source that is already filtered.
    expected = add_source(
        source=expected_source,
        location=location,
        output="Execution output",
        language="python",
        tabs=("Source", "Result"),
    )

    rendered = add_source(
        source=source, location=location, output="Execution output", language="python", tabs=("Source", "Result")
    )

    # Filtering preserves visible whitespace and the surrounding output layout.
    assert rendered == expected
