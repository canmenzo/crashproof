# Using crashproof

## Start it from another computer

All building and running happens on the Mac. You can start crashproof there, or on another computer that reaches
the Mac over ssh. That computer needs [uv](https://docs.astral.sh/uv/), which brings Python 3.11 or newer, the
Claude Code command line tool, and this repository. The Mac needs the tools from the README, but not uv or Claude Code.

Open `crashproof.toml` and set `ssh_host` to the Mac, for example `you@my-mac.local`. Login must work with a key,
because nobody is there to type a password. Jobs run in `~/crashproof/runs` on the Mac. Set `remote_folder` to move
that, but not to a folder with a `runs/` of your own: entries older than an hour are deleted.

`uv run crashproof targets` lists the bundled programs. Each line should say `allowed`.

## How a pass works, in detail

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

## Add your own code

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

## All known limits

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
