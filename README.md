# crashproof

An AI model reads C code and guesses where the memory bugs are. crashproof then runs the code on every
guess, and keeps only the guesses that really crash.

A memory bug means that a program reads or writes memory it should not touch. One bad file can then crash
the program, or do worse.

- **You put in:** a folder of C code, a few valid sample files, and a short function that hands a file to
  your code.
- **You get out:** the input that crashes the program, a tested patch, and a report draft for you to check.
- **It is for:** people who maintain C code, or who check open source C code on their own computer.

It runs on a Mac with Apple silicon. It never tests a website or anyone else's system, and it never sends a
report.

## Example

`t09` is a small practice program in this repository, with a bug put in on purpose.

```
$ uv run crashproof pass t09
t09: 1 claims, 1 proven, 1 crashes, ...
113.4s, drafts in .../passes/t09/0001
```

One claim is one guess of the AI. Parts of the report from that run:

> **where:** cfg.c:30 in set_host
>
> **the model's reason:** The length check rejects only len > CFG_HOST_MAX, so len == 64 passes, but cfg->host is
> calloc'd with just CFG_HOST_MAX (64) bytes.
>
> **proof:** This 69 byte input stops the sanitizer build

```diff
- cfg->host = calloc(1, CFG_HOST_MAX);
+ cfg->host = calloc(1, CFG_HOST_MAX + 1);
```

> pass: the original input no longer crashes
>
> pass: benign tests print byte-identical output
>
> **Patch:** machine-checked, needs human review

## What the AI does, and what it does not

crashproof is more than a fuzzer. The AI makes the suggestions, and ordinary programs decide whether they hold.

1. **Guess (AI).** A model reads the code and names suspicious places, each with an input that should trigger
   the bug.
2. **Prove (no AI).** The code is built with sanitizers, compiler checks that stop a program at a bad memory
   access. A guess counts only if its input crashes the function it named.
3. **Search (no AI).** A fuzzer, a program that tries huge numbers of changed inputs, looks for more
   crashes for 20 seconds. These are listed apart from the AI's guesses.
4. **Patch (AI).** A model suggests a repair, for up to two crashes per pass.
5. **Check the patch (no AI).** The crash must be gone, the sample files must give the same output, and the
   fuzzer must find nothing new.
6. **Check small inputs (both).** The AI writes a test for CBMC, a tool that checks every possible input up
   to a small size.

A full pass needs the AI. These commands work without it:

- `uv run python -m crashproof.level3 confirm` shows that three old public bugs crash and their fixes do not
- `uv run crashproof check-set --level 2` tests the practice programs against the answer key

## Install

On the Mac, with [Homebrew](https://brew.sh) in `/opt/homebrew`:

```
xcode-select --install
brew install llvm@22 lld@22 cbmc wasi-libc wasmtime uv
git clone https://github.com/canmenzo/crashproof
cd crashproof
uv sync
uv run python -m crashproof.level3 confirm
```

The last command needs no AI and shows that the setup works. For a full pass you also need the
[Claude Code](https://claude.com/claude-code) command line tool, signed in. A pass usually makes three or four
AI calls, which count against your plan or are billed to you.

[docs/usage.md](docs/usage.md) explains how to add your own code, check a published fix, or start crashproof from
another computer.

## Does it work?

**Old bugs as an exam.** To test the tool, we need bugs with a known answer. So it got old versions of three
real libraries. Each bug was already fixed and made public by its project before the test on 2026-12-30:

- minimp3: [report](https://github.com/lieff/minimp3/security/advisories/GHSA-g78v-g4r8-m3g3),
  [fix](https://github.com/lieff/minimp3/commit/e8d74fc64c38ba4e7f03cfeb4b30d0c25220e558) from November 2026
- cJSON: [CVE-2023-53154](https://github.com/DaveGamble/cJSON/issues/800),
  [fix](https://github.com/DaveGamble/cJSON/commit/3ef4e4e730e5efd381be612df41e1ff3f5bb3c32) from May 2024
- coreMQTT: [CVE-2026-8686](https://github.com/FreeRTOS/coreMQTT/security/advisories/GHSA-6qh9-r6jp-2wxc),
  [fix](https://github.com/FreeRTOS/coreMQTT/compare/8f129a1...07a1be3) from March 2026

Two models, haiku and sonnet, each found and proved all three, in one run each. They may remember these bugs
from training, so this does not show that the tool finds unknown ones. On a fourth library, not included here,
sonnet missed the known bug.

**Practice programs.** Six programs hold eight planted bugs. In two runs per model, haiku proved 6 and 6, sonnet
8 and 8, opus 8 and 7. This set is too easy: a fuzzer alone, started from the sample files, finds all eight in 30 seconds.

All numbers, including what went wrong, are in [docs/measurements.md](docs/measurements.md).

## Limits

- "Not proven" does not mean wrong. Some real bugs cannot be shown with the inputs used here.
- A patch that passes every check can still be wrong. A person has to read it.
- It handles C code that builds from a plain list of files, without a configure step.
- It does not look for leaks or hangs, and does not check whether a bug is already known.
- Untrusted code runs in a sandbox without network, but that is not a virtual machine. For code you do not trust,
  use a throwaway VM. See [docs/sandbox.md](docs/sandbox.md).
- AI runs were started from Windows with the Mac over ssh. Starting one on the Mac itself is not tested yet.

## License

MIT, see [LICENSE](LICENSE). The libraries in `targets/r01` to `targets/r06` keep their own licenses, see
[THIRD-PARTY.md](THIRD-PARTY.md).
