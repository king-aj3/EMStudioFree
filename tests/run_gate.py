#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Run a validation gate under freecadcmd and actually SEE its output.

    freecadcmd tests/run_gate.py tests/validation/antenna_from_selection.py
    tests/run_pro_freecad.sh tests/run_gate.py tests/validation/antenna_from_selection.py   # 1.1.x

WHY THIS EXISTS
---------------
``freecadcmd`` buffers and DROPS ``print()`` on exit — even redirected to a
file. Only ``FreeCAD.Console`` and stderr survive. Every gate in this repo
prints (about forty of them), and none of them route through the Console, so
under freecadcmd a failing gate produces **exit 1 and a zero-byte stderr**.

That is not a hypothetical. ``antenna_from_selection`` failed exactly that way
on 2026-08-06, and the silence cost two wrong conclusions in a row: first that
it was some unrelated defect, then — worse — that it was PRE-EXISTING, because
with no message there was nothing to contradict the assumption. It was in fact
a regression introduced hours earlier in the same session. **A gate that cannot
say why it failed will be mis-attributed, and the mis-attribution is more
expensive than the bug.**

The fix belongs here rather than in forty gate files: this shim routes
``sys.stdout`` into ``FreeCAD.Console`` before running the gate, so every
existing ``print()`` reaches the terminal with no gate edited at all.

EXACTLY ONE COPY — Console only, never both (2026-09-25)
--------------------------------------------------------
Until 2026-09-25 this shim TEED: it wrote each line to the original stream
AND to the Console. Measured on FreeCAD 0.21.2 (Linux, macOS), 1.1.1 and 1.1.3
(macOS) and 1.1.3 (Windows), with stdout piped exactly as ``run_battery``
captures it:

* the dropped ``print()`` is Python's stdout BUFFER never being flushed when
  a freecadcmd script ends in ``sys.exit`` / ``SystemExit`` (a script that
  simply falls off its end keeps it) — so the ``flush()`` in ``main()``'s
  ``finally`` revived the stream copy, and the Console copy was ALSO there:
  every line appeared TWICE. ``run_battery --all`` counted both, so every
  published ``--all`` total (3,524 / 3,535 / 3,536) was ~9 % high;
* it was not even a clean doubling. Console-routed lines (``two_port_openems``
  writes its checks there itself) appeared once, and once the output passed
  the C stdio buffer (4 KiB; seen from ~9 KiB of output) the two writers'
  flushes landed inside each other's lines, splicing two check lines into
  one the counter could not read;
* the Console is ONE writer that carries FreeCAD's own lines too, so routing
  everything through it gives exactly one copy, in order, with no splices,
  and the failure message still arrives. A stream-only variant was measured
  and rejected: it splices against the gate's own Console lines and buries
  the failure tail under FreeCAD's exit banner.

DURABLE PER LINE: the Console writes through C stdio, which a NORMAL exit
flushes and a crash does not — so after every line the shim calls the C
runtime's ``fflush(NULL)`` (``_c_fflush``). Measured on the same five builds:
the whole transcript now survives ``os._exit`` with nothing flushed, a
segfault and an ``abort()`` — the old tee lost everything on ``os._exit``
(Linux and macOS) and on a segfault on macOS.
(On a runtime ctypes cannot reach, that flush is a no-op and only a clean
exit is guaranteed.) The Console is used only when this process IS FreeCAD:
FreeCAD imported as a library into a plain python has no Console observer on
stdout, so there the original stream is used. If ``Console.PrintMessage``
ever raises, that line goes to the stream instead — once, in order.

The gate's exit code is preserved exactly, so this drops into a gate chain.

ITS OWN ARGUMENTS, AND ITS OWN REFUSALS (2026-10-18)
----------------------------------------------------
``sys.argv`` is FreeCAD's whole command line, and its shape differs by build
(measured 2026-10-18): freecadcmd gives ``[freecadcmd, run_gate.py, gate…]``
(0.21.2 Linux and macOS, 1.1.4 macOS, 1.1.3 Windows), the Linux 1.1.4
AppImage gives ``[freecad, '--console', run_gate.py, gate…]``. Until then this
shim kept every element except itself, so under the AppImage ``--console``
became the gate's name. Now only what comes AFTER this file is ours
(``_gate_argv``). ``tests/run_pro_freecad.{sh,py}`` pass the gate in
``EMSTUDIO_GATE_ARGS`` instead (one per line), because FreeCAD runs every
argument after a script as a file of its own; the variable is read only when
the command line names no gate, and removed either way so a FreeCAD the gate
starts cannot inherit it. And FreeCAD prints NO ``SystemExit`` message (exit
1, nothing on either stream — 0.21.2 and 1.1.4), so the shim's own refusals
(``_refuse``) write themselves to stderr and exit 2: "no such gate" had been
silent under FreeCAD all along.
"""
from __future__ import annotations

import os
import runpy
import sys

#: How tests/run_pro_freecad.{sh,py} hand this shim its gate and the gate's
#: own arguments: one per line. See ITS OWN ARGUMENTS above.
GATE_ARGS_ENV = "EMSTUDIO_GATE_ARGS"


def _c_fflush():
    """A callable that flushes every C stdio output stream (``fflush(NULL)``),
    or None where no C runtime answers. FreeCAD's Console writes through C
    stdio, which holds up to 4 KiB on a pipe and is written out only by a
    NORMAL exit — so without this a crash in FreeCAD's exit teardown, or an
    ``os._exit`` after the gate's own flush, loses the whole transcript (the
    review of 2026-09-25 measured exactly that). Best-effort: a runtime that
    is not the one FreeCAD links flushes nothing, and nothing breaks."""
    try:
        import ctypes

        if os.name == "nt":
            for name in ("ucrtbase", "msvcrt"):     # FreeCAD 1.x links ucrt
                try:
                    return ctypes.CDLL(name).fflush
                except OSError:
                    continue
            return None
        return ctypes.CDLL(None).fflush
    except Exception:                                           # noqa: BLE001
        return None


class _ConsoleStdout(object):
    """stdout that goes to FreeCAD.Console — and ONLY there when this process
    IS FreeCAD — so every line reaches the terminal exactly once (see WHY
    above). Otherwise (plain python) the original stream, unchanged."""

    def __init__(self, stream):
        self._stream = stream
        self._buf = ""
        # INSIDE FreeCAD (freecadcmd has already imported it) — never import
        # it here. FreeCAD imported as a LIBRARY into a plain python has no
        # Console observer on stdout, so routing there would drop every line
        # silently (measured by the 2026-09-25 review).
        mod = sys.modules.get("FreeCAD")
        self._console = getattr(mod, "Console", None) if mod else None
        self._fflush = _c_fflush() if self._console is not None else None

    def _to_stream(self, text):
        try:
            self._stream.write(text)
            self._stream.flush()        # in order with the Console lines
        except Exception:                                       # noqa: BLE001
            pass

    def _durable(self):
        if self._fflush is not None:
            try:
                self._fflush(None)
            except Exception:                                   # noqa: BLE001
                self._fflush = None

    def _to_console(self, text):
        try:
            self._console.PrintMessage(text)
        except Exception:                                       # noqa: BLE001
            self._durable()             # what the Console already holds first
            self._to_stream(text)       # never lose a line, never write two
            return
        self._durable()                 # on the pipe NOW, not at a clean exit

    def write(self, text):
        if self._console is None:
            try:
                self._stream.write(text)
            except Exception:                                   # noqa: BLE001
                pass
            return len(text)
        # Console.PrintMessage is line-oriented; buffer partial writes so a
        # print(..., end="") does not produce ragged output.
        self._buf += text
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            self._to_console(line + "\n")
        return len(text)

    def flush(self):
        if self._console is not None and self._buf:
            self._to_console(self._buf)
            self._buf = ""
        self._durable()
        try:
            self._stream.flush()        # anything a gate wrote past us (.buffer)
        except Exception:                                       # noqa: BLE001
            pass

    def __getattr__(self, name):                # isatty, encoding, fileno …
        return getattr(self._stream, name)


def _own_tree_first(root):
    """Make the gate import the ``emstudio`` of the tree this shim lives in.

    FreeCAD imports ``emstudio`` at START-UP, from whatever its Mod dir links
    to (on the home box the dev symlink: EMStudioPro), before any gate runs.
    A gate's own ``sys.path.insert(0, _ROOT)`` is then too late — the import
    is already cached — so a FREE-tree battery's freecadcmd gates silently
    tested the PRO package (found 2026-09-25). Dropping every cached
    ``emstudio`` module that did not come from ``root`` and putting ``root``
    first makes each tree test itself. Safe because the workbench's
    ``Init.py`` only imports the package, registering nothing; a no-op when
    FreeCAD already loaded this very tree (the Pro battery, via its symlink).
    """
    # EXACTLY root/emstudio, not "anywhere under root": a clone nested in a
    # gitignored scratch dir of this tree is not this tree (review 09-25).
    own = os.path.realpath(os.path.join(root, "emstudio"))
    mod = sys.modules.get("emstudio")
    loaded = getattr(mod, "__file__", None) if mod else None
    if loaded and os.path.dirname(os.path.realpath(loaded)) != own:
        for name in [n for n in sys.modules
                     if n == "emstudio" or n.startswith("emstudio.")]:
            del sys.modules[name]
        sys.stderr.write("run_gate: emstudio re-imported from %s (FreeCAD had "
                         "loaded %s)\n" % (root, loaded))
    while root in sys.path:
        sys.path.remove(root)
    sys.path.insert(0, root)


def _refuse(msg):
    """Say why, then exit 2. Not ``raise SystemExit(msg)``: FreeCAD prints no
    SystemExit message (measured 2026-10-18, 0.21.2 and 1.1.4), so a refusal
    raised that way reached nobody — exit 1 and empty streams, exactly what a
    gate that ran and failed without a word looks like."""
    try:
        sys.stderr.write(msg + "\n")
        sys.stderr.flush()
    except Exception:                                           # noqa: BLE001
        pass
    return 2


def _gate_argv(argv, environ):
    """This shim's own arguments — the gate, then the gate's — from FreeCAD's
    command line ``argv`` (everything AFTER this file; never FreeCAD's own
    ``--console``), or from a runner's ``EMSTUDIO_GATE_ARGS`` when the command
    line names no gate. The variable is removed from ``environ`` either way.
    Returns a list, or a str: the reason to refuse."""
    rest = None
    for i, a in enumerate(argv):
        if os.path.basename(a) == "run_gate.py":
            rest = list(argv[i + 1:])
            break
    if rest is None:                    # not on the line at all: no options to skip
        rest = list(argv[1:])
    carried = environ.pop(GATE_ARGS_ENV, None)
    if carried is None:
        return rest
    if rest:
        return ("run_gate: a gate on the command line (%s) AND in %s (%s) — "
                "give it once" % (rest[0], GATE_ARGS_ENV,
                                  carried.split("\n")[0]))
    return carried.split("\n") if carried else []


def main(argv):
    if not argv:
        return _refuse("usage: run_gate.py <gate.py> [args…]")
    target = argv[0]
    if not os.path.isabs(target):
        target = os.path.join(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))), target)
    if not os.path.isfile(target):
        return _refuse("run_gate: no such gate: " + target)

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    _own_tree_first(root)

    # Force UTF-8 before anything prints. Gates emit omega, arrows and "+-",
    # and on a cp1252 console the interpreter raises UnicodeEncodeError —
    # which surfaces as a FAILED GATE. Measured 2026-08-06: team7_elmer exits
    # 1 direct from Git Bash and 0 with PYTHONIOENCODING=utf-8, same commit,
    # same physics. run_battery already forces this for the gates it spawns;
    # this closes the same hole for a gate run BY HAND, which is exactly when
    # someone is debugging and least wants a phantom failure.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:                                           # noqa: BLE001
        pass                        # older/again-wrapped streams: Console still helps

    out = _ConsoleStdout(sys.stdout)
    sys.stdout = out
    sys.argv = [target] + list(argv[1:])
    code = 0
    try:
        # run_name="__main__" so the gate's own auto-run guard fires once,
        # exactly as it does when freecadcmd executes it directly.
        runpy.run_path(target, run_name="__main__")
    except SystemExit as exc:
        c = exc.code
        code = 0 if c is None else (c if isinstance(c, int) else 1)
        if not isinstance(c, int) and c is not None:
            out.write("{0}\n".format(c))        # the failure MESSAGE, not just 1
    except BaseException:                                       # noqa: BLE001
        import traceback

        out.write(traceback.format_exc())
        code = 1
    finally:
        out.flush()
        sys.stdout = out._stream
    return code


if __name__ == "__main__" or "FreeCAD" in sys.modules:
    _args = _gate_argv(sys.argv, os.environ)
    raise SystemExit(_refuse(_args) if isinstance(_args, str) else main(_args))
