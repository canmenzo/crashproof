"""Turns a sanitizer report into a small signature: the bug type plus the top frames in the project.

Two crashes with the same signature are counted as one bug. Line numbers are
left out on purpose so the signature survives small edits.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

TOP_FRAMES = 3
SUMMARY = re.compile(r"^SUMMARY: (AddressSanitizer|UndefinedBehaviorSanitizer): (\S+)", re.M)
RUNTIME_ERROR = re.compile(r"^(\S+?):(\d+):\d+: runtime error: (.+)$", re.M)
MINOR = re.compile(  # undefined behaviour without a bad access, see MINOR_CHECKS in hands.py. Anything unknown is not minor.
    r"left shift of|shift exponent|signed integer overflow|negation of|is outside the range of representable|misaligned address"
    r"|applying (non-)?zero offset|pointer index expression|(addition|subtraction) of unsigned offset|variable length array bound"
    r"|null pointer (passed|returned)|not a valid value for type|incorrect function type"
)
LIBFUZZER = re.compile(r"^SUMMARY: libFuzzer: (.+)$", re.M)
FRAME = re.compile(r"^\s*#(\d+) 0x[0-9a-f]+ in (.+?) (\S+?):(\d+)(?::\d+)?$")
ANY_FRAME = re.compile(r"^\s*#(\d+) 0x[0-9a-f]+ ")


@dataclass(frozen=True)
class Frame:
    function: str
    file: str
    line: int


@dataclass(frozen=True)
class Crash:
    tool: str  # AddressSanitizer, UndefinedBehaviorSanitizer or libFuzzer
    bug_type: str  # for example heap-buffer-overflow
    frames: tuple[Frame, ...]  # frames inside the project, innermost first
    minor: bool = False  # undefined behaviour that touched no memory. The run went on after it

    @property
    def signature(self) -> str:
        return self.bug_type + " in " + " < ".join(f.function for f in self.frames[:TOP_FRAMES])

    @property
    def from_sanitizer(self) -> bool:
        return self.tool != "libFuzzer" and not self.minor


def ub_type(message: str) -> str:
    """'signed integer overflow: 1 + 2 cannot be ...' becomes 'signed-integer-overflow'."""
    if "is outside the range of representable" in message:  # this one starts with the number
        return "float-cast-overflow"
    head = re.split(r":| for type | in type | of type ", message)[0]
    words = [w for w in re.sub(r"0x[0-9a-f]+|-?\d+", " ", head).split() if w.isalpha()]
    return "-".join(words[:5]) or "undefined-behavior"


def first_stack(report: str, start: int, root: str) -> tuple[Frame, ...]:
    """Project frames of the first stack trace after position start."""
    frames: list[Frame] = []
    seen = False
    for line in report[start:].splitlines():
        if not ANY_FRAME.match(line):
            if seen:
                break
            continue
        seen = True
        m = FRAME.match(line)
        if m and m.group(3).startswith(root):
            frames.append(Frame(m.group(2), m.group(3)[len(root) :], int(m.group(4))))
    return tuple(frames)


def undefined(report: str, root: str) -> list[Crash]:
    """Every UBSan message of a report, in order."""
    crashes = []
    for ub in RUNTIME_ERROR.finditer(report):
        frames = first_stack(report, ub.end(), root)
        if not frames and ub.group(1).startswith(root):
            frames = (Frame("?", ub.group(1)[len(root) :], int(ub.group(2))),)
        crashes.append(Crash("UndefinedBehaviorSanitizer", ub_type(ub.group(3)), frames, bool(MINOR.search(ub.group(3)))))
    return crashes


def parse_report(report: str, root: str = "src/") -> Crash | None:
    """What stopped the run, or else its first minor warning. root is the source folder inside the run directory."""
    error = re.search(r"ERROR: AddressSanitizer", report)
    summary = SUMMARY.search(report, error.start() if error else 0)
    ub = sorted(undefined(report, root), key=lambda crash: crash.minor)
    fuzzer = LIBFUZZER.search(report)
    if error and summary and summary.group(1) == "AddressSanitizer":
        return Crash("AddressSanitizer", summary.group(2).lower(), first_stack(report, error.start(), root))
    if ub and not ub[0].minor:
        return ub[0]
    if fuzzer:
        start = max(report.find("ERROR: libFuzzer"), 0)
        return Crash("libFuzzer", fuzzer.group(1).strip().replace(" ", "-"), first_stack(report, start, root))
    return ub[0] if ub else None


def dedupe(crashes: list[Crash]) -> dict[str, Crash]:
    """One crash per signature, the first one seen wins."""
    unique: dict[str, Crash] = {}
    for crash in crashes:
        unique.setdefault(crash.signature, crash)
    return unique


def match_claim(crash: Crash, function: str, file: str) -> str:
    """How well a crash supports a claim: 'function', 'file' or 'elsewhere'.

    Only 'function' proves a claim: the claimed function is one of the top frames of the crash.
    'file' is kept as a weaker number, because in a small program almost any crash is in the claimed file.
    """
    named = set(re.findall(r"\w+", function))
    if any(f.function in named for f in crash.frames[:TOP_FRAMES]):
        return "function"
    if crash.frames and Path(crash.frames[0].file).name == Path(file).name:
        return "file"
    return "elsewhere"
