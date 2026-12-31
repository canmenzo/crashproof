# crashproof

crashproof looks for memory bugs in C code with an AI model, and believes none of them until the code
crashes. For every bug it can prove, it writes a patch, tests the patch, and leaves you a report draft
to read.

You point it at a folder of C source with a small fuzz harness. It is for code you maintain, or for a
local copy of open source code you want to help fix. It never tests a remote system and never sends a report.

## What you need

- A Mac with Apple silicon. All building and running happens there, in a sandbox. You can start
  crashproof on that Mac, or on another computer that reaches it over ssh.
- On the Mac: Xcode command line tools and [Homebrew](https://brew.sh) in `/opt/homebrew`.
- Where you start it: [uv](https://docs.astral.sh/uv/), which brings Python 3.11 or newer, and the
  [Claude Code](https://claude.com/claude-code) CLI, signed in. The steps without a model work without
  the CLI. Model calls count against your plan or are billed to you.

## Install

On the Mac:

```
xcode-select --install
brew install llvm@22 lld@22 cbmc wasi-libc wasmtime
```

Then, where you want to start it, with uv installed:

```
git clone https://github.com/canmenzo/crashproof
cd crashproof
uv sync
uv run crashproof targets
```

The last command lists the bundled targets. Each line should say `allowed`.

If you start it on another computer, open `crashproof.toml` and set `ssh_host` to the Mac, for example
`you@my-mac.local`. Login must work with a key, because nobody is there to type a password. Jobs run in
`~/crashproof/runs` on the Mac. Set `remote_folder` to move that, but not to a folder with a `runs/` of
your own: entries older than an hour are deleted.

## First run

Start with the part that needs no model. It builds three real libraries before and after a public
security fix, and shows that a saved input crashes the old version and not the new one:

```
uv run python -m crashproof.level3 confirm
```

Then run one full pass on `t09`, a small config parser with a planted bug:

```
uv run crashproof pass t09
```

This usually makes three or four model calls and prints the folder with the results. If the bug was proven,
read `report-0.md` there first.

## How a pass works

1. **Scan.** The model reads the source in a throwaway copy and claims bugs. Each claim has a function, a
   reason, a confidence and an input that should trigger the bug. It cannot run commands or read files outside that copy.
2. **Prove.** The code is built with AddressSanitizer and UBSan and run on each input. A claim is proven
   only if the crash is in the function it named. The inputs also run on a 32-bit build, because some size
   calculations only overflow there. The same build reports heap memory that is read before anything was
   written to it. Then a short fuzz pass looks for more, and what only the fuzzer
   found is listed apart. Two more lists in `proof.json` are not findings: minor warnings, such as a signed
   overflow that leads to no bad memory access, and crashes that happen only when a memory request is refused.
3. **Patch.** A model gets the source and the crash report and edits the copy.
4. **Verify.** The crash input must run clean, the sample files must give byte-identical output, a fuzz
   pass from the crash input must find nothing, and 200 variants of that input must run clean.
5. **Bound.** A model writes a proof harness, and the model checker CBMC tries to prove the patched code
   for every input up to a small size. The harness must first find the bug in the unpatched code,
   or it is thrown away.
6. **Report.** You get a Markdown draft with the status "waiting for human".

A patch that passes everything is labelled "machine-checked, needs human review". Nothing is ever
labelled fixed. Each stage writes a file, so a pass that stopped half way continues where it stopped.

## Add your own target

Make a folder `targets/<name>/`:

```
target.toml    where the code comes from
src/           the C files
harness.c      LLVMFuzzerTestOneInput, which hands one input to your parser
tests/         a few valid sample files
```

For your own code, `target.toml` needs three lines:

```
kind = "training"
source = "my project"
license = "MIT"
```

By default every `.c` file directly in `src/` is compiled. The verify stage also builds the program
without the harness and compares its output on the sample files, so `src/` needs a `main.c` that takes a
file name and prints what it parsed. `targets/t09` is a small example to copy.

For someone else's project use `kind = "oss"`. It also needs the full commit hash, the project's
security policy, its private contact and the git blob hash of every file in `src/`. If a file
differs from that commit, crashproof refuses the target. `targets/r03` shows this, with a `[build]` recipe for code in
subfolders. Set `max_patches = 0` in `crashproof.toml` for these targets. Scan and prove work, but patch and
verify expect a `main.c` and all files directly in `src/`, and a pinned copy may not have extra files.

Report what you find to the maintainers in private, after you have reproduced it by hand.

## Check a published fix

If a project has published a fix, crashproof can start from it. The target must already contain the fix, and you
need a local clone with its history:

```
git clone https://github.com/DaveGamble/cJSON ../cJSON
uv run crashproof pass r02 --fix ../cJSON 3ef4e4e
```

The model then answers only two questions. Is the fix complete, tried with the old bad input and variations of it?
And is the same mistake made anywhere else? The inputs also run on the code with the fix taken out, so an input
that never reached the old bug is not taken as good news. You get one of four verdicts:

- `not complete`: an input aimed at the fix still crashes the function it was aimed at.
- `unclear`: the fixed code crashes, but this can be the old bug or another one behind the same helper function.
- `no hole found`: the inputs that crash the old code no longer do. That is not a proof.
- `nothing shown about the fix`: no input crashed the old code, or one of the versions could not be built.

A similar place that could not be proven is printed as a lead, not as a finding.

## Safety limits

Compilers, targets, fuzzers and scripts written by the model run under `sandbox-exec` with a policy that
denies everything by default. They have no network and cannot signal other processes. They can read the
toolchain, system libraries and their own work folder, and write only to a few folders inside it. Each
step has limits on time, memory, disk and processes.

This is not a virtual machine. Untrusted code shares the kernel with the rest of your Mac, and Apple has
deprecated `sandbox-exec`. Use a throwaway VM for code you do not trust. [docs/sandbox.md](docs/sandbox.md)
has the full policy, the tests against it and the known gaps.

A hostile project could put instructions for the model in its source. The model has no shell. It can read the
throwaway copy, and edit it in the patch stage.

## Measured results

All runs are from 2026-12-30. The planted set has six programs of 638 to 792 lines with eight
bugs, and a clean twin of each. Two runs per model, scan and prove only:

| | haiku | sonnet | opus |
|---|---|---|---|
| bugs named, of 8 | 8 and 8 | 8 and 8 | 8 and 8 |
| bugs proven, of 8 | 6 and 6 | 8 and 8 | 8 and 7 |
| wrong claims | 0 and 0 | 0 and 0 | 0 and 0 |

All 8 patches from the full opus run passed the checks. CBMC proved 6 of them up to a small size and ran
out of memory on the other 2.

These numbers flatter the tool. The set is too easy: a fuzzer with the sample files finds all eight bugs
in 30 seconds without a model. The bugs were also written by the same family of models that then looked for them.

On three real libraries (minimp3, cJSON, coreMQTT), each just before a public fix, haiku and sonnet named
and proved the known bug in all three, one run each. The models may remember those bugs from training, so
this does not measure finding unknown ones. On a fourth library, not bundled here, sonnet missed the known bug.

[docs/measurements.md](docs/measurements.md) has the full tables, the claims that went wrong and the
patches that passed every check and still need a decision.

## Known limits

- C only, and only code that builds from a list of files, include folders and defines. No configure step.
- Inputs are capped at 1 MB, and at 4096 bytes in the fuzzer.
- "Not proven" does not mean false. The model has been right about bugs that no input here could show.
- The output check is only as good as your sample files.
- The 32-bit build misses overflows of stack and global buffers. Leaks and hangs do not
  count as findings.
- Refused memory requests are tried only on that build, on the valid sample files, one at a time and for at most
  30 seconds. The pass says when it could not try them all.
- It does not check whether a crash is already known or already fixed upstream.
- The tests ran on a Mac. The model runs were started on Windows with the Mac over ssh. Starting a
  model run on the Mac itself, or on Linux, has not been tried.

## More commands

```
uv run crashproof check-set --level 2     # the planted set against its answer key, no model, over 15 minutes
uv run crashproof bench --level 2 --scan-model sonnet --scan-only
uv run crashproof run                     # pass after pass over the planted set, with daily caps
uv run ruff check . && uv run mypy && uv run pytest -q
```

`crashproof run` stops when you create a file named `STOP` in this folder. The models, fuzz times and
daily caps are in `crashproof.toml`. Tests that build C code only run on a Mac. From another computer,
`bash tests/sync-and-run.sh uv run pytest -q` copies the project to `remote_folder` on the Mac and runs
them there.

## License

MIT, see [LICENSE](LICENSE). The libraries in `targets/r01` to `targets/r06` keep their own licenses, see
[THIRD-PARTY.md](THIRD-PARTY.md).
