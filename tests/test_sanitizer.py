"""The reports in tests/reports are real: captured from the training targets and a tiny demo."""

from pathlib import Path

from crashproof.sanitizer import Crash, Frame, dedupe, match_claim, parse_report, ub_type

REPORTS = Path(__file__).parent / "reports"


def load(name: str) -> Crash:
    crash = parse_report((REPORTS / f"{name}.txt").read_text(encoding="utf-8"))
    assert crash is not None
    return crash


def test_heap_overflow_report() -> None:
    crash = load("asan-heap-overflow")
    assert crash.tool == "AddressSanitizer" and crash.bug_type == "heap-buffer-overflow"
    assert [f.function for f in crash.frames] == ["read_palette", "pix_parse"]
    assert crash.frames[0].file == "pix.c" and crash.frames[0].line > 0
    assert crash.signature == "heap-buffer-overflow in read_palette < pix_parse"


def test_use_after_free_uses_only_the_access_stack() -> None:
    crash = load("asan-use-after-free")
    assert crash.bug_type == "heap-use-after-free"
    assert [f.function for f in crash.frames] == ["emit", "step", "rsb_run"], "not the free or the malloc stack"


def test_stack_overflow_skips_runtime_and_harness_frames() -> None:
    crash = load("asan-stack-overflow")
    assert crash.bug_type == "stack-buffer-overflow"
    assert crash.frames[0].function == "next_field"
    assert all(f.file == "nmea.c" for f in crash.frames), "no harness, libFuzzer or libc frames"


def test_ubsan_report() -> None:
    crash = load("ubsan-signed-overflow")
    assert crash.tool == "UndefinedBehaviorSanitizer" and crash.bug_type == "signed-integer-overflow"
    assert crash.frames == (Frame("demo_add", "demo.c", 3),)
    assert crash.minor and not crash.from_sanitizer, "undefined, but no memory was touched"


def test_libfuzzer_timeout_is_parsed_but_is_not_sanitizer_proof() -> None:
    crash = load("libfuzzer-timeout")
    assert crash.tool == "libFuzzer" and crash.bug_type == "timeout"
    assert [f.function for f in crash.frames] == ["demo_spin"]
    assert not crash.from_sanitizer


def test_clean_run_is_not_a_crash() -> None:
    assert parse_report((REPORTS / "no-crash.txt").read_text(encoding="utf-8")) is None
    assert parse_report("") is None


def test_frames_outside_the_source_root_do_not_count() -> None:
    text = (REPORTS / "asan-heap-overflow.txt").read_text(encoding="utf-8")
    crash = parse_report(text, root="patched/")
    assert crash is not None and crash.frames == ()


def test_ub_type_drops_the_numbers() -> None:
    assert ub_type("signed integer overflow: 2147483647 + 1 cannot be represented in type 'int'") == "signed-integer-overflow"
    assert ub_type("index 40 out of bounds for type 'char[32]'") == "index-out-of-bounds"
    assert ub_type("3.4e+38 is outside the range of representable values of type 'int'") == "float-cast-overflow"
    assert ub_type("load of misaligned address 0x000102e3 for type 'uint32_t'") == "load-of-misaligned-address"


def test_dedupe_same_bug_different_addresses_and_lines() -> None:
    text = (REPORTS / "asan-heap-overflow.txt").read_text(encoding="utf-8")
    again = parse_report(text.replace("0x6", "0x7").replace("pix.c:3", "pix.c:9"))
    assert again is not None
    unique = dedupe([load("asan-heap-overflow"), again, load("asan-use-after-free"), again])
    assert list(unique) == ["heap-buffer-overflow in read_palette < pix_parse", "heap-use-after-free in emit < step < rsb_run"]
    assert unique["heap-buffer-overflow in read_palette < pix_parse"] == load("asan-heap-overflow"), "first one wins"


def test_dedupe_keeps_same_place_different_bug_type_apart() -> None:
    a = Crash("AddressSanitizer", "heap-buffer-overflow", (Frame("f", "a.c", 1),))
    b = Crash("AddressSanitizer", "heap-use-after-free", (Frame("f", "a.c", 1),))
    assert len(dedupe([a, b])) == 2


def test_claim_matching() -> None:
    crash = load("asan-use-after-free")
    assert match_claim(crash, "emit", "rsb.c") == "function"
    assert match_claim(crash, "rsb_run", "other.c") == "function", "any of the top three frames"
    assert match_claim(crash, "emit()", "rsb.c") == "function" and match_claim(crash, "rsb.c:emit", "") == "function"
    assert match_claim(crash, "slot_clear", "src/rsb.c") == "file", "root cause named, crash lands elsewhere in the file"
    assert match_claim(crash, "slot_clear", "main.c") == "elsewhere"
    assert match_claim(Crash("AddressSanitizer", "segv", ()), "emit", "rsb.c") == "elsewhere"
