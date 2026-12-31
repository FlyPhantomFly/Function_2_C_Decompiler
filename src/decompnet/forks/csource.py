"""Find and replace one function in a C or C++ source file.

Handles real definitions (including K&R and C++ `Class::method` forms) and the stubs decomp projects use for
functions that aren't decompiled yet: `INCLUDE_ASM(...)`, `GLOBAL_ASM(...)` / `#pragma GLOBAL_ASM(...)`.
"""

from __future__ import annotations

import bisect
import re
from functools import lru_cache

_COMMENT_OR_STRING = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', re.S)


def _blank(text: str) -> str:
    """Same length, with comments and strings blanked, so braces inside them don't count."""
    return _COMMENT_OR_STRING.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), text)


def _stub(text: str, name: str) -> tuple[int, int] | None:
    pat = re.compile(rf"^[ \t]*(?:#\s*pragma\s+)?(?:INCLUDE_ASM|GLOBAL_ASM|INCLUDE_RODATA_FN)\s*\((?:[^;\n]*[\"/,\s]){re.escape(name)}(?:\.s)?[\"\s]*\)\s*;?[ \t]*\n?", re.M)
    m = pat.search(text)
    return (m.start(), m.end()) if m else None


def is_stub(code: str) -> bool:
    """True for an asm stub (INCLUDE_ASM / GLOBAL_ASM line) rather than a C definition."""
    return bool(re.match(r"\s*(?:#\s*pragma\s+)?(?:INCLUDE_ASM|GLOBAL_ASM|INCLUDE_RODATA_FN)\s*\(", code))


_SCOPE_BLOCK = re.compile(r"(?<![\w:])(?:extern|namespace(?:\s+[\w:]+)?)\s*$")  # (`extern "C"`, blanked)


@lru_cache(maxsize=4)
def _scope_index(text: str) -> tuple[tuple[int, ...], tuple[bool, ...]]:
    """Where each `{`, `}` or `;` in `text` ends, and whether only namespace and extern blocks are open after it:
    `at_file_scope` at any position from a single scan, reused across lookups in the same text."""
    clean = _blank(text)
    ends: list[int] = []
    states: list[bool] = []
    opened: list[bool] = []
    last = 0
    for m in re.finditer(r"[{};]", clean):
        if m.group() == "{":
            opened.append(bool(_SCOPE_BLOCK.search(clean[last:m.start()])))
        elif m.group() == "}" and opened:
            opened.pop()
        last = m.end()
        ends.append(last)
        states.append(all(opened))
    return tuple(ends), tuple(states)


def at_file_scope(text: str, at: int) -> bool:
    """True when `at` is outside every block of code: only namespace and extern blocks, which hold definitions,
    are open there. A call followed by a block inside a function (`while (f() != 0) {`, `} else if (f(x) == 0) {`)
    otherwise passes for a definition of `f`; the first candidate stays the fallback for a method defined inside
    its C++ class body, which isn't at file scope."""
    ends, states = _scope_index(text)
    i = bisect.bisect_right(ends, at) - 1
    return True if i < 0 else states[i]


def find(text: str, name: str) -> tuple[int, int] | None:
    """(start, end) of the definition of `name`, or of its asm stub; None when absent."""
    clean = _blank(text)
    simple = name.split("::")[-1]
    fallback = None  # the first candidate, for a C++ method defined inside its class body
    if "::" in name:  # Class::method: match it exactly
        pat = re.compile(rf"(?<![\w:~]){re.escape(name)}\s*\(")
    else:  # plain name: also match a definition written as Class::name
        pat = re.compile(rf"(?<![\w:~])(?:[\w~<>]+::)*{re.escape(name)}\s*\(")
    for m in pat.finditer(clean):
        # walk to the end of the parameter list
        depth, i = 0, m.end() - 1
        while i < len(clean):
            c = clean[i]
            depth += (c == "(") - (c == ")")
            i += 1
            if depth == 0:
                break
        # a definition continues with optional qualifiers (const, throw()) or K&R parameter declarations, then '{'
        j = i
        while j < len(clean) and clean[j].isspace():
            j += 1
        if j < len(clean) and clean[j] == ";":
            continue  # a prototype or a call
        while j < len(clean) and clean[j] != "{":
            nxt = clean.find(";", j)
            brace = clean.find("{", j)
            if brace == -1:
                j = len(clean)
                break
            if nxt == -1 or brace < nxt:
                j = brace
                break
            if any(c in clean[j:nxt] for c in "(){}="):
                j = len(clean)
                break
            j = nxt + 1  # one K&R parameter declaration
        if j >= len(clean) or clean[j] != "{":
            continue
        line_start = clean.rfind("\n", 0, m.start()) + 1
        if clean[line_start:m.start()].strip().startswith(("#", "return", "if", "else")):
            continue
        # include the return type / storage class on preceding lines that belong to this declaration
        start = line_start
        prev_end = start - 1
        while prev_end > 0:
            prev_start = clean.rfind("\n", 0, prev_end) + 1
            prev = clean[prev_start:prev_end].strip()
            if prev and not prev.endswith((";", "}", "{", ")")) and not prev.startswith("#") and re.fullmatch(r"[\w\s\*&:<>,]+", prev):
                start = prev_start
                prev_end = prev_start - 1
            else:
                break
        depth, k = 0, j
        while k < len(clean):
            depth += (clean[k] == "{") - (clean[k] == "}")
            k += 1
            if depth == 0:
                break
        if k < len(text) and text[k] == "\n":
            k += 1
        if at_file_scope(text, start):
            return start, k
        if fallback is None:
            fallback = (start, k)
    return fallback if fallback is not None else _stub(text, simple)


def get(text: str, name: str) -> str | None:
    span = find(text, name)
    return text[span[0]:span[1]] if span else None


def replace(text: str, name: str, code: str) -> str:
    """Put `code` in place of the function (or its stub); append it when the function isn't there yet."""
    code = code.strip("\n") + "\n"
    span = find(text, name)
    if span is None:
        return text.rstrip("\n") + "\n\n" + code
    return text[:span[0]] + code + text[span[1]:]


# Reccmp annotations (`// FUNCTION: 0x...`, `// GLOBAL:`, ...) label an address, they don't describe the function
# that happens to follow them.
_MARKER = re.compile(r"//\s*(?:FUNCTION|STUB|TEMPLATE|SYNTHETIC|LIBRARY|GLOBAL|VTABLE|STRING|LINE):")


def comment_above(text: str, start: int) -> int:
    """Where a block of comments immediately above `start` begins, stopping at blank lines, pragmas and markers."""
    at = start
    while at > 0:
        prev = text.rfind("\n", 0, at - 1) + 1
        line = text[prev:at].strip()
        if line.startswith("//") and not _MARKER.match(line):
            at = prev
        elif line.endswith("*/"):
            opens = text.rfind("/*", 0, at)
            if opens < 0 or text[text.rfind("\n", 0, opens) + 1:opens].strip():
                break
            at = text.rfind("\n", 0, opens) + 1
        else:
            break
    return at


def without(text: str, names) -> str:
    """Remove the file-scope definitions of `names` (with comments attached to them) from `text`; leave pragmas."""
    for name in names:
        span = find(text, name)
        if span is None or not at_file_scope(text, span[0]):
            continue
        lo = comment_above(text, span[0])
        text = text[:lo] + text[span[1]:]
    return text
