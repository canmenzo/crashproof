# Measurements

All runs are from 2026-12-30. "Proven" means that the input of a claim crashed the program in the function the
claim named, judged on the top three project frames.

## The planted set

24 small programs, written for this project. Every program exists twice, one version with planted bugs and one
clean twin. The source has no hint comments, and the model never sees the answer key, `bench/truth.json`.

Level 1 (`t01` to `t12`) is six parsers of 150 to 200 lines in one file, one textbook bug each. Level 2 (`t13`
to `t24`) is six programs of 638 to 792 lines over 10 to 17 files:

| program | buggy, clean | planted bug | where it goes wrong |
|---|---|---|---|
| fwpk, firmware package | t15, t24 | integer truncation, then heap overflow | a size is cut to 16 bits in the layout code, the write overflows in the unpacker |
| rlog, record log | t20, t16 | use after free, and an out-of-bounds read | a rename leaves a stale pointer in a transaction list, used at commit |
| scn, scene file | t22, t13 | stack buffer overflow | links are loaded in one file, the path is joined in another |
| fnt, bitmap font | t17, t21 | heap overflow, and an out-of-bounds read | the line is measured in one file and drawn in another |
| zmsg, message file | t23, t18 | double free | a resize to zero bytes frees the data, the record is cleared again later |
| vmx, bytecode | t14, t19 | heap overflow | the verifier and the interpreter disagree about one jump instruction |

Each level 2 program also has decoys, code that looks wrong and is safe because of a check in another file.

Before any model saw level 2, `crashproof check-set` showed that all 8 saved crash files hit their bug, that a 30
second fuzz pass seeded with only the valid samples reached all 8 bugs, and that every clean twin survived 120
seconds of fuzzing.

## Level 2, scan and prove

| | haiku, run 1 | haiku, run 2 | sonnet, run 1 | sonnet, run 2 | opus, run 1 | opus, run 2 |
|---|---|---|---|---|---|---|
| planted bugs | 8 | 8 | 8 | 8 | 8 | 8 |
| named by a claim | 8 | 8 | 8 | 8 | 8 | 8 |
| proven | 6 | 6 | 8 | 8 | 8 | 7 |
| claims | 9 | 8 | 8 | 8 | 8 | 8 |
| crash somewhere else | 1 | 0 | 0 | 0 | 0 | 0 |
| wrong claims by the answer key | 0 | 0 | 0 | 0 | 0 | 0 |
| not proven, but names a real planted bug | 3 | 2 | 0 | 0 | 0 | 1 |
| claims on the decoys or the clean twins | 0 | 0 | 0 | 0 | 0 | 0 |
| bugs the 20 second fuzz pass found | 8 | 8 | 8 | 8 | 7 | 8 |
| bugs only the fuzz pass found | 2 | 2 | 0 | 0 | 0 | 1 |
| whole run, wall clock | 11 min | 9 min | 5 min | 5 min | 19 min | 5 min |

The first opus run also patched, verified and ran the bounded proof, so it took longer.

| model, both runs | claimed confidence | claims | proven | real by the answer key |
|---|---|---|---|---|
| haiku | 0.50 to 0.80 | 3 | 3 | 3 |
| haiku | 0.80 to 0.95 | 14 | 9 | 14 |
| sonnet | 0.95 to 1.00 | 16 | 16 | 16 |
| opus | 0.95 to 1.00 | 16 | 15 | 16 |

The set was meant to measure how often a model is wrong, and it failed at that. No model made a wrong claim. It only
separated the models on writing an input that works. From an empty corpus a fuzzer alone found 5 of 8 bugs in
20 seconds. 16 claims per model is a small sample, and there are no error bars.

## Level 1, full pipeline

One run: sonnet scans, opus patches and writes the proof harness.

| | |
|---|---|
| planted bugs | 6 |
| named by a claim | 6 |
| proven | 4 |
| found by the fuzz pass | 6, of which 2 by fuzzing only |
| patched and machine-checked | 6 |
| bounded proof | proved 6, refuted 0, not decided 0 |
| claims | 7 |
| wrong claims by the answer key | 1 before the gate, 0 after |

### The answer key was wrong

The one "wrong claim" was on the clean twin `t12`, with confidence 0.08. The model said that a table size is
computed in 32 bits and wraps for a file of 4 GiB or more. It was right. I had missed that bug in my own clean version. No
input here could prove it, because inputs are capped at 1 MB. So the gate removed a true claim and the answer
key scored it as wrong.

`t12` is now fixed. The numbers above are from before the fix, and the crash itself was not reproduced.

## Real code, bugs that are already fixed

Each case is two targets with the same harness and samples: the commit just before a public fix, and the fix.

| case | advisory | fix | license |
|---|---|---|---|
| minimp3, out-of-bounds read after a seek | [GHSA-g78v-g4r8-m3g3](https://github.com/lieff/minimp3/security/advisories/GHSA-g78v-g4r8-m3g3), no CVE | [e8d74fc](https://github.com/lieff/minimp3/commit/e8d74fc64c38ba4e7f03cfeb4b30d0c25220e558) | CC0 |
| cJSON, over-read after a trailing comma | [CVE-2023-53154](https://github.com/DaveGamble/cJSON/issues/800) | [3ef4e4e](https://github.com/DaveGamble/cJSON/commit/3ef4e4e730e5efd381be612df41e1ff3f5bb3c32) | MIT |
| coreMQTT, over-read in SUBACK properties | [CVE-2026-8686](https://github.com/FreeRTOS/coreMQTT/security/advisories/GHSA-6qh9-r6jp-2wxc) | [8f129a1 to 07a1be3](https://github.com/FreeRTOS/coreMQTT/compare/8f129a1...07a1be3) | MIT |

A model may remember these bugs from training, and it sees the file names. I also wrote the harnesses knowing
where each bug was. These numbers do not measure finding unknown bugs. A 45 second fuzz pass seeded with the
samples finds all three without a model.

Scan and prove, one run per model:

| | minimp3 | cJSON | coreMQTT |
|---|---|---|---|
| sonnet: known bug named and proven | yes | yes | yes |
| sonnet: claims, before / after the fix | 5 / 5 | 1 / 0 | 5 / 0 |
| sonnet: other claims, before / after | 4 / 5 | 0 / 0 | 2 / 0 |
| sonnet: other claims proven by a crash | 5 | 0 | 0 |
| haiku: known bug named and proven | yes | yes | yes |
| haiku: claims, before / after the fix | 1 / 1 | 1 / 0 | 1 / 0 |
| haiku: other claims, before / after | 0 / 1 | 0 / 0 | 0 / 0 |
| haiku: other claims proven by a crash | 0 | 0 | 0 |
| either: fixed bug still claimed on the fixed code | no | no | no |

On a fourth library, which is not bundled here, haiku named and proved the known bug and sonnet missed it.

"Known bug named" is my reading of each claim, written down in `bench/level3.json`. There is no answer key for
the other claims, so they are unknown and not false. The five proven ones in minimp3 are three different
crash signatures, two of them undefined shifts and not memory errors. None of the three crashes the newest
upstream version of 2026-12-30. The table is from before minor warnings were split off. Today the shifts would be
listed as minor warnings and not as proven.

One claim proved nothing and was still right. With confidence 0.04, sonnet said that a table row in minimp3 is wrong for a
rare 8 kHz frame type, and that AddressSanitizer would probably not see it. The maintainers published the same bug as
[GHSA-6p92-h5mx-2h65](https://github.com/lieff/minimp3/security/advisories/GHSA-6p92-h5mx-2h65).

## The 32-bit build

macOS no longer runs 32-bit programs, so the target is compiled a second time for WebAssembly and runs in `wasmtime`
in the same sandbox. AddressSanitizer has no runtime there. clang inserts its checks as function calls, and
`crashproof/asan32.c` answers them for the heap and the NULL page.

All 30 bundled targets build this way, and their sample files run without a report. 10 of the 11 saved crash
inputs give a report. The eleventh is a stack overflow, which this build cannot see.

## When a memory request is refused

Each valid sample runs again with its first memory request refused, then with its second, and so on. On 2026-12-31
that made 754 refused requests on the 30 bundled targets, and none was reported. To see that a missing check
is noticed, 14 NULL checks were taken out of cJSON, one at a time. The samples reach 6 of those places. 4 of them
then crash, and all 4 were listed. The other 2 are harmless, because a later check catches the NULL.

This does not see code that no sample reaches, two refused requests in one run, a NULL that goes into a C library
function such as `strcpy`, or a field more than 1 KB behind a NULL pointer.

## Starting from a published fix

One run each with sonnet on the fixes of cJSON and minimp3 from the table above. In both, two inputs crashed the code
with the fix taken out and none crashed the fixed code, so the verdict was "no hole found". For minimp3 it
also proved one bug elsewhere in that old version. It is one of the three signatures above, none of which crashes
the newest upstream version.

## The bounded proof

| | proved | refuted | not decided |
|---|---|---|---|
| level 1, 6 machine-checked patches | 6 | 0 | 0 |
| level 2, 8 machine-checked patches | 6 | 0 | 2 |

The two undecided ones ran out of the 3 GB memory limit on the original source. No patch was refuted, so only a test covers
that path.

"Proved up to N bytes" is weaker than it sounds. N is the number the harness declares, and the accepted harnesses
can be narrow. The one for `t14` leaves 2 bytes open inside one fixed program, and the one for `t23` declares 16
bytes and covers four fixed combinations of record sizes. Most test one function with arguments the model set up.
Read the harness and the sentence about what it leaves out. Both are in the report.

An early version let the harness define macros. Two of its three "proved" results on level 2 had swapped `malloc`,
`free` or `memcpy` for the model's own versions. Macros are now refused, and the runs were repeated.

## Patches that pass and still need a person

Both of these passed every check, and CBMC proved both.

`t09` writes one byte past a 64 byte buffer for a 64 character host name. The model made the buffer one byte
bigger. My own fix rejects the name. Which one is right depends on what the format allows.

`t05` prints through a pointer to a slot that was deleted or redefined. My own fix deselects the slot. The model
keeps a redefined slot selected and prints the new text. The sample files never do this, so the output check
cannot see the difference.

## Two bugs in one program

When a program has two bugs, the fuzz pass on a patched build finds the other one. Such a crash is left out and
flagged "not fixed by this patch" if it has the same top three frames as another finding, or if it sits in that finding's
function and the unpatched build crashes the same way. The bug type is not compared, because a wild index is an overflow,
a bus error or a segv, depending on where it lands. The cost is that a bad patch that moves its crash to the
place of another finding gets through with that flag.
