# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation gate: every solve launch asks the user first, and honours the answer.

``run_gui.run_generic_gui`` is the generic worker launcher. Most of its callers
spawn a real external solver, and AJ's requirement is that the user must
RECOGNISE a commitment before it starts -- a solve that quietly runs for days is
a commitment nobody agreed to. The pre-solve estimate (``confirm_solve_work`` /
``confirm_solve``) is how that is asked.

**This gate exists because eye-auditing the call sites has failed three times.**
2026-08-19 swept the solver-object paths and missed the three OpenFOAM dialogs,
which launch through ``run_generic_gui`` directly. 2026-08-20 swept those and
missed four more. The 2026-08-20 audit of THAT sweep still missed
``cable_dialog._current_sharing``, which fans one FastHenry process per
frequency across every core. Each sweep was careful and each was incomplete,
because "grep and read" has no way to fail loudly when a NEW caller appears.
This does: an unlisted, unguarded caller is a FAILURE, not an omission.

Two properties are checked, and the second is the one a substring scan cannot do:

1. **A guard runs before the launch on every path to it**, in the same
   method. A confirmation raised after the subprocess is already running is
   not a confirmation, it is a notification -- and one asked on ANOTHER
   branch is not asked at all. So the guard must be an earlier statement of
   a block that holds the launch (the launch's own block, or one around
   it), or the launch must sit in the guard's ``else``. A launch inside a
   closure is covered by the method's guard only when the method CALLS that
   closure directly, each call itself guarded; a closure handed to anything
   (a button's ``connect``, a timer, stored for later) runs after the
   question was answered once, so it needs a guard of its own, and a launch
   in a lambda never has one.
2. **The answer is acted on.** The guard must be ``if not <guard>(…):``
   with a ``return`` among the statements of that ``if``'s own body.
   Calling ``confirm_solve_work`` and discarding its bool would satisfy any
   "is the name present?" check while asking a question whose answer is
   thrown away -- and ``if <guard>(…): return`` (the answer inverted, the
   solve run only on No), a ``return`` only in the ``else``, or one only
   inside a nested function would satisfy a looser shape test.

The allowlist is keyed on ``(file, class, function)`` and NOT on line numbers,
so ordinary edits above a call site do not churn it -- the stale ``dist/``
line numbers in the 2026-08-20 handoff are exactly the failure mode that
choice avoids. Every entry carries the reason it is not a solve; an entry with
no reason is a bug waiting to be waved through.

Pure python3 static scan via ``ast`` (no FreeCAD, no Qt, no solver binaries).
Pass: exit 0 and 'SOLVE CONFIRM COVERAGE GATE PASSED'.

**One counted line per check (2026-10-20).** Until then this gate printed a
summary and nothing else, so ``run_battery`` counted it as 0 checks: every
FAST total counted one gate fewer than ran ("across 56 gate(s)" for 57 on
AJ's checkout, 2026-10-19), and the battery had to name it in
``SUMMARY_COVERAGE_GATES`` to stop warning about it -- which also meant a
run that really did check nothing would never have been warned about. Its
summary miscounted too: "21 launch site(s) in 21 function(s)" printed the
FUNCTION count twice (Run Solver's Activated holds two launches, so there
were 22). Now each launching method that is not allowlisted is one check,
each allowlist entry whose file is present is one (a stale entry fails),
and five more say what the scan reached and that its detectors work: every
module parsed, it found launches at all, every reference to
``run_generic_gui`` in the product's code is a launch the class walk read
(a launch at module level, or in a function outside any class, was
invisible to the class walk and passed), Run Solver's two launches are each
read after their OWN guard (a known answer), and the made-up shapes in
``_KNOWN_ANSWERS`` each get their verdict.

**Every way of reaching the launcher counts (review round, 2026-10-20).** The
first version of that reach check compared the class walk with a second walk
that used the SAME matcher, which only knew the attribute form
``run_gui.run_generic_gui(…)``: a launch through ``from emstudio.ui.run_gui
import run_generic_gui`` (bare, or ``as`` an alias), through a name it was
assigned to, or through ``functools.partial`` was invisible to both, and an
unguarded one passed (measured, rc 0). Now the class walk also reads bare-name
and alias calls (and bare-name guards), and the reach check's second count is
TOKENS — every ``run_generic_gui`` NAME in the code, and every alias an
import binds to it — so a reference by name that is not a launch the walk
read fails. A launch inside a closure is read once, under its class method:
it used to be read twice, once under the method and once, unguarded, under
the closure, a false FAIL.

**Second review round (2026-10-20).** "Guarded" was judged by LINE ORDER:
any acted-on guard on an earlier line anywhere in the method counted, so
with Run Solver's Palace confirm deleted, its launch passed on the Elmer
branch's confirm -- and so did the known answer that claimed each launch
was read after its own. Any closure's launch counted as covered by the
method's guard, a closure connected to a button included (the guard asked
once at setup, every later click a solve unasked). Property 2 was a shape
test: ``if <guard>(…): return`` passed. And ``getattr(run_gui,
"run_generic_gui")(…)`` was invisible to both counts. Each was measured
passing; properties 1 and 2 above are now as written, the reach check's token
count also counts every STRING whose value is exactly ``run_generic_gui``
(none in the product), and ``_KNOWN_ANSWERS`` runs the detectors on
made-up shapes every time, so the clean product result cannot hide a dead
detector.

What it still cannot see: a launch through a COMPUTED name
(``getattr(run_gui, "run_" + "generic_gui")``, a ``__dict__`` lookup with a
built key), a caller outside emstudio/ and pro/, and whether the estimate a
guard shows the user is the right one (the ``solve_estimate`` gate's
business, not this one's).
"""
import ast
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

FAILURES = []


def check(label, ok, detail=""):
    """One counted line per check: "  ok    …" / "  FAIL  …", the format
    run_battery's _CHECK_LINE_RE counts (and smoke's count-format audit
    renders)."""
    print("  {0}  {1}{2}".format("ok  " if ok else "FAIL", label,
                                 " - " + detail if detail else ""))
    if not ok:
        FAILURES.append(label)


#: Trees to scan. ``pro/`` is included so a Pro-only dialog cannot slip through;
#: it holds no ``ui/`` today, but ``build_pro_zip`` copies from ``emstudio/ui``
#: and a future Pro-side dialog would otherwise be unscanned.
_TREES = ("emstudio", "pro")

_LAUNCHER = "run_generic_gui"
_GUARDS = ("confirm_solve_work", "confirm_solve")

#: Callers that are NOT solves. Each is (relative path, class, function) with
#: the reason it launches no solver. Keep the reasons -- a bare path list would
#: let a real solve be silenced by someone who only wanted the gate green.
_NOT_A_SOLVE = {
    ("emstudio/commands.py", "_AntennaFromSelection", "Activated"):
        "geometry marshalling only -- fs.build() derives the wire model and then "
        "tells the user to press Run Solver, so it PRECEDES a solve rather than "
        "being one. The solve it leads to is gated at _RunSolver.Activated.",
    ("emstudio/ui/licence_dialog.py", "LicenceDialog", "_install"):
        "licence-key verification by the paid module (one HTTPS request to "
        "the store, or none for an offline key) -- no solver backend, no "
        "estimate history; off the GUI thread so an offline computer does "
        "not freeze while it waits.",
    ("emstudio/ui/assistant_dock.py", "AssistantDock", "_run_preflight"):
        "LLM endpoint reachability probe -- no solver backend, no estimate history.",
    ("emstudio/ui/assistant_dock.py", "AssistantDock", "_on_ask"):
        "LLM chat completion -- the assistant has its own separate confirmation "
        "for the actions it proposes (covered by gui_smoke).",
    ("emstudio/ui/assistant_dock.py", "AssistantDock", "_handle_tool_calls"):
        "LLM tool-call dispatch -- any solve it triggers goes through a gated "
        "command, and the dock confirms the tool call separately.",
    ("emstudio/ui/assistant_dock.py", "AssistantSettingsDialog", "_fetch_models"):
        "HTTP GET of the endpoint's model list.",
    ("emstudio/ui/assistant_dock.py", "AssistantSettingsDialog", "_test"):
        "HTTP round-trip that tests the configured endpoint.",
    # The three below convert an ALREADY-SOLVED OpenFOAM case for viewing
    # (foamToVTK): no solve, seconds to a minute (measured 2026-10-19: 4 s on
    # 0.36M cells, 37 s on 2.9M), and the solve that made the case was
    # confirmed at its own launch. They go through run_generic_gui only so
    # its Cancel can stop the conversion, which used to freeze FreeCAD.
    ("emstudio/commands.py", "_ConvectionField", "Activated"):
        "foamToVTK conversion of an already-solved case for viewing -- not a "
        "solve (see the note above).",
    ("emstudio/ui/solid_convection_dialog.py", "SolidConvectionDialog",
     "_show_field"):
        "foamToVTK conversion of the case this dialog just solved (the solve "
        "itself was confirmed) -- not a solve.",
    ("emstudio/ui/cht_dialog.py", "ChtDialog", "_show_field"):
        "foamToVTK conversion of the case this dialog just solved (the solve "
        "itself was confirmed) -- not a solve.",
}


#: A module may also name its OWN exempt functions, beside the code, as a
#: top-level literal ``NOT_A_SOLVE = {("Class", "function"): "reason", ...}``
#: — read here from its source (never imported) and held to the same rules
#: as the list above: each has a reason, and is stale once its function stops
#: launching. WHY a second place (2026-11-12): code the free export leaves out
#: keeps its exemptions out of it too — this gate is exported, and a central
#: entry would publish the name of a file the free tree does not have.
_LOCAL_NAME = "NOT_A_SOLVE"


def _local_exemptions(src, rel):
    """``{(rel, class, function): reason}`` a module declares in
    ``NOT_A_SOLVE``; raises ``ValueError`` on one that is not a literal
    mapping of ``(class, function)`` to a non-empty reason."""
    out = {}
    for node in ast.parse(src).body:
        if not (isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == _LOCAL_NAME for t in node.targets)):
            continue
        try:
            table = ast.literal_eval(node.value)
        except ValueError:
            raise ValueError("{0}: {1} is not a literal".format(rel, _LOCAL_NAME)) from None
        for key, why in dict(table).items():
            if not (isinstance(key, tuple) and len(key) == 2
                    and all(isinstance(k, str) for k in key)
                    and isinstance(why, str) and why.strip()):
                raise ValueError("{0}: {1} entry {2!r} needs (class, function) and a "
                                 "reason".format(rel, _LOCAL_NAME, key))
            out[(rel,) + key] = why
    return out


#: The known answer: Run Solver's Elmer and Palace launches, each after the
#: acted-on ``confirm_solve`` of ITS OWN branch. Free code, so it is there in
#: both tiers. If the scan stops reading guards (or launches) correctly, this
#: is the first check to say so. ⚠ "Each after its own" is checked as two
#: DIFFERENT guards: until the second review round it was "no launch lacks
#: an earlier-line guard", which the Elmer branch's confirm satisfied for
#: the Palace launch too (measured with the Palace confirm deleted: green).
_KNOWN_GUARDED = (("emstudio/commands.py", "_RunSolver", "Activated"), 2)

_PROBE_HEAD = "from emstudio.ui import run_gui\nclass ProbeDialog:\n"
_ASK = "run_gui.confirm_solve_work(self, 'nec2', 1.0, label='probe')"
_GO = "run_gui.run_generic_gui('Solving', lambda *a: 1, print)"

#: Made-up launch shapes and the verdict each must get from ``_scan_source``
#: -- the set of what is wrong: "unguarded" (a launch with no guard on every
#: path before it) and "unread" (a reference to the launcher the class walk
#: did not read as a launch), empty for a clean one. The product has no
#: unguarded launch, so without these the per-method checks would pass
#: whether or not the guard detector still works (second review round,
#: 2026-10-20: an instrument edit that dropped the ``return`` requirement
#: left every check green). Each shape a reviewer measured passing is here,
#: with the clean shapes that must NOT raise an alarm.
_KNOWN_ANSWERS = (
    ("guarded, then launched", set(), _PROBE_HEAD + (
        "    def _solve(self):\n"
        "        if not " + _ASK + ":\n"
        "            return\n"
        "        " + _GO + "\n")),
    ("guarded and launched through imported names", set(), (
        "from emstudio.ui.run_gui import confirm_solve_work, "
        "run_generic_gui as go\n"
        "class ProbeDialog:\n"
        "    def _solve(self):\n"
        "        if not confirm_solve_work(self, 'nec2', 1.0):\n"
        "            print('cancelled')\n"
        "            return\n"
        "        go('Solving', lambda *a: 1, print)\n")),
    ("each branch with its own guard", set(), _PROBE_HEAD + (
        "    def _solve(self, kind):\n"
        "        if kind == 'a':\n"
        "            if not " + _ASK + ":\n"
        "                return\n"
        "            " + _GO + "\n"
        "        else:\n"
        "            if not " + _ASK + ":\n"
        "                return\n"
        "            " + _GO + "\n")),
    ("the launch in the guard's else", set(), _PROBE_HEAD + (
        "    def _solve(self):\n"
        "        if not " + _ASK + ":\n"
        "            return\n"
        "        else:\n"
        "            " + _GO + "\n")),
    ("a closure called straight after the guard", set(), _PROBE_HEAD + (
        "    def _solve(self):\n"
        "        if not " + _ASK + ":\n"
        "            return\n"
        "        def go():\n"
        "            " + _GO + "\n"
        "        go()\n")),
    ("a connected closure that asks its own guard", set(), _PROBE_HEAD + (
        "    def _setup(self):\n"
        "        def on_click():\n"
        "            if not " + _ASK + ":\n"
        "                return\n"
        "            " + _GO + "\n"
        "        self.btn.clicked.connect(on_click)\n")),
    ("no guard at all", {"unguarded"}, _PROBE_HEAD + (
        "    def _solve(self):\n"
        "        " + _GO + "\n")),
    ("the answer discarded", {"unguarded"}, _PROBE_HEAD + (
        "    def _solve(self):\n"
        "        " + _ASK + "\n"
        "        " + _GO + "\n")),
    ("the answer inverted (a solve only on No)", {"unguarded"},
     _PROBE_HEAD + (
         "    def _solve(self):\n"
         "        if " + _ASK + ":\n"
         "            return\n"
         "        " + _GO + "\n")),
    ("a guard whose if has no return", {"unguarded"}, _PROBE_HEAD + (
        "    def _solve(self):\n"
        "        if not " + _ASK + ":\n"
        "            print('no')\n"
        "        " + _GO + "\n")),
    ("the return only in the else", {"unguarded"}, _PROBE_HEAD + (
        "    def _solve(self):\n"
        "        if not " + _ASK + ":\n"
        "            pass\n"
        "        else:\n"
        "            return\n"
        "        " + _GO + "\n")),
    ("the return only inside a nested def", {"unguarded"}, _PROBE_HEAD + (
        "    def _solve(self):\n"
        "        if not " + _ASK + ":\n"
        "            def later():\n"
        "                return\n"
        "        " + _GO + "\n")),
    ("the guard after the launch", {"unguarded"}, _PROBE_HEAD + (
        "    def _solve(self):\n"
        "        " + _GO + "\n"
        "        if not " + _ASK + ":\n"
        "            return\n")),
    ("two branches, the guard only in the first (Run Solver's Palace "
     "confirm deleted)", {"unguarded"}, _PROBE_HEAD + (
         "    def _solve(self, kind):\n"
         "        if kind == 'a':\n"
         "            if not " + _ASK + ":\n"
         "                return\n"
         "            " + _GO + "\n"
         "        else:\n"
         "            " + _GO + "\n")),
    ("the guard in a sibling elif branch", {"unguarded"}, _PROBE_HEAD + (
        "    def _solve(self, kind):\n"
        "        if kind == 'a':\n"
        "            if not " + _ASK + ":\n"
        "                return\n"
        "        elif kind == 'b':\n"
        "            " + _GO + "\n")),
    ("a closure connected to a button, the guard asked once at setup",
     {"unguarded"}, _PROBE_HEAD + (
         "    def _setup(self):\n"
         "        if not " + _ASK + ":\n"
         "            return\n"
         "        def on_click():\n"
         "            " + _GO + "\n"
         "        self.btn.clicked.connect(on_click)\n")),
    ("a launch in a lambda handed to a timer after the guard",
     {"unguarded"}, _PROBE_HEAD + (
         "    def _solve(self):\n"
         "        if not " + _ASK + ":\n"
         "            return\n"
         "        QTimer.singleShot(0, lambda: " + _GO + ")\n")),
    ("a launch through getattr with a literal name", {"unread"},
     _PROBE_HEAD + (
         "    def _solve(self):\n"
         "        if not " + _ASK + ":\n"
         "            return\n"
         "        getattr(run_gui, 'run_generic_gui')('Solving', print, "
         "print)\n")),
    ("a launch in a module-level function", {"unread"}, (
        "from emstudio.ui import run_gui\n"
        "def solve():\n"
        "    " + _GO + "\n")),
)


def _py_files(tree_root):
    """Every .py under a tree, __pycache__ excluded, in a stable order."""
    out = []
    for dirpath, dirs, files in os.walk(tree_root):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__")
        for name in sorted(files):
            if name.endswith(".py"):
                out.append(os.path.join(dirpath, name))
    return out


def _bound_names(tree, wanted):
    """Every local name a ``from … import`` binds to one of ``wanted`` (the
    name itself, or its ``as`` alias) — how a bare-name call is recognised."""
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for al in node.names:
                if al.name in wanted:
                    names.add(al.asname or al.name)
    return names


def _calls_to(n, attrs, names):
    """True when node ``n`` is a call of ``X.<attr>`` (attr in ``attrs``) or
    of a bare name in ``names``."""
    if not isinstance(n, ast.Call):
        return False
    f = n.func
    return (isinstance(f, ast.Attribute) and f.attr in attrs) or (
        isinstance(f, ast.Name) and f.id in names)


def _method_nodes(func):
    """Every node of a class method, closures and lambdas included, nested
    CLASSES cut off (their methods are read as their own class's). A launch
    in a closure belongs to the method: its guard is the method's."""
    todo = list(ast.iter_child_nodes(func))
    while todo:
        n = todo.pop()
        if isinstance(n, ast.ClassDef):
            continue
        yield n
        todo.extend(ast.iter_child_nodes(n))


def _methods(cls):
    """The methods of a class: the functions directly in its body (also
    under an ``if``/``try`` there), not those nested in a method, nor a
    nested class's (read under that class)."""
    todo = list(cls.body)
    while todo:
        n = todo.pop(0)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield n
        elif not isinstance(n, ast.ClassDef):
            todo.extend(ast.iter_child_nodes(n))


def _guard_ifs(func, names=()):
    """The guards inside ``func`` whose ANSWER is acted on: each an ``if not
    <guard>(…):`` whose OWN body has a ``return`` statement. That is the one
    shape every real call site uses (``if not run_gui.confirm_solve_work(…):
    return``, sometimes with a message before the return). Anything else asks
    a question and ignores the reply, which is worse than not asking: it
    teaches the user their answer matters when it does not.

    ⚠ Until the second review round (2026-10-20) any ``if`` whose test called
    a guard and whose SUBTREE held a ``return`` counted: ``if <guard>(…):
    return`` (a solve only when the user says No), a return only in the
    ``else``, or only inside a nested function all passed. ``names``: the
    bare names a module imports the guards as.
    """
    out = []
    for node in _method_nodes(func):
        if not isinstance(node, ast.If):
            continue
        test = node.test
        if (isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not)
                and _calls_to(test.operand, _GUARDS, names)
                and any(isinstance(s, ast.Return) for s in node.body)):
            out.append(node)
    return out


def _parents(tree):
    """``{child: parent}`` for every node of ``tree``."""
    parent = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parent[child] = node
    return parent


def _guard_before(node, func, parent, guards, seen=()):
    """The guard that runs on EVERY path to ``node`` before it, inside class
    method ``func`` -- or None.

    Walks up from ``node`` through the statements around it. A guard counts
    when it is an EARLIER statement of a block (``body``/``orelse``/
    ``finalbody``/a handler's or ``case``'s body) that holds the launch or a
    statement around it: once it has run and not returned, the user said Yes,
    and every later statement of that block runs only then. A launch in the
    guard's own ``else`` counts too. What does NOT count: a guard on an earlier
    LINE in another branch (the line-order rule the second review round
    measured passing Run Solver's Palace launch on the Elmer branch's
    confirm), and a guard outside a closure or lambda the launch is in --
    see ``_closure_guard``. Conservative, so a false alarm rather than a
    miss: a guard inside a ``try`` with the launch after that ``try``, and
    a closure that calls itself, are not credited (neither is in the
    product; rewrite the call site, or allowlist it with its reason).
    """
    cur = node
    while cur is not func:
        up = parent.get(cur)
        if up is None:
            return None
        if isinstance(up, ast.Lambda):
            # A lambda runs whenever it is called, usually later (a timer, a
            # signal), and cannot hold a guard of its own.
            return None
        if isinstance(up, ast.If) and any(up is g for g in guards) \
                and any(v is cur for v in up.orelse):
            return up
        for _field, value in ast.iter_fields(up):
            if isinstance(value, list) and any(v is cur for v in value):
                i = next(k for k, v in enumerate(value) if v is cur)
                earlier = [st for st in value[:i]
                           if any(st is g for g in guards)]
                if earlier:
                    return earlier[-1]
        # Reached a closure's ``def`` with no guard inside the closure
        # (its own body was just searched above): only the method's calls
        # of it can cover it. Checked AFTER that search, so a connected
        # closure that asks its own question passes.
        if up is not func and isinstance(up, (ast.FunctionDef,
                                              ast.AsyncFunctionDef)):
            return _closure_guard(up, func, parent, guards, seen)
        cur = up
    return None


def _closure_guard(fdef, func, parent, guards, seen):
    """The guard covering a launch inside closure ``fdef`` (nested in
    ``func``) that has none inside the closure itself -- or None.

    The method's guard covers the closure's launch only when every use of
    the closure's name in the method is a direct CALL, each with a guard on
    every path before it: then the closure runs only after a Yes. A closure
    handed to anything else -- ``btn.clicked.connect(on_click)``, a timer,
    stored on ``self``, passed as a callback -- runs later, every time, after
    a question asked once; it needs a guard of its own (second review round,
    2026-10-20: the first review's fix credited every closure to its method,
    and a connected one passed). A closure never called, or re-bound, is not
    covered either.
    """
    if any(f is fdef for f in seen):
        return None            # a closure that calls itself: no proof here
    seen = seen + (fdef,)
    calls = []
    for n in _method_nodes(func):
        if not (isinstance(n, ast.Name) and n.id == fdef.name):
            continue
        up = parent.get(n)
        if isinstance(n.ctx, ast.Load) and isinstance(up, ast.Call) \
                and up.func is n:
            calls.append(up)
        else:
            return None
    found = [_guard_before(c, func, parent, guards, seen) for c in calls]
    return found[0] if found and all(g is not None for g in found) else None


def _launch_calls(func, names=()):
    """The ``run_generic_gui`` CALLS inside class method ``func``:
    ``X.run_generic_gui(…)`` or a bare ``names`` call (an import of it, or an
    alias)."""
    return [n for n in _method_nodes(func)
            if _calls_to(n, (_LAUNCHER,), names)]


def _launch_line(call):
    """The line holding the launcher's NAME (an attribute's last line), which
    is where the token count in ``_launch_tokens`` finds it, so a call split
    over lines is still matched."""
    return (call.func.end_lineno if isinstance(call.func, ast.Attribute)
            else call.func.lineno)


def _launch_tokens(src):
    """Lines of every NAME token in the module's CODE that is the launcher —
    ``run_generic_gui`` itself, or an alias an import binds to it — outside
    import statements and the ``def`` that defines it. Docstrings and
    comments are not NAME tokens (several modules name it in prose).

    The reach check's SECOND count, independent of the AST: until the review
    round of 2026-10-20 it reused the class walk's own matcher, so a call
    form the matcher missed was missing from both counts and passed.
    ``None`` when the source does not tokenize (it does not parse either:
    the parse check fails it).

    It also counts every STRING whose value is exactly the launcher's name:
    ``getattr(run_gui, "run_generic_gui")(…)`` holds no NAME token for it,
    so until the second review round (2026-10-20) such a launch, unguarded,
    was invisible to both counts and passed. The class walk never reads it
    as a launch, so it now fails here, guarded or not -- write the call.
    """
    import io
    import tokenize
    import warnings
    try:
        toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
    except (tokenize.TokenError, SyntaxError, IndentationError):
        return None
    in_import, aliases = set(), set()
    start, importing = True, False
    for i, tok in enumerate(toks):
        if tok.type in (tokenize.NEWLINE, tokenize.ENDMARKER) or (
                tok.type == tokenize.OP and tok.string == ";"):
            start, importing = True, False
            continue
        if tok.type in (tokenize.NL, tokenize.COMMENT, tokenize.INDENT,
                        tokenize.DEDENT):
            continue
        if start:
            importing = tok.type == tokenize.NAME and tok.string in (
                "import", "from")
            start = False
        if importing:
            in_import.add(i)
            if (tok.string == "as" and i and toks[i - 1].string == _LAUNCHER
                    and i + 1 < len(toks)):
                aliases.add(toks[i + 1].string)
    lines = []
    for i, tok in enumerate(toks):
        if i in in_import:
            continue
        # Only a string that spells the name can equal it; the rest are not
        # evaluated (time, and a non-raw "\d" warns on Python 3.12+).
        if tok.type == tokenize.STRING and _LAUNCHER in tok.string:
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    value = ast.literal_eval(tok.string)
            except (ValueError, SyntaxError):
                continue        # an f-string, one token before Python 3.12
            if value == _LAUNCHER:
                lines.append(tok.start[0])
            continue
        if tok.type != tokenize.NAME:
            continue
        prev = toks[i - 1].string if i else ""
        if prev in ("def", "class"):
            continue
        if tok.string == _LAUNCHER or (tok.string in aliases and prev != "."):
            lines.append(tok.start[0])
    return lines


def _scan_source(src, rel):
    """``(error, records, refs)`` for one module's source.

    ``error`` is a parse failure (or None); ``records`` maps each launching
    class method's key ``(rel, class, method)`` to ``(launch lines,
    unguarded lines, guard lines)`` -- the last, per launch in line order, the
    line of the guard on every path before it (None where there is none);
    ``refs`` is the line of EVERY reference to the launcher in the module's
    code, counted from tokens (``_launch_tokens``) -- the second count the
    reach check compares the records against.
    """
    records = {}
    try:
        tree = ast.parse(src, filename=rel)
    except SyntaxError as exc:
        return "{0}: does not parse ({1})".format(rel, exc), records, []
    refs = _launch_tokens(src) or []
    launch_names = _bound_names(tree, (_LAUNCHER,))
    guard_names = _bound_names(tree, _GUARDS)
    parent = _parents(tree)

    # Walk classes so the allowlist key can name one. Five different command
    # classes in commands.py all define ``Activated``; a function-name-only key
    # would silence four call sites while meaning to silence one. Each launch
    # is read ONCE, under its own class method (closures included, nested
    # classes read as their own).
    for cls in ast.walk(tree):
        if not isinstance(cls, ast.ClassDef):
            continue
        for func in _methods(cls):
            calls = _launch_calls(func, launch_names)
            if not calls:
                continue
            guards = _guard_ifs(func, guard_names)
            per = sorted((_launch_line(c), _guard_before(c, func, parent,
                                                         guards))
                         for c in calls)
            records[(rel, cls.name, func.name)] = (
                [ln for ln, _g in per],
                [ln for ln, g in per if g is None],
                [g.lineno if g is not None else None for _ln, g in per])
    return None, records, refs


def _scan(path, rel):
    """``_scan_source`` of the file at ``path``."""
    with open(path, encoding="utf-8") as fh:
        return _scan_source(fh.read(), rel)


def _verdict(src, rel="emstudio/ui/zz_known_answer.py"):
    """What the scan finds wrong in one made-up module: "unguarded" and/or
    "unread" (a launcher reference the class walk did not read as a launch),
    or "parse"."""
    err, records, refs = _scan_source(src, rel)
    if err:
        return {"parse"}
    got = set()
    if any(unguarded for _l, unguarded, _g in records.values()):
        got.add("unguarded")
    read = {ln for lines, _u, _g in records.values() for ln in lines}
    if set(refs) != read:
        got.add("unread")
    return got


def main():
    print("EMStudio solve-confirm coverage gate")
    errors, records, all_refs = [], {}, set()
    scanned_files = set()
    allow = dict(_NOT_A_SOLVE)
    for tree_name in _TREES:
        root = os.path.join(_ROOT, tree_name)
        if not os.path.isdir(root):
            continue
        for path in _py_files(root):
            rel = os.path.relpath(path, _ROOT).replace(os.sep, "/")
            err, recs, refs = _scan(path, rel)
            if err:
                errors.append(err)
            else:
                with open(path, encoding="utf-8") as fh:
                    try:
                        allow.update(_local_exemptions(fh.read(), rel))
                    except ValueError as exc:
                        errors.append(str(exc))
            records.update(recs)
            all_refs |= {(rel, ln) for ln in refs}
            scanned_files.add(rel)

    # A launch is counted ONCE, by its file and line: each belongs to one
    # class method (a closure's to its method), so no two records share one.
    read_calls = {(k[0], ln) for k, (lines, _u, _g) in records.items()
                  for ln in lines}
    n_sites = len(read_calls)
    print("solve-confirm coverage: {0} files, {1} launch site(s) in {2} "
          "function(s), {3} allowlisted".format(
              len(scanned_files), n_sites, len(records), len(allow)))

    check("every .py under emstudio/ and pro/ parses (a file the scan cannot "
          "read is a launch it cannot see)", not errors, "; ".join(errors))
    check("the scan read files and found launches at all ({0} files, {1} "
          "launch site(s) in {2} function(s))".format(
              len(scanned_files), n_sites, len(records)),
          scanned_files and records)
    # The second count is TOKENS, not the class walk's matcher: a launch it
    # cannot see — module level, a module-level function, a name the
    # launcher was assigned to, functools.partial, getattr with the name
    # written out — is a token on a line the walk did not read, and fails
    # here. (A name COMPUTED at run time is no token: see the docstring.)
    check("every reference to {0} in the product's code (counted from "
          "tokens: attribute, imported name or alias, a name it is assigned "
          "to, or a string spelling it) is a launch the class walk read in a "
          "class method".format(_LAUNCHER),
          all_refs and read_calls == all_refs,
          "{0} reference(s) in code, {1} launch(es) read; not read {2}; "
          "read but not in the token count {3}".format(
              len(all_refs), len(read_calls),
              sorted(all_refs - read_calls),
              sorted(read_calls - all_refs)))
    key, n_known = _KNOWN_GUARDED
    got = records.get(key)
    # Each launch after its OWN guard: n launches, every one guarded, by n
    # DIFFERENT guards. Line-independent, so an edit above Run Solver does
    # not churn it; a guard deleted on one branch fails it.
    check("known answer: Run Solver's {0} launches ({1}.{2}) are read, each "
          "after its OWN acted-on confirm on every path to it ({0} different "
          "guards)".format(n_known, key[1], key[2]),
          got is not None and len(got[0]) == n_known and not got[1]
          and len(set(got[2])) == n_known,
          "(launch lines, unguarded, guard lines) = {0!r}".format(got))
    wrong = []
    for label, want, src in _KNOWN_ANSWERS:
        verdict = _verdict(src)
        if verdict != want:
            wrong.append("{0}: {1} (want {2})".format(
                label, sorted(verdict) or "clean", sorted(want) or "clean"))
    n_flag = sum(1 for _l, w, _s in _KNOWN_ANSWERS if w)
    # The module-declared exemptions are read — and one with no reason is
    # refused — or a module could silence a real solve by declaring it.
    planted = ('x = 1\nNOT_A_SOLVE = {("Dlg", "_go"): "a probe, not a solve"}\n')
    try:
        read = _local_exemptions(planted, "emstudio/ui/zz.py")
        bare = _local_exemptions('NOT_A_SOLVE = {("Dlg", "_go"): " "}\n', "z")
    except ValueError:
        bare = "refused"
    check("known answers: a module's own NOT_A_SOLVE is read ({0}), and one "
          "with no reason refused".format(read),
          read == {("emstudio/ui/zz.py", "Dlg", "_go"): "a probe, not a solve"}
          and bare == "refused", repr(bare))
    check("known answers: {0} made-up launch shapes flagged and {1} clean "
          "ones passed, each as expected (the guard and reach detectors work, "
          "not only the product)".format(n_flag, len(_KNOWN_ANSWERS) - n_flag),
          not wrong, "; ".join(wrong))

    # One check per launching function that is NOT allowlisted: an acted-on
    # guard must run before every launch in it, on every path.
    for key in sorted(records):
        if key in allow:
            continue
        lines, unguarded, _guards = records[key]
        check("{0} {1}.{2}: an acted-on {3} runs before each of its {4} "
              "launch(es), on every path".format(
                  key[0], key[1], key[2], " / ".join(_GUARDS), len(lines)),
              not unguarded,
              "launch at line(s) {0} with no `if not <guard>(…): return` on "
              "every path before it in this method (a closure handed on, or "
              "a lambda, needs its own)".format(unguarded)
              if unguarded else "")

    # A launcher that no longer exists must not sit in the allowlist forever
    # granting silent permission -- that is how an exemption outlives the
    # reason for it and covers a rewritten function that DOES solve.
    #
    # ⚠ But "the file is not here" is NOT "the exemption is stale". This gate is
    # EXPORTED and runs in the free tree too, where the Pro-only files are
    # stripped out entirely -- ``assistant_dock.py`` is Pro, so all five of its
    # entries would read as stale there and fail a tree that is perfectly
    # correct. (Measured: the free battery failed exactly that way the first
    # time this gate was exported.) An entry is stale only when its file IS
    # present and its function has stopped calling the launcher; an absent file
    # means the entry does not apply to this tier, and prints no check.
    for key in sorted(allow):
        if key[0] not in scanned_files:
            continue
        check("allowlist: {0} {1}.{2} still calls {3} (not a solve: {4})"
              .format(key[0], key[1], key[2], _LAUNCHER,
                      allow[key].split(" -- ")[0]),
              key in records, "" if key in records else
              "it no longer launches -- remove the entry")

    if FAILURES:
        print("SOLVE CONFIRM COVERAGE GATE FAILED: {0} check(s)".format(
            len(FAILURES)))
        return 1
    print("SOLVE CONFIRM COVERAGE GATE PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
