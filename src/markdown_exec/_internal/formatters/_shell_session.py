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

from __future__ import annotations

import atexit
import shlex
import subprocess
from pathlib import Path
from shutil import which
from tempfile import NamedTemporaryFile
from uuid import uuid4


class _ShellSession:
    def __init__(self, shell: str) -> None:
        # Windows searches System32 before PATH and can start the WSL launcher instead of Git Bash.
        self.process = subprocess.Popen(  # noqa: S603
            [shell],
            executable=which(shell),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf8",
        )

    def run(self, code: str, workdir: str | None = None, width: int | None = None) -> tuple[str, int]:
        """Run a block and capture its output and exit code without ending the shell."""
        if workdir:
            # base_format has already resolved workdir by changing the parent CWD.
            code = f"cd {shlex.quote(str(Path.cwd()))}\n{code}"
        width_assignment = f"COLUMNS={width} " if width else ""
        marker = f"\0{uuid4().hex}:"
        assert self.process.stdin is not None  # noqa: S101
        assert self.process.stdout is not None  # noqa: S101
        # Keep block output separate from the completion marker, including when
        # commands redirect stdout or enable shell tracing. Eval redirections are
        # restored before printing the marker. Empty stdin protects later blocks.
        # Force output redirection with >| in case the session enables noclobber.
        with NamedTemporaryFile(mode="r+", encoding="utf8") as output:
            redirections = f"< /dev/null >| {shlex.quote(output.name)} 2>&1"
            traced_code = f"set -x\n{code}"
            commands = (
                "case $- in\n"
                f"  *x*) set +x; {width_assignment}command eval {shlex.quote(traced_code)} {redirections} ;;\n"
                f"  *) {width_assignment}command eval {shlex.quote(code)} {redirections} ;;\n"
                "esac\n"
                f"command printf '\\000{marker[1:]}%s\\000\\n' \"$?\"\n"
            )
            try:
                self.process.stdin.write(commands)
                self.process.stdin.flush()
            except BrokenPipeError:
                # An explicit exit or a fatal shell error can close stdin before flushing.
                pass

            for line in self.process.stdout:
                _, separator, after = line.partition(marker)
                if separator:
                    return output.read(), int(after.removesuffix("\0\n"))

            return output.read(), self.process.wait()

    def close(self) -> None:
        """Stop the shell and release its pipes."""
        if self.process.poll() is None:
            self.process.kill()
        self.process.communicate()


_sessions: dict[tuple[str, str], _ShellSession] = {}


def _run_shell_session(
    shell: str, session: str, code: str, workdir: str | None = None, width: int | None = None
) -> tuple[str, int]:
    key = (shell, session)
    if key not in _sessions:
        _sessions[key] = _ShellSession(shell)
    shell_session = _sessions[key]
    output, returncode = shell_session.run(code, workdir=workdir, width=width)
    if shell_session.process.poll() is not None:
        shell_session.close()
        del _sessions[key]
    return output, returncode


@atexit.register
def _close_shell_sessions() -> None:
    for session in _sessions.values():
        session.close()
    _sessions.clear()
