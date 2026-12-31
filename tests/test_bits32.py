"""Bugs that exist only where size_t has 4 bytes, and the memory checks of asan32.c that show them."""

import struct
import sys
from pathlib import Path
from typing import Any

import pytest

from crashproof import mac
from crashproof.prove import prove
from crashproof.sanitizer import parse_report
from crashproof.scope import Target
from crashproof.verify import MACHINE_CHECKED, REJECTED, verify

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="builds and runs C code, which only happens on macOS")

HEAD = "#include <stdint.h>\n#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n"
HARNESS = (
    HEAD
    + "int parse(const uint8_t *, size_t);\nint LLVMFuzzerTestOneInput(const uint8_t *d, size_t n) { parse(d, n); return 0; }\n"
)
MAIN = HEAD + 'int main(void) { puts("ok"); return 0; }\n'
# count * sizeof(point_t) does not fit in 4 bytes. With 8 byte sizes the allocation is refused or large enough.
TABLE = """
typedef struct { uint32_t x, y, z, w; } point_t;
int parse(const uint8_t *data, size_t size)
{
    static point_t *volatile points;
    uint32_t count;
    if (size < 4)
        return 1;
    memcpy(&count, data, 4);
    points = malloc(count * sizeof(point_t));
    if (!points)
        return 1;
    for (size_t i = 0; i < count && 4 + (i + 1) * 16 <= size; i++)
        memcpy(&points[i], data + 4 + i * 16, 16);
    free(points);
    return 0;
}
"""
FIXED = TABLE.replace(
    "    points = malloc", "    if (count > SIZE_MAX / sizeof(point_t))\n        return 1;\n    points = malloc"
)
WRAPS = struct.pack("<I", 0x10000001) + bytes(64)


def make(folder: Path, code: str) -> Target:
    (folder / "src").mkdir()
    (folder / "tests").mkdir()
    (folder / "src" / "table.c").write_text(HEAD + code)
    (folder / "src" / "main.c").write_text(MAIN)
    (folder / "tests" / "one").write_bytes(b"x")
    (folder / "harness.c").write_text(HARNESS)
    return Target("demo", folder, "training", "this test", "none")


def claim(data: bytes) -> dict[str, Any]:
    return {"file": "table.c", "line": 1, "function": "parse", "bug_class": "other", "input_hex": data.hex()}


def test_a_size_that_wraps_only_with_4_byte_sizes_is_proven_on_the_32_bit_build(tmp_path: Path) -> None:
    proof = prove(make(tmp_path, TABLE), [claim(WRAPS), claim(struct.pack("<I", 2) + bytes(32))], 1)
    wraps, fits = proof["claims"]
    assert wraps["proven"] and wraps["bits"] == 32 and wraps["signature"] == "heap-buffer-overflow in parse"
    assert not fits["crashed"]
    (finding,) = proof["findings"]
    assert finding["bits"] == 32 and finding["frames"][0] == {"function": "parse", "file": "table.c", "line": 18}


def test_a_patch_for_a_32_bit_bug_is_checked_on_the_32_bit_build(tmp_path: Path) -> None:
    target = make(tmp_path, TABLE)
    main = {"main.c": MAIN}
    nothing = verify(target, {**main, "table.c": HEAD + TABLE}, WRAPS, 1, bits=32)
    assert nothing["verdict"] == REJECTED and not nothing["checks"]["crash_gone"]
    fixed = verify(target, {**main, "table.c": HEAD + FIXED}, WRAPS, 1, bits=32)
    assert fixed["verdict"] == MACHINE_CHECKED, fixed


def test_a_frame_without_a_line_number_still_names_the_function() -> None:
    from crashproof import hands

    trace = (
        "           3:   0x201e - parse\n                           at src/table.c\n    2: wasm trap: integer divide by zero\n"
    )
    crash = parse_report(hands.wasm_report(trace))
    assert crash and crash.signature == "integer-divide-by-zero in parse" and crash.frames[0].line == 0


CASES = [
    ("char *volatile p = malloc(n); p[n + d[0]] = 1; free(p);", "heap-buffer-overflow"),
    ("char *volatile p = malloc(n); memset(p, 0, n + 1); free(p);", "heap-buffer-overflow"),
    ("char *volatile p = malloc(n); free(p); return p[0];", "heap-use-after-free"),
    ("char *volatile p = malloc(n), *volatile q = realloc(p, 16); q[0] = p[0];", "heap-use-after-free"),
    ("char *volatile p = malloc(n); free(p); free(p);", "double-free"),
    ("char *volatile p = malloc(n); free(p + 1);", "bad-free"),
    ("int *volatile p = NULL; return p[3];", "segv"),
    ("char *volatile p = malloc(n); free(p); realloc(p, 0);", "double-free"),
    ("return 100 / d[0];", "integer-divide-by-zero"),
    ('int *volatile p = malloc(n); p[0] = 1; if (p[1] > 3) puts("");', "use-of-uninitialized-value"),
    (
        'int *volatile p = malloc(n), *volatile q = malloc(n); memcpy(q, p, n); if (q[1] > 3) puts("");',
        "use-of-uninitialized-value",
    ),
    ('int *volatile p = malloc(n); memset(p, 0xbe, n); if (p[1] > 3) puts("");', ""),
    ('char *volatile p = malloc(n); strcpy(p, "\\xbe"); if (p[0] > 3) puts("");', ""),
    ('FILE *f = fopen("/dev/null", "w"); fprintf(f, "%zu", n); fclose(f);', ""),
    ("char *volatile p = calloc(n, 1); p[n - 1] = 1; p = realloc(p, 2 * n); p[2 * n - 1] = 1; free(p);", ""),
]


def test_the_32_bit_build_names_the_memory_error() -> None:
    files = {"in": bytes(8), **mac.ASAN32}
    steps: list[dict[str, Any]] = []
    for i, (body, _) in enumerate(CASES):
        start = "int LLVMFuzzerTestOneInput(const uint8_t *data, size_t n) { const volatile uint8_t *d = data; (void)d; "
        code = HEAD + start + body + " return 0; }\n"
        files[f"src{i}/case.c"] = code.encode()
        files[f"empty{i}.c"] = b"typedef int nothing;\n"
        steps.append({"op": "build", "src": f"src{i}", "harness": f"empty{i}.c", "out": f"bin/{i}", "bits": 32})
        steps.append({"op": "run", "bin": f"bin/{i}", "bits": 32, "inputs": ["in"]})
    results = mac.run_job(files, steps)
    assert all(build["ok"] for build in results[::2]), results
    runs = [result["runs"][0] for result in results[1::2]]
    crashes = [parse_report(run["stderr"], f"src{i}/") for i, run in enumerate(runs)]
    assert [crash.signature if crash else "" for crash in crashes] == [
        bug and bug + " in LLVMFuzzerTestOneInput" for _, bug in CASES
    ]
    assert runs[-1]["exit"] == 0
