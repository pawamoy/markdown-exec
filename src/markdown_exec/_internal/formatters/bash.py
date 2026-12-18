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

# Formatter for executing shell code.

from __future__ import annotations

import subprocess
from functools import partial
from shutil import which
from typing import Any

from markdown_exec._internal.formatters._shell_session import _run_shell_session
from markdown_exec._internal.formatters.base import ExecutionError, base_format
from markdown_exec._internal.rendering import code_block


def _run_bash(
    code: str,
    returncode: int | None = None,
    session: str | None = None,
    id: str | None = None,  # noqa: A002,ARG001
    *,
    workdir: str | None = None,
    width: int | None = None,
    **extra: str,
) -> str:
    if session:
        output, actual_returncode = _run_shell_session("bash", session, code, workdir=workdir, width=width)
    else:
        process = subprocess.run(  # noqa: S603
            ["bash", "-c", code],  # noqa: S607
            executable=which("bash"),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
            encoding="utf8",
        )
        output, actual_returncode = process.stdout, process.returncode
    if actual_returncode != returncode:
        raise ExecutionError(code_block("sh", output, **extra), actual_returncode)
    return output


def _format_bash(**kwargs: Any) -> str:
    run = partial(_run_bash, workdir=kwargs.get("workdir"), width=kwargs.get("width"))
    return base_format(language="bash", run=run, **kwargs)
