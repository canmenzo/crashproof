"""Every memory request of a valid sample is refused once. Code that copes is not reported, code that crashes is."""

import sys
from pathlib import Path

import pytest
from test_bits32 import HARNESS, claim, make

from crashproof.prove import prove

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="builds and runs C code, which only happens on macOS")

# The first byte of the input picks one way to deal with a refused request.
CODE = """
static char *volatile a, *volatile b;

static int copes(void)
{
    a = malloc(8);
    if (!a)
        return 1;
    b = realloc(a, 16);
    if (!b) {
        free(a);
        return 1;
    }
    b[15] = 1;
    free(b);
    return 0;
}

static void *or_stop(size_t size)
{
    void *p = malloc(size);
    if (!p)
        abort();
    return p;
}

static int forgets(void)
{
    a = malloc(8);
    if (!a)
        return 1;
    b = calloc(2, 8);
    b[3] = 1;
    free(b);
    free(a);
    return 0;
}

static int cleans_up_twice(void)
{
    a = malloc(8);
    b = malloc(8);
    if (!b)
        free(a);
    free(a);
    free(b);
    return 0;
}

static int copies_text(void)
{
    a = strdup("text"); /* the C library makes the request */
    a[0] = 'T';
    free(a);
    return 0;
}

int parse(const uint8_t *data, size_t size)
{
    switch (size ? data[0] : 0) {
    case 'c': return copes();
    case 's': a = or_stop(8); a[0] = 1; free(a); return 0;
    case 'f': return forgets();
    case 't': return cleans_up_twice();
    case 'd': return copies_text();
    }
    return 0;
}
"""


def test_only_code_that_does_not_cope_with_a_refused_request_is_listed(tmp_path: Path) -> None:
    target = make(tmp_path, CODE)
    for kind in "csftd":
        (target.tests / kind).write_bytes(kind.encode())
    proof = prove(target, [claim(b"f")], 1)
    refused = {r["signature"]: r for r in proof["refused"]["crashes"]}
    forgetful = {"segv in forgets < parse", "segv in copies_text < parse"}
    assert set(refused) == {*forgetful, "double-free in cleans_up_twice < parse"}
    forgets = refused["segv in forgets < parse"]
    assert forgets["input"] == "f" and forgets["number"] == 2 and forgets["request"].startswith("table.c:")
    assert forgets["request"].endswith(" in forgets")
    assert proof["refused"]["tried"] == 2 + 1 + 2 + 2 + 1 and proof["refused"]["complete"]
    assert not proof["findings"] and not proof["claims"][0]["proven"], "it crashes only when memory runs out"


def test_a_request_of_the_harness_itself_is_not_the_projects_fault(tmp_path: Path) -> None:
    target = make(tmp_path, "int parse(const uint8_t *data, size_t size) { return size ? data[0] : 0; }\n")
    copy = "uint8_t *volatile c = malloc(n); if (c) memcpy(c, d, n); parse(c, n); free(c);"
    target.harness.write_text(HARNESS.replace("parse(d, n);", copy))
    refused = prove(target, [], 1)["refused"]
    assert refused["crashes"] == [] and refused["tried"] == 1


def test_a_target_without_a_32_bit_build_is_not_called_clean(tmp_path: Path) -> None:
    target = make(
        tmp_path, "#if __SIZEOF_POINTER__ == 4\n#error\n#endif\nint parse(const uint8_t *d, size_t n) { return n ? *d : 0; }\n"
    )
    assert prove(target, [], 1)["refused"] == {"tried": 0, "complete": False, "crashes": []}
