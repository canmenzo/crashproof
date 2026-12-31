"""Undefined behaviour that touches no memory, like a large shift, must not hide a memory error or count as one."""

import sys
from pathlib import Path

import pytest
from test_bits32 import claim, make

from crashproof.prove import MINOR_ONLY, prove

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="builds and runs C code, which only happens on macOS")

# The first shift is undefined for every input. The size overflows an int, so the buffer is empty.
HIDDEN = """
int parse(const uint8_t *data, size_t size)
{
    static uint8_t *volatile rows;
    static volatile int flags, bias = -1;
    int count, i;
    flags = bias << 4;
    if (size < 3)
        return 1;
    count = data[0] | data[1] << 8 | data[2] << 16;
    rows = malloc(count * 65535 + 1);
    if (!rows || !count)
        return 1;
    for (i = 0; i < 8; i++)
        rows[(size_t)i * 65535] = 1;
    free(rows);
    return flags == 0;
}
"""
ONLY_MINOR = """
int parse(const uint8_t *data, size_t size)
{
    static volatile int flags, bias = -1;
    flags = bias << 4;
    return size && data[0] == flags;
}
"""


def test_a_memory_error_behind_a_minor_warning_is_proven_and_found_by_the_fuzz_pass(tmp_path: Path) -> None:
    proof = prove(make(tmp_path, HIDDEN), [claim(b"\x01\x00\x01")], 1)
    (checked,) = proof["claims"]
    assert checked["proven"] and checked["signature"] == "heap-buffer-overflow in parse" and "note" not in checked
    assert "heap-buffer-overflow in parse" in proof["fuzz_signatures"]
    minor = {"left-shift-of-negative-value in parse", "signed-integer-overflow in parse"}
    assert {m["signature"] for m in proof["minor"]} == minor and not minor & {f["signature"] for f in proof["findings"]}


def test_a_minor_warning_alone_is_listed_and_proves_nothing(tmp_path: Path) -> None:
    proof = prove(make(tmp_path, ONLY_MINOR), [claim(b"x")], 1)
    (checked,) = proof["claims"]
    assert not checked["proven"] and not checked["crashed"] and checked["note"] == MINOR_ONLY
    assert proof["findings"] == [] and proof["fuzz_signatures"] == []
    (minor,) = proof["minor"]
    assert minor["signature"] == "left-shift-of-negative-value in parse" and minor["where"].startswith("table.c:")
