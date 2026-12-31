# Changelog

Every change to this fork gets its own version and its own entry here, newest first. The rules:

- One change per version. The version is bumped with `python3 maintenance/tools/bump_version.py X.Y.Z`, which moves
  `pyproject.toml`, `src/decompnet/__init__.py` and `uv.lock` together.
- Headings are exactly `## [X.Y.Z] - YYYY-MM-DD` (the 0.10.6 anchor at the bottom says `upstream` instead of a
  date, because upstream's release date isn't recorded in the code). `maintenance/tests/test_maint_release_hygiene.py`
  fails if the newest heading is not the current version, or if the three version places disagree.
- Each entry says what changed, why, how it was verified, and anything a user must do.
- Entries are tagged **Security**, **Fix**, **Test**, **Docs**, **Tooling**, **Dependencies** or **CI**.

Versions continue upstream's 0.10.x line as plain increments: `updates.version_key` compares only the first three
numbers, so a suffix such as `-fork.1` would be ignored.

## [0.12.23] - 2026-12-30

**Docs.** The maintenance plan and README catch up with what the fork already does.

- `maintenance/MAINTENANCE_PLAN.md` still described itself as status as of 0.12.9 and listed two gaps that later releases closed: multi-function sources exported as assembly (fixed for exports in 0.12.10 and for batches/old matches in 0.12.20) and the shiftable layout never tried on a real game (goose64 in 0.12.7). Its release status also still said the release workflow had never run on GitHub. The status heading, next steps, Phase 3 and Phase 4 notes now reflect those releases and point at `maintenance/README.md` for the release order.
- `README.md` said the Windows installer sets up Function_2_C_Decompiler's WSL distribution, contradicting its own install section (the upstream Windows installer is switched off in this fork; on Windows, follow the Linux steps inside WSL 2). Its experimental shiftable-export note also said it was verified on the demo ROM only; it now names goose64 as the second verified game and lists what is still untested (overlays, compression, a global pointer, pointers into data or bss, other boot chips).
- Verified: documentation-only change; full suite, compileall, lint and `bump_version.py --check` pass. Nothing for users to do.

## [0.12.22] - 2026-12-30

**Fix, Test.** A compile or file edit now refuses when something else changed the source file before or during the build, instead of recording/committing the other change or overwriting it.

- **The problem.** `_attempt`, `_edit_source` and `_edit_shared` wrote the new text to the file and went straight into building, with no check that the file still held what was written. An editor saving its own copy while a build ran meant the old/new code was judged while the editor's file was committed under the agent's result, and a later undo could overwrite the editor's work. A file changed between reading and writing could also be silently overwritten.
- **The fix.** `app/forkhelpers.py` gains `_as_written` (the exact bytes `Path.write_text` produces), `_holds` (byte comparison), `_reads` (pre-write text/existence check) and `_overwritten` (touch the file so the next build sees it, and return a `NetworkError` refusal that leaves the file alone). `ForkEngine._attempt` now checks the file before writing, after the build, after diffing and after a linked-game verify; on a mismatch it leaves the file as it is, rebuilds the unit, records nothing and commits nothing. `_edit_source` checks before writing and after every unit build/diff/verify, rebuilding all units and refusing without undo/commit/score updates; `_edit_shared` does the same before writing and after `_build_all`, verify, report and before re-writing after a lost-match check.
- **Tests:** `maintenance/tests/test_maint_write_verification.py` (7 cases) covers the byte/line-ending/read/refusal helpers, `_attempt` with a mid-build overwrite and a pre-write overwrite, `_edit_source` with a mid-build and baseline overwrite, and `_edit_shared` with a mid-build and baseline overwrite. The regression cases failed before the checks (the old code either overwrote the external change or recorded/committed it).
- Verified: new and existing fork tests pass; compileall clean; full suite: 879 passed, 171 skipped, 0 failed; `bump_version.py --check` ok.
- Nothing for users to do; if refused, re-read the file and resend the edit.

## [0.12.21] - 2026-12-30

**Fix, Test.** Exporting a ROM now moves stale splat data boundaries past functions extended by delay-slot recovery, so matched C objects no longer collide with data in the generated link.

- **The problem.** Import can rescue a trailing branch delay slot for the last function before a data block (`rom/split.py:_complete_delay_slot`) without updating the boundaries splat recorded in `splat.yaml`. Once that function is matched in C and exported, its object is longer than splat's code chunk and `ld` fails with "cannot move location counter backwards". Also, named symbols strictly inside a function were written to `symbol_addrs.txt`, where splat could emit an inner label that hid the symbol from the linker once the function exported as C. Finally, rewriting `target_path` assumed a literal `target_path:` line already existed.
- **The fix.** `rom/export.py` adds a `_SpanIndex` lookup and `_align_splat_boundaries`: before running splat split on export, it reads the copied `splat.yaml` and advances non-code boundaries past overlapping project function ROM spans (top-level segments after code and code subsegments strictly, non-code subsegments after code inclusively), shifts dict `vram` by the same delta, refuses extensions that would cross an explicit `bss`/`sbss` VRAM start, drops boundaries that reach the next limit or the image end, and writes the YAML back only when something changed. Matching by ROM offset keeps overlays that share VRAM correct. `_symbol_lines` now omits named symbols strictly inside a function's VRAM range, and `_target_path_yaml` falls back to loading the YAML and setting `options.target_path` when there is no line to rewrite.
- **Tests:** `maintenance/tests/test_maint_export_boundaries.py` (10 cases) covers list and dict top-level boundaries, overlays sharing VRAM, dict VRAM shifts, the `.bss` VRAM cap, dropping boundaries at the next boundary and image end, strict code-subsegment vs inclusive non-code-subsegment advancement, subsegment dropping and VRAM shifts, overlapping spans and exact-boundary no-ops, symbol filtering at function boundaries and zero-sized functions, and the `target_path` fallback.
- Verified: new tests pass; compileall clean; full suite: 872 passed, 171 skipped, 0 failed; `bump_version.py --check` ok.
- Nothing for users to do; existing imported projects get corrected on their next export.

## [0.12.20] - 2026-12-30

**Fix, Test.** A batch of ROM functions judged together no longer saves every function in each one's source, and exports trim old multi-function matches safely.

- **The problem.** `attempt_many` passed the whole batch source to each `attempt()` for ROM projects (only fork projects stripped the other definitions), so a matched function stored neighboring functions in its `matched_source`. Exporting then wrote all of them into one per-function file, overlapping the next function's slot and breaking the generated link. `csource.without` did not exist, and exports did not detect or trim old multi-function matches.
- **The fix.** `forks/csource.py` gains `without(text, names)`: it removes file-scope definitions of the named functions together with comments directly attached above them, stopping at blank lines, pragmas, and reccmp markers (`// FUNCTION:`, `// GLOBAL:`, ...), and leaving non-file-scope lookalikes alone. `attempt_many` uses it for ROM batches (forks keep `one_definition`), and the claim notice says the other definitions are removed. `rom/export.py` factors `_strip_extra_functions`: detects extra symbols with `elfobj.list_functions`, trims with `csource.without`, recompiles, and keeps the trimmed source when it compiles; `export_rom` and `export_gba` now use it, write the trimmed source, and fall back to assembly with `"defines other functions too"` if extras remain. The existing `only_function` helper stays for compatibility.
- **Tests:** `maintenance/tests/test_maint_strip_extra_defs.py` (8 cases; the batch-stripping and export-trimming cases failed before the fix) covers comment attachment, marker/pragma boundaries, missing names and call lookalikes, namespaces and C++ methods, ROM `attempt_many` stripping, the export trimming helper on success/failure/remaining extras, and GBA `_check_c` returning the trimmed source.
- Verified: new tests and existing csource tests pass; compileall clean; full suite: 862 passed, 171 skipped, 0 failed; `bump_version.py --check` ok.
- Nothing for users to do.

## [0.12.19] - 2026-12-21

**Fix, Test.** Splitting a function clears the head's stale best attempt, and a split half that is only alignment padding is set aside instead of staying open.

- **The problem.** `split_function` changed the head's size and bytes and cleared its seed and score, but kept `best_source`/`best_agent_id`: the trimmed head still advertised the pre-split function's C as its best attempt. Also, cutting a merged function so that one half was pure padding (leading MIPS nops, or GBA Thumb/ARM nops or zero fill) left that sliver in the open pool, with any claim on it intact, so agents could claim a lone nop; the reply still told them to continue with the dead head.
- **The fix.** Both the MIPS/ROM and GBA split paths now reset `best_source` and `best_agent_id` alongside seed/score. New `rom.split.is_padding()` (whole MIPS nop words) and `rom.split.ends_in_delay_branch()` (do not retire a tail whose first word is the head's delay slot), plus `rom.gba.is_padding(code, thumb)` (zero fill, ARM `mov r0,r0`, or Thumb nops, using the function's stored mode rather than guessing from bytes). A pure-padding head or tail gets status `asm` with `meta.asm_code = "alignment padding (all nops)"`; a retired head's claim is deleted, and the split reply points at the remaining half (or says there is nothing left).
- **Tests:** `maintenance/tests/test_maint_split_padding.py` (7 cases; the reset and retirement cases failed before the fix) covers stale best clearing, padding head/tail and both-halves retirement, claim release, the delay-slot guard, GBA Thumb and ARM padding, and the padding readers.
- Verified: new tests pass, `tests/test_app_engine.py` and `tests/test_handwritten.py` pass, ruff clean on the changed files, `bump_version.py --check` ok.
- Nothing for users to do.

## [0.12.18] - 2026-12-21

**Fix, Test.** Every diff now summarizes what still differs once register allocation, stack-slot offsets and instruction order are set aside, so real differences hidden past the 60-row cut are called out.

- **The problem.** A near miss can show dozens of rows that differ only in register choice or scheduling. Those rows can fill the cut before a genuinely missing or wrong instruction appears, and a diff made entirely of register/order changes left the agent trying to add code where a different source-level arrangement was needed.
- **The fix.** `scoring.py` gains `shape`, `residue` and `residue_line`, and `render_rows` adds the summary line under the counts. It canonicalizes instruction text (registers/symbols/stack displacements/branch targets, including x86 prefixes, ARM shifts/extends and branch-vs-mask mnemonics), compares target-only and yours-only instructions as multisets, and reports the instructions that remain, or says the instructions match apart from registers, slots and order. Padding (`nop`, `int3`, `lea reg, [reg]`) is ignored. This affects diff text only, not scoring or matching. `scoring.py` changed only in its diff-rendering helpers.
- **Tests:** `maintenance/tests/test_maint_residue.py` (23 cases; all failed before the fix) checks the hidden-difference summary, the register/order-only message, frame-size differences, symbol/style normalization, and capstone-derived instruction pairs for x86, ARM, ARM64, MIPS and PowerPC.
- Verified: new tests pass, existing agent/scoring tests pass, ruff clean on the changed files, `bump_version.py --check` ok.
- Nothing for users to do.

## [0.12.17] - 2026-12-21

**Feature, Fix, Test.** `last_diff(function)` shows every differing row of an agent's last compile without compiling again, and a cut diff now points to it.

- **The problem.** `compile_and_diff` renders at most 60 rows; on long functions every result ended with `(N more rows not shown: fix these first)`, and the only way to see the rest was to send the same source through another compile. The rows were already available when the diff was rendered; they were just thrown away.
- **The fix.** `Network.keep_diff()` remembers the last compile's diff rows and legend per agent and function (memory only; nothing is recorded in the database), both in `Network.attempt()` for ROM projects and `ForkEngine._attempt()` for forks. New `Network.last_diff()` renders the full diff (no run folding, no row cut) and raises `NetworkError` pointing to `compile_and_diff` when the agent has not compiled that function yet; another agent's compile is not visible. `render_rows()` gains `more_hint` (default on) so a cut diff says `last_diff(function) shows every row of this compile without compiling again`. The `last_diff` tool is registered in the MCP server and tool list for ROM and fork projects. `scoring.py` changed only in this rendering text/parameter.
- **Tests:** `maintenance/tests/test_maint_last_diff.py` (5 cases; all failed before the fix) checks the cut-line hint and opt-out, full output and no attempts recorded, per-agent isolation, bad/clamped context, tool registration and the handler, plus integration through a synthetic ROM `attempt()` and a fake fork `_attempt()`.
- Verified: new tests pass, targeted network/fork/objdiff tests pass, ruff clean on the changed files, `bump_version.py --check` ok.
- Nothing for users to do.

## [0.12.16] - 2026-12-21

**Fix, Test.** Compiler-generated internal symbols (Visual C++ exception handling, static-local helpers and jump-table labels) are no longer reported as renames to agents.

- **The problem.** `objdiff._GENERATED` recognized only upstream's literal/pool names (`@123`, `$LC0`, `_$E1`, `...`, `@stringBase0`, `.L*`). Visual C++ also generates names tied to a function: exception handlers and tables (`__ehhandler$...`, `__unwindfunclet$...`, `__ehfuncinfo$...`, `__catch$...`, `__tryblocktable$...`, `__unwindtable$...`), plus jump-table and EH labels (`$L278`, `$T12`, `$LN4`, `$L0040101B`). A diff with a relocation to one of those against the original's own stub name told the agent to rename a handler it cannot control.
- **The fix.** Extend `_GENERATED` to cover `$[LT]\d+`, `$LN\d+`, `$L[0-9A-F]{8,16}` and the `__(ehhandler|unwindfunclet|ehfuncinfo|catch|tryblocktable|unwindtable)$...` family. Real renames next to them are still reported.
- **Tests:** `maintenance/tests/test_maint_objdiff_generated.py` (14 cases failed before the fix) checks every generated name, ensures ordinary symbols are not mistaken for generated ones, and exercises `diff()` with synthetic objdiff output for generated-only and mixed rename lists.
- Verified: new tests pass, `test_maint_objdiff.py` still passes, ruff clean on the changed files, `bump_version.py --check` ok.
- Nothing for users to do.

## [0.12.15] - 2026-12-21

**Fix, Test.** Shell-style globs such as `src/**.cpp` work in `search_code` instead of raising pathlib's `ValueError`.

- **The problem.** Agents write `**` next to a name or extension (`src/**.cpp`, `**.h`, `src**/x.h`), but pathlib only accepts `**` as a whole path component. `ForkEngine.search()` passed the pattern straight to `Path.glob()`, which raised `ValueError: Invalid pattern: '**' can only be an entire path component` and the tool failed. A leading `/` also made the path absolute, so it never matched project files.
- **The fix.** New `_path_glob()` strips whitespace and a leading `/` and rewrites each `**` touching a name or extension into whole path components (`src/**.cpp` -> `src/**/*.cpp`, `src**/x.h` -> `src*/**/x.h`). If pathlib still rejects a pattern, `search()` raises `NetworkError` with the pattern and valid examples (`src/**/*.cpp`, `include/*.h`).
- **Tests:** `maintenance/tests/test_maint_search_glob.py` (9 cases; failed before the fix) checks the normalization cases, searching nested files with `src/**.cpp`, `**.h` and `/src/**.cpp`, scope exclusion, and the wrapped bad-glob error.
- Verified: new tests pass, ruff clean on the changed files, `bump_version.py --check` ok.
- Nothing for users to do.

## [0.12.14] - 2026-12-21

**Fix, Test.** A call followed by a block inside another function is no longer taken for the called function's definition.

- **The problem.** `forks/csource.py` `find()` accepted any call followed by a block as a definition if the line didn't start with `if`, `else`, `return` or `#`. Calls such as `} else if (f(x) == 0) {` or `while (f(x) != 0) {` inside a function body passed every check, so `split_file` cut overlapping spans and `compile_and_diff` spliced a try into the call site. The real `f` later in the file was never reached.
- **The fix.** `find()` now prefers a candidate at file scope (including inside `namespace` or `extern "C"` blocks, whose braces don't hide definitions) via a new `at_file_scope()`/`_scope_index()`. The index scans braces, semicolons, comments and strings once per text and is cached (`lru_cache(maxsize=4)`), so repeated lookups in a large file don't rescan it. When no candidate is at file scope, the first candidate stays the answer, preserving C++ methods defined inside their class body.
- **Tests:** `maintenance/tests/test_maint_csource_scope.py` (9 cases; 7 failed before the fix) covers `else if` and `while` call lookalikes, `get()`/`replace()`, in-class and out-of-class C++ methods, namespaces and `extern "C"`, comment/string braces, K&R definitions, asm stubs, and repeated lookups across a 2400-function file.
- Verified: new tests pass, existing `test_forks.py::test_csource_finds_definitions_and_stubs` passes, ruff clean on the changed files, `bump_version.py --check` ok.
- Nothing for users to do.

## [0.12.13] - 2026-12-21

**Fix, Test.** A fork match that is lost gets its measured score back, logs why it reopened, and a compile whose object lacks the function says `NOT IN YOUR BUILD`.

- **The problem.** A matched function stores `best_score=0` (identical). When a later measurement found it no longer matching, `sync()` carried `0` into the reopened row (`min(score, old best)`), and `_apply_scores()` set the status to `open` without changing the score. The queue and briefs then kept calling the function matched, and agents released it untouched. Reopens also left no trail, and a compile whose unit built without defining the function showed an empty `0.0%` diff.
- **The fix.** A matched function that is no longer matched now stores the measured score (`None` when the function isn't in the object), or `scaled(pct, n_insns)`, and a leftover `best_score=0` on an open function is mended at the next measurement. Every reopen records a `reopen` event with the measure (`full report`, `unit diff before a compile`, `unit diff after a compile of F`, `unit diff after an edit of src/x.c`) and the reason (`52.70%`, `isn't in the build's object`, or `held` when the constants differ). A compile whose object has no definition for the function prepends `NOT IN YOUR BUILD: <unit> compiled, but its object doesn't define <symbol>, so there is nothing to compare yet.` (the symbol, not a row name made unique with a quote) to the result.
- **Tests:** `maintenance/tests/test_maint_fork_reopen.py` (6 cases with a real store and synthetic project/diff; all failed before the fix) covers direct `_apply_scores` reopens and legacy `0` mending, `sync()` reopens including a broken unit, the `NOT IN YOUR BUILD` note naming the symbol, and the symbol-vs-row name case.
- Verified: new tests pass, `tests/test_fork_judge.py` passes, ruff clean on the changed files, `bump_version.py --check` ok.
- Nothing for users to do.

## [0.12.12] - 2026-12-21

**Fix, Test.** The fork judge no longer calls an extern reference or an empty comparison a 100% match.

- **The problem.** `forks/objdiff.py` took the first symbol with the function's name on each side, and objdiff lists undefined symbols (a function the object only calls) under the same name and kind, with no size or code. The target's instructions then had nothing to pair with, so they carried no diff markers and the fallback percentage read 100%: an unwritten function looked matched, while the unit-wide scores correctly said it was not built. The fallback also accepted an empty comparison (`[]` vs `[]`) and unpaired instructions (more target rows than base rows) as perfect, and `built` counted undefined symbols.
- **The fix.** `_sym` now skips a function symbol with no size and no instructions, and `diff()` treats a base symbol that is not a function or has no instructions as not built (`match_percent=None`), so its rows are target-only and no score is invented. The inferred 100% now requires both instruction lists to be non-empty, equal in length and every row unmarked; `built` and `unit_scores` only count functions with instructions; the literals check only runs for a named function.
- **Tests:** `maintenance/tests/test_maint_objdiff.py` (16 cases with synthetic objdiff JSON; 9 failed before the fix) covers extern references, object symbols, empty base functions, a definition after an undefined copy, unit scores, explicit percentages, empty and unpaired comparisons.
- Verified: new tests pass, `tests/test_fork_judge.py` passes, ruff clean on the changed files, `bump_version.py --check` ok.
- Nothing for users to do.

## [0.12.11] - 2026-12-21

**Fix, Test.** The nightly's two flaky `decomp run` failures are explained and fixed: a watcher `build()` left running could drive a later test's fake clock.

- **The problem.** The 2026-12-21 nightly (run 50780231326, the same commit that passed the five nights before it) failed `toolchains` on two tests in `test_maint_runs_app.py`, with outputs that cannot be produced by the code under test: `Running game until 40% (0 of 0 functions) ... nothing to do` (a project the fixture had just filled with 10 open functions) and `the target was already reached: 8 of 8 matched, so nothing to start` where 8 were open and none matched. Both come from the same race.
- **The race.** Every app a test builds starts a daemon thread that checks for updates (`watch_updates`, sleeping 20 s and then looping forever); `stop_everything` stopped the run controller, the rooms and the automatic backups, but never this thread, so each of the route tests' `build()` calls leaked one. The `cmd` fixture replaces `time.sleep` **module-wide** with a stand-in that drives `decomp run`'s progress — and matches a function in the test's own database each tick. A leaked watcher whose 20 s sleep ended inside one of the command tests called that stand-in from its own thread and spun: with `DECOMP_UPDATES=off` (set by `tests/conftest.py`) its loop is checking → sleep(300) → instant, so it matched functions at full CPU speed — all 10 before the first test's run started (its run then saw `0 of 0`), and the 8 still-open ones between a `start` and the `--resume` that followed it (the resume then said the target was already reached). Rare by construction: the watcher's wake must land inside a few-millisecond test window, which is why five earlier nightlies and every local run were green.
- **The fix.** `watch_updates` waits on a stoppable event instead of `time.sleep` (so it can never be driven by a replaced clock), and `stop_everything` sets that event and joins the thread. The `cmd` fixture's clock also now answers only the thread that owns the run; any other thread's sleep is real.
- **Tests:** `test_the_update_watcher_does_not_outlive_the_app` (the watcher is gone once `on_stop` returns — fails before the fix) and `test_a_background_thread_sleeping_cannot_drive_a_run_it_does_not_own` (a sleeping background thread moves nothing in the run's database — fails before the fix).
- Verified: the file's 21 tests pass, the corrected watcher test fails before the fix and passes after, the wheel builds and checks clean (128 files), and the full suite on this machine: 867 passed, 58 skipped, 0 failed; `compileall` and the lint clean; `bump_version.py --check` ok.
- Nothing for users to do.

## [0.12.10] - 2026-12-15

- **An export now writes C for a matched function whose source defined other functions too.** In 0.12.8 such a function was kept as assembly, so the first real `decomp run` (7 matched) exported 0 of 96 functions in C. `export_rom` now drops the other definitions from that function's file (`only_function` in `rom/export.py`: it keeps prototypes, types, data and preprocessor lines, and counts braces outside comments and strings), recompiles, and links it as for every function. If the cut source doesn't compile, still defines other functions, or no longer matches byte for byte, the function stays assembly with the reason listed.
- Verified: `test_maint_export_multi.py` (the 0.12.8 source with two functions now exports `func_800006A8` as C alone and the tree rebuilds `identical` with 1 function in C; it fails on 0.12.9), and a unit test of `only_function` that found and fixed a wrong name for a function-pointer parameter. Full suite run before tagging.
- Nothing for you to do.

## [0.12.9] - 2026-12-14

**Refactor, no behavior change.** The fork engine's helpers that need nothing from the engine moved out of `forkengine.py` (2,398 lines) into `forkhelpers.py` (269): the tree lock (`_TreeLock`), the objdiff scoring functions, and the text and source readers (`_strip_comments`, `_headers_defining`, `_type_blocks`, `_with_includes`, `_renamed_note` and the rest, with the regular expressions they use). They were cut and pasted, not edited; `forkengine.py` imports every one of them under its old name, so nothing that imports them changes. The first of the refactors the plan listed (it said: only with the tests green first, and they were).

- **Not done:** the class `ForkEngine` itself (about 1,870 lines) and `engine.py` (1,762) are untouched; splitting them means moving methods that share state, which is a bigger step than this one.
- **Verified:** the full suite before and after the move gives the same result, 864 passed, 58 skipped, 0 failed; ruff (CI's selection plus `F401,F811,F821` on the two files) is clean.
- Nothing for users to do.

## [0.12.8] - 2026-12-14

**Fix, and the first `decomp run` with a real agent.** An export no longer breaks when a function's matched source defines more than one function.

- **The run.** `decomp run demo-quest-64 --agent claude --count 1 --until 5% --until-budget 3` (Claude Code 2.1.347, on the demo ROM, in a scratch home on its own port): it stopped at the target with **7 of 95 functions matched, $0.14 spent**, and the matched count in the database agrees. This is the check the plan listed as not done since 0.10.52. One run on a small ROM: it shows the loop works end to end, not how well it does on anything else.
- **What it found.** The agent had put several functions in each file it submitted (four in `func_800006A8.c`). The export wrote that whole source for every function it matched, so the function's object held four functions, did not fit its slot, and `build.py` stopped with "cannot move location counter backwards". The export now compiles the matched source, and if it defines any function besides the one it is for, keeps that function as assembly and lists the reason in the export's fallback list and docs. The ROM then rebuilds identical.
- **What it costs.** The C is not exported for those functions: after the fix the agent's run exports **0 of 96 in C** (7 matched, all in the database and judged exact; none in the tree as C). Exporting a multi-function source once, and placing each of its functions, is not done.
- **Tests:** `test_maint_export_multi.py` fails on 0.12.7 and passes now.
- Verified: the full suite with the free toolchains installed: 864 passed, 58 skipped, 0 failed; the run's project exports and `build.py` says `identical`.
- Nothing for users to do.

## [0.12.7] - 2026-12-14

**Fix, experimental N64 shifting.** The shifting layout now works on a real game: goose64 (831 functions) rebuilds identical in it, and growing a function by 16 bytes gives a ROM that the independent checker fully explains. 0.12.6 left this open ("`--layout` is blocked").

- **The audit no longer counts the constant 0x80000000 as an address.** `lui $reg, 0x8000` is an address only when its low half is added (`addiu`, `ori`, a load or store with a non-zero immediate, before the register is overwritten). libultra's cache-initialisation loops use it as a plain value (`addu`, `or`, `sltu`, `cache` at offset 0). Those are reported on their own line (`base_constants`, 5 on goose64) and no longer block. Any other top half is pinned as before.
- **Branches into another function are a blocker, and `shift-prep` fixes them.** Where splat cut one routine in two, a branch goes to a `.L` label that the other function defines. The fixed layout gives such labels absolute addresses; the shifting layout did not, so `--layout` was accepted and the build then failed at link time with undefined references. The audit now counts them (`cross_function_branches`) and refuses the layout; `shift-prep --apply` gives the target a global `jtgt_` label and rewrites the branch. It now rewrites the words before inserting labels, because both can be in one file.
- **The test checker learned local labels.** `check_moved_rom` could not resolve `%hi/%lo(.L...)` (a local label has no ELF symbol); it now takes the label's original address plus how far its function moved. Without that the checker reported two correct words as wrong, which was the checker's gap, not the build's.
- **goose64, by hand:** export, `shift-prep --apply` (140 labels, 290 words), rebuild: identical; `--layout`, rebuild: identical; 4 nops added to a function in the middle: ROM 1,052,696 bytes against 1,052,680, header checksums recomputed, checker: **0 unexplained** words. The ROM is not in the repository, so this is not in CI.
- **Still not verified:** a game with overlays, compression, a global pointer, pointers into data or bss (goose64 has none of the ones that block), and anything but the CIC-6102 family. The README keeps saying experimental.
- **Tests:** `test_maint_shift_audit_base.py` (6), `test_maint_shift_cross_branch.py` (3); each fails on 0.12.6.
- Verified: the full suite on this machine with the free toolchains installed: 863 passed, 58 skipped, 0 failed.
- Nothing for users to do. A tree prepared before 0.12.7 that has cross-function branches needs `shift-prep --apply` run again.

## [0.12.6] - 2026-12-14

**Fix.** A real game's export now rebuilds the ROM byte for byte: goose64 (an open-source libultra homebrew game, 1 MiB, 831 functions) failed at three places the demo ROM never reaches. Found by importing a ROM that is not the demo, which the plan listed as never done.

- **An empty internal name broke `asm/header.s`.** splat writes the header's text fields as raw bytes into `.ascii "..."`; a ROM whose name is all zero bytes (or has bytes above 0x7E) gave the assembler a line it refused ("unrecognized opcode"), so the export failed its own rebuild check. They are now escaped as octal (the same bytes). `escape_header_strings` in `rom/export.py`.
- **A segment named with digits only broke the linker script.** splat names a raw segment after its ROM offset; `0x46880` has no hex letter, so `46880_ROM_START = ...` is a syntax error in ld. The segment symbols are now written quoted (both layouts), which ld accepts and which keeps the exact names.
- **Two kinds of undefined reference at link time.** A branch to a `.L` label that another function defines (splat cut one routine in two) pointed at a label local to the other function's object: `build.py` now gives those labels their addresses in the linker script, as it already did for jump-table labels. A `j`/`jal` to an automatically named address that splat's auto list missed (here `func_84001064`, from data read as code) is now defined from the address its name spells (`unlisted_targets`).
- **Tests:** `test_maint_export_header.py` (2) and `test_maint_export_linker.py` (3); each fails on 0.12.5 and passes now. The goose64 ROM itself is not in the repository, so the end-to-end check is by hand: import, export, `build.py` says `identical: ... (0 of 831 functions in C)`.
- **Shift tools on a real game, first results (goose64):** `shift-audit` runs and finds 285 jump-table entries (181 with no label at the target), 135 labels are inserted by `shift-prep --apply`, and the tree **still rebuilds identical**. `--layout` is then refused, correctly by its rules, because the audit counts 5 `lui $reg, 0x8000` as pinned addresses. They are the KSEG0 base constant in libultra boot routines, not addresses in the program, so this is a false positive of the audit (it does not follow how the register is used); not changed here. So the shifting layout itself is still **not** verified on a real game.
- **Not supported, found the same way:** libdragon homebrew (Pong64) is refused at import with "splat found no functions": its 0x1000 stub copies the program somewhere else.
- Verified: the full suite on this machine with the free toolchains installed 854 passed, 58 skipped, 0 failed.
- Nothing for users to do. Exports made before 0.12.6 of a game that hit these cases failed with an error; re-export.

## [0.12.5] - 2026-12-14

**Docs.** `MAINTENANCE_PLAN.md`'s status table said CI was "written, not yet run on GitHub" and that two jobs were `continue-on-error`; both stopped being true in 0.12.1 and 0.12.2. The row and the "next steps" now match this changelog. Verified: `maintenance/tests` pass (release hygiene included). Nothing for users to do.

## [0.12.4] - 2026-12-14

**Fix.** `decomp shift-prep TREE --layout --apply` no longer drops `--layout` without saying so.

- **The problem.** The command tested `--layout and not --apply`, so with both flags it fell through to the plain apply: it rewrote the jump tables, printed "The layout has not changed", and never switched the build to the shifting layout. Found in review of the 0.12.0 shift tools. The two are separate steps (the layout is refused until the references are ready, which `--apply` does), so the command now refuses the combination with exit code 2, says which step to run first, and changes nothing.
- **Tests:** `maintenance/tests/test_maint_shift_prep_flags.py` fails on 0.12.3 and passes now.
- **Also checked in this review, no change needed:** the full suite with the free toolchains installed (`gcc-2.7.2-kmc`, `gcc-2.7.2-psx`, `binutils-mips`, `m2c`, `objdiff-cli`, `luvdis`, zlib source): **845 passed, 61 skipped, 0 failed** (the skips need proprietary compilers, PowerShell, Chromium or a wheel build). The 2026-12-14 nightly CI is green. Pong64 (a libdragon homebrew ROM, 512 KiB) was imported as a ROM that is not the demo: it is refused with "splat found no functions", which is accurate, because libdragon's 0x1000 stub copies the program to another address and the code finder does not follow that. Not a crash; libdragon ROMs are not supported.
- Verified: the shift tests pass (31).
- Nothing for users to do.

## [0.12.3] - 2026-11-21

**Fix, CI.** The nightly toolchains job no longer fails when zlib.net serves a damaged archive for longer than a minute.

- **The problem.** The 2026-11-18 nightly (run 44295931338, same commit as the green runs before and after it) failed in `toolchains`: `projects/zlib-n64/prepare.py` retried the zlib 1.1.4 download three times over ~30 s and every attempt got a checksum mismatch. The pin did its job and refused the archive, but the job had no other source to try.
- **prepare.py now tries every pinned source, with backoff.** It still refuses any bytes whose sha256 does not match that source's pin. The canonical source remains zlib.net's fossil; the fallback is the `v1.1.4` tag archive from `madler/zlib` (the official repository), pinned to its own sha256. Both archives contain identical `.c`/`.h`/`README` files (39 files, byte-identical). Each source gets 4 attempts with 10/20/30 s backoff.
- **Tests:** `maintenance/tests/test_maint_zlib_prepare.py` covers fallback to a second pinned source, refusing when no source matches, and retry/backoff on a flaky source (no network).
- Verified: the new tests pass (3), `compileall` clean, ruff clean, `bump_version.py --check` ok. The full checks job's commands pass on this machine as they did for 0.12.2.
- Nothing for users to do.

## [0.12.2] - 2026-11-17

**Fix, CI.** The sandbox and toolchain-urls jobs now fail the build when they break, and the switched-off Windows installers no longer carry upstream's code.

- **The safety shields came off.** `sandbox` and `toolchain-urls` kept `continue-on-error: true` until they had run once on a GitHub runner. Both have: the sandbox tests passed on the 0.12.1 push (run 44221655576) and the URL check has passed every nightly since 2026-11-10. Their comment blocks said to delete the line when green; it is deleted, so a broken sandbox or a dead compiler link now fails the build like anything else. `test_maint_ci_workflow.py` passes (6).
- **`install.ps1` and `dev.ps1` are now refusals only.** They were upstream's Windows installers with this fork's refusal `throw` on top: everything after the throw was upstream's runnable code, pointing at upstream's repository and website, served from this fork's own URLs. A user who deleted one line would have run it. Both files are now the refusal and the WSL 2 instructions, with no upstream code or URLs behind it; the installer tests (`refuse_before_they_download_anything`, and on CI `really_stop_when_run`) still pass.
- **docker-compose.yml's** `DECOMP_SOURCE: branch:main` comment said "this fork has no published release" — releases exist since 0.11.0. The Docker route stays on the branch on purpose (a test pins it); the comment now says that.
- **Found and fixed while reviewing: no stale references to upstream's repository remain in anything served or run.** The remaining `i12bp8/decomp.wtf` strings are exactly the credit links, metadata and protection patterns the naming and attribution tests require.
- **Local, not the repository:** the machine's own `python3` (a hand-built 3.12 without the `lzma` module) broke test collection with 26 import errors; the suite runs on uv's managed CPython. `junit.xml` (which the documented test command writes) is now gitignored, and the website migration plan was started as a local gitignored file (`WEBSITE_MIGRATION_PLAN.md`).
- Verified: the checks job's commands on this machine: **734 passed, 169 skipped, 0 failed** (bare machine: no period compilers), the wheel builds and checks clean (127 files), and the maintenance tests pass from an unpacked copy with no `.git`: **612 passed, 28 skipped**.
- Nothing for users to do.

## [0.12.1] - 2026-11-17

**Fix, CI.** The sandbox job's tests run again, and the nightly stops failing when zlib.net serves a damaged archive once.

- **The problem.** Two of the nightly run's four jobs were red on 2026-11-17. The `sandbox` job had been failing since its first scheduled run: it still named `tests/test_http.py`, which 0.10.25 deleted with the hosted-network layer, so pytest exited 4 ("file or directory not found") before any test ran, and `continue-on-error` kept the run green while the job never tested the sandbox. The `toolchains` job failed for the first time: at 11:46 UTC, `projects/zlib-n64/prepare.py` downloaded the zlib 1.1.4 archive from zlib.net and its sha256 did not match the pin; the same URL matched it again hours later, so the server had briefly served something else.
- **The sandbox job** now runs `maintenance/tests/test_maint_sandbox.py tests/test_network.py`, the files that exist. The deleted file had no replacement (the server it tested is gone too).
- **prepare.py retries** a checksum mismatch three times with a pause between attempts before it still refuses the archive: the pin is what protects the build, the retry only absorbs a server blip. Verified locally: three attempts against a pin that cannot match end in "checksum mismatch after 3 attempts", and the real download matches and regenerates `units/` byte for byte.
- Verified: the sandbox job's own command on a bare clone: **38 passed**, and `maintenance/tests/test_maint_ci_workflow.py` passes (6).
- Nothing for users to do.

## [0.12.0] - 2026-10-26

**0.12.0 lets N64 code grow (experimental), installs without a clone, and lets installed apps be told about releases.** It collects 0.11.1 to 0.11.6, which are the history below.

**New, experimental: N64 projects whose code can grow.** Everything here is verified on the demo ROM only, and the README says so.
- `decomp shift-audit PROJECT` reads an exported N64 project and reports what is pinned to an absolute address, so that growing code would break it: address loads and calls that are symbols against numbers, jump tables, and what each number points at. It changes nothing.
- `decomp shift-prep PROJECT` makes the jump tables and function pointers symbolic without changing what the project builds (a preview unless you give `--apply`; it writes `shift-prep.json` listing every change). On the demo: 39 labels inserted, 39 table entries rewritten, and the project still rebuilds byte for byte, and C functions still match.
- `decomp shift-prep PROJECT --layout` switches the build to a layout in which code can grow, and recomputes the ROM's header checksums (the 6102 family only; it checks that against the original and writes nothing for a boot chip it cannot verify). An unchanged project still rebuilds the identical ROM; growing the first function by 16 bytes grows the ROM by exactly 16, and an independent check accounts
  for all 8,108 instructions (the 96 functions and the start-up stub) and every data word after the code.
- It refuses, with the reason, a game with a global pointer, symbols pinned inside the program, or C functions that keep their own data. **Not verified: any real game.** The demo has no padding, no pointers into data or bss, no overlays and no compression, so Super Mario 64, GoldenEye and Perfect Dark may well fail; pointers into data and bss are not handled yet. Try it on a copy, and a project you have changed cannot be compared with the original,
  so the build can say what moved but not that it is right.

**New: install without cloning, and updates that follow releases.** `curl -fsSL https://raw.githubusercontent.com/FlyPhantomFly/Function_2_C_Decompiler/main/site/public/install.sh | bash` installs the latest published release, and an app installed that way (or from any release) is told about newer ones and updates itself on request (`decomp update`). Until 0.11.6 the installer refused
without a clone and no app could be told about a release at all. It installs the tag's source archive; it does not check a checksum while installing, and releases are not signed.

**Smaller.** The README's animated demo has the product's name in its title bar, and its caption says it is a scripted simulation from upstream rather than a recording of a real run. Upstream's discontinuation notice is no longer in the README (the credit and links to the original project are); the test that guards the original author's words now only requires
that they are never rewritten.

**Upgrading from 0.11.0:** nothing to do, and no database changes (the schema is still 3).

**Still not verified, so you know what to try first**
- Any real N64 game with the shifting tools (above).
- **`decomp run` with a real agent matching functions.** There was no agent or API key where it was built. Start small: `decomp run PROJECT --agent claude --until 5%`.
- The eval harness against a real provider. PlayStation 2, GBA, DS, GameCube and Windows are unmeasured.
- Releases are not signed: the checksums beside them detect a damaged file, not who made it.

**Checked:** this version, with the CI checks job's own commands and the optional tools hidden as on a bare runner: **733 passed, 170 skipped, 0 failed**, the wheel builds and checks clean, `actionlint` clean. CI has run green on GitHub since 0.11.4, and the Release workflow built and published 0.11.0 on its first run; its files verify against their checksums and install into a clean home.

## [0.11.6] - 2026-10-26

**Fix, Feature.** The update channel is connected to the published release: the installer works without a clone, and installed apps can now be told about a release. Found while deciding whether to cut another one.

- **The problem.** ROMday was published, and nothing could receive it. The updater's `release` channel reads the `VERSION=` line of `site/public/install.sh` on `main`, and that line was still upstream's `0.10.6`, which is never newer than anything installed, so no app could ever be offered ROMday or any later release.
  And the installer piped from curl refused ("this fork has no published release yet"), so a release was a snapshot people had to install by hand. The maintenance notes said not to move `VERSION` "until a release is actually published"; that condition was met an hour after the tag.
- **The installer.** Piped from curl it installs the published release: the tag `v$VERSION` of this fork, the same archive the updater uses, and records the `release` channel so its updates follow releases. `DECOMP_WHEEL=<url>` still wins; run from a checkout it still installs that checkout and follows its branch. `VERSION` is now `0.11.0`.
  README: the Install section had said "it has no release downloads"; it now gives the `curl ... | bash` line and says how each kind of install updates.
- **One guarded step moves `VERSION`** (`maintenance/tools/set_install_version.py X.Y.Z`), and the order is written down (`maintenance/README.md`, "Cutting a release"): tag first, advertise second. Otherwise, in the minutes between a push and the tag, every installed app would be pointed at a download that does not exist yet. It refuses unless the tag exists on GitHub (a real `git ls-remote`;
  if GitHub cannot be asked it refuses rather than guesses), the changelog has an entry for it, it is not lower than the current one (an app never downgrades) and not ahead of the code, and it is a plain version.
- **Tests:** the test that asserted the old refusal now asserts the new behaviour, with the stand-in `curl`, `uv` and `decomp` the installer tests already use: piped, with or without `--source release`, it installs only this fork's tag and fetches nothing else. A permanent invariant: the installer's `VERSION` is at least 0.11.0 (upstream's 0.10.6 cannot come back), not ahead of the code, and has a changelog entry.
  Twelve cases (eight tests, five of them parameterized) for the tool, against a real local bare repository standing in for GitHub. Seven breakages (no tag check, going backwards, ahead of the code, no changelog check, installing `main` instead of the tag, `VERSION` back at 0.10.6, taking the release from upstream's repository) each turn a test red.
- **Run for real, not stubbed:** the installer piped into a clean home with the real `uv` and the real network installed `0.11.0` from the tag (`installing Function_2_C_Decompiler 0.11.0, the published release (v0.11.0)`, exit 0), the app reports 0.11.0 with the `release` channel recorded for this repository, and it has `decomp run` but not the shift tools, which came after ROMday.
- **What this does not do:** install from the published wheel, or verify a checksum while installing (it installs the tag's source archive, trusting GitHub's HTTPS); signing, which the owner has left as it is; or touch `install.ps1`, which is switched off and keeps 0.10.6. The updater is unchanged: it was already correct, it was being told the wrong version.
- Verified: the CI checks job's own commands with the optional tools hidden, as on a bare runner: **733 passed, 170 skipped, 0 failed**, `compileall` and the lint clean, the wheel builds and checks clean (127 files), `actionlint` clean on both workflows.
- Nothing for users to do. For the owner: after tagging a release, run the step in `maintenance/README.md` that advertises it.

## [0.11.5] - 2026-10-25

**Fix, Docs.** The animation's caption now says what the animation is, and the test that required the original author's notice no longer does: the owner removed it, and the test was failing CI.

- **The caption.** It read "The simulation from upstream decomp.wtf, on the demo ROM that ships with the app". The second half was wrong: the animation's title says Demo Quest 64, but the code it shows is zlib's, so it is not that ROM's functions. It now reads "A scripted simulation from upstream decomp.wtf: an illustration of the interface, not a recording of a real run", and the image's alt text begins "An illustration of ..." so that a screen reader is not told it is a real run either.
- **The owner removed upstream's notice from the README** (two edits made on github.com): the "This project is discontinued" section and the sentence that introduced it. It announced that the original project was archived, which no longer describes this repository. The credit and links to the original project, the fork notice and the README's own usage section ("Use games you own, ...") are untouched. **That turned CI red:**
  `test_the_original_authors_notice_is_exactly_as_he_wrote_it` required the notice to be present. It is now `test_the_original_authors_notice_is_either_gone_or_exactly_as_he_wrote_it`: what it protects is that his words are never rewritten to mean something about this fork, so if any of the notice is in the README it must be all there, as he wrote it. `ARCHITECTURE.md` says the notice was removed.
  To put it back, revert those two commits (`git revert` them; the text is also in upstream's repository).
- **Decisions the owner gave, recorded:** private vulnerability reporting is enabled; **release signing is left as it is** (checksums only; the updater verifies nothing); **the shiftable export stays as it is**, experimental and verified on the demo ROM only, which the README says.
- **How changes arrive from now on.** The GitHub repository is the source of truth. Changes are made on a clone of it and delivered as a patch to apply on top (`git am`), not as a new zip of everything; the old `maintenance/patches` series and its zips described the history before the repository existed.
- Verified: the CI checks job's own commands, run on a clone of the live repository with the optional tools hidden as on a bare runner: **719 passed, 170 skipped, 0 failed**, `compileall` and the lint clean, and the wheel builds and checks clean (127 files). The test that was red on the owner's push (`test_the_original_authors_notice_...`) passes, and so do the tests that read the README (naming, links, banner, release hygiene).
- Nothing for users to do.

## [0.11.4] - 2026-10-24

**Fix, Docs.** The N64 checker now covers the start-up stub, the one piece of code it skipped; and the README's animated demo carries the product's name instead of the original's.

- **The start-up stub is checked.** The independent checker behind the shifting layout walked the function list, and the 14-instruction handwritten `entrypoint` (plus its padding, 24 listed instructions) is an assembled piece, not a function, so it was skipped. It is the first code the console runs, and it reads exactly what moves: where the bss starts
  (`main_BSS_START`), its size, and the address of `main`. The checker now walks every file of code, and after growing the first function by 16 bytes it confirms that the stub loads the **new** bss start and the **new** address of `main`, and catches either one left at its old value. If the checker ever stops walking the stub, a test fails (one is
  written for that). It now examines **8,108 instructions** (8,084 in the 96 functions, 24 in the stub). Found by re-reading my own claim in 0.11.3, "all 96 functions", and asking what it left out.
- **The animated demo's title bar is repainted** (`.github/assets/demo.webp`). Its source is a scripted playback on the original project's website, which is not in this repository, so it could not be regenerated, and the old title ("decomp.wtf / Demo Quest 64") was the only place in it that carried the old name. `maintenance/tools/repaint_demo_title.py` renders the new title with Chromium and the app's own font (Geist Mono), after measuring the
  original's size, weight and position against its pixels (11.2 px, weight 500, 65 px from the left; the next-best weight was within 4% of the pixel error, so the choice is close, but at 3x zoom the result is indistinguishable in style), and composites it over each of the 124 frames over the frame's own background, with the app's dark-theme colors. Every frame's duration is kept (12.4 s,
  looping). Outside the title bar the frames changed by 0.6 out of 255 on average (re-encoding noise); the file is 3.2 MB against 2.1 MB because re-encoding a lossy animation costs size. Look at it before you publish: I checked frames 0, 70 and 123.
- **A finding I did not change:** the animation is an illustration of the interface, not a recording of one real run. The title says "Demo Quest 64" but the code on screen is zlib's (`adler32`, `inflate_set_dictionary`), and the figures (for example 57 of 96 functions at the end) belong to the script. The README's alt text describes agents at work; you may want a caption saying it is an illustration. That is your wording to choose, so I left it.
- **Tests:** 4 in `test_maint_demo_animation.py`, two of which run anywhere (the file is not upstream's by hash and keeps its 960 x 498 canvas, 124 frames, 12.4 s and its loop, read from the file's own chunks with no image library) and two that need a browser, Pillow and numpy (running the tool on the committed file changes nothing, which would not be true if the old title were still there; and the tool says what to set when there is no browser).
  Against upstream's original file the two that matter **fail**, as they should; the repainted file passes. Plus the stub tests above (the layout file now has 16 tests).
- **Not done, and why:** pointers into data and bss. The demo has none (its one word that looks like an address and lies outside the program is a constant), so there is no real instance to rebuild and check; code written without one would be unverified code. They need a real game. `maintenance/SHIFTABLE_EXPORT.md` says so.
- Verified: the whole suite with every free tool, the browser and the real-wheel test enabled: **835 passed, 0 failed, 54 skipped (889 items)**; test by test, nothing that passed in upstream's run C or in run R fails, and the 5 new tests are accounted for: three pass and two skip here (the animation's pixel tests need Pillow and numpy, which the project does not depend on; run with them (`uv run --with pillow --with numpy`) all four animation tests pass). **A note on reading these runs:** my first full run of this version used that `--with` form and showed one more skip than any earlier run (`test_builds_find_decomp_wtfs_own_ninja`: that mode puts another `ninja` on the PATH, and the test skips when there is one). It passes run the plain way, so the official run is the plain one, like every run before it. The bare-machine CI commands: 719 passed, 170 skipped, 0 failed, and the wheel builds and checks clean (127 files); `actionlint` on both workflows is clean.
- Nothing for users to do.

## [0.11.3] - 2026-10-24

**Feature.** The N64 shifting layout: **code can grow**, and everything that points at what moved follows. Experimental, and verified on the demo ROM only.

- **How to use it.** `decomp shift-prep --apply` (make the references symbols), then `decomp shift-prep --layout`, which gives the tree the current `build.py` (the old one is kept as `build.py.before-shift`) and marks `build.json`. Then edit and run `python build.py`. A tree you have not changed still says `identical`; one whose code grew says what moved
  (`rebuilt with a shifting layout: ... 2097168 bytes against the original's 2097152; the first difference is at offset ...`) and recomputes the header checksums. The layout command refuses unless the audit says every reference is a symbol, and the build checks that again each time.
- **What the layout does.** Segments follow each other, the code and data inside a segment follow each other in their original order, the bss follows the data, a raw segment after the code follows the code, the segment-end symbols (`main_ROM_END` and the like) are computed by the linker instead of being constants, and zero padding between items is rebuilt as alignment where the original was
  aligned. It **refuses**, with the reason, a game with a global pointer (`_gp`), symbols pinned inside the program, or C functions that keep data at a fixed address; a flowing layout over those would build a wrong ROM without saying so.
- **The header checksums** (`rom/n64crc.py`). Any change in the first megabyte invalidates them, and a real console may refuse the ROM. The boot-chip family is never assumed: it is found by recomputing the **original** ROM's checksums with each known seed and keeping the one that reproduces the stored ones. If none does, nothing is written and the build says so. Only the 6102/7101 family (the demo's) is supported.
- **Verified on the demo** (15 tests in `test_maint_shift_layout.py`, 6 in `test_maint_n64crc.py`): an unchanged tree rebuilds the **identical** ROM in the shifting layout, also with a function written in C; growing the first function by 16 bytes grows the ROM by exactly 16, the checksums are valid, and an independent checker that reads the old ROM, the new ROM, the linker's symbol table and
  the assembly listing accounts for **all 8,084 instructions** of the 96 functions (every call, jump and address load must hold where its symbol now is; every other word must be unchanged) and for every data word after the code. Growing by one instruction moves everything by exactly four bytes. Eight breakages of the generator, the guard, the checksum step and the command each turn a test red.
- **How my own verification failed twice, and what it taught me.** The checker passed on its first run, and **it was vacuous**: its instruction pattern did not allow the indentation of the listing, so it examined zero instructions and reported no problems for any ROM, including a corrupted one. The mutation test I had written for it is what exposed that. Fixed, and the checker now counts what it examined and fails unless that is every instruction.
  Then it had a second hole: it treated "the word did not change" as fine, so a call that should have been relocated but was left at its old value passed. It now computes where every reference should point and compares, changed or not. A third wrong assumption was mine: I expected functions that began on a 16-byte boundary to still do so after growing by one instruction, and 57 did not. The demo's functions are packed back to back with
  no padding at all (31 of 96 start on a boundary by coincidence), so there was nothing to preserve, and the layout was right.
- **What the demo cannot tell you.** It has no padding, so the rule for padding (alignment where the original was aligned, otherwise a count of bytes) is tested only on hand-computed cases and on the original-size rule (a grown function must not swallow what follows it), never on a game that has padding. **A tree changed on purpose cannot be compared with the original**, so the build can say what moved but not that it is right:
  what stands between you and a silently wrong ROM is the refusal above and the tests that an unchanged tree is identical. Nothing here has run on Super Mario 64, GoldenEye or Perfect Dark.
- **Not done:** pointers into data and bss (the audit still blocks on them), C functions with data of their own, the global pointer, other boot chips, overlays, compressed segments and ROM offsets kept in the game (`maintenance/SHIFTABLE_EXPORT.md` lists the limits). `README.md` now says the layout exists and is experimental; it said "coming".
- **A guard test caught a loose end:** `test_every_module_is_reachable_from_the_app_or_is_a_listed_script` failed on the first full run, because `rom/n64crc.py` is imported only by the exported `build.py` (a data file that runs in your project), never by the app. It is now on that test's list with the reason, and the test still checks that a listed module stays unreachable.
- Verified: the whole suite with every free tool, the browser and the real-wheel test enabled: **832 passed, 0 failed, 52 skipped (884 items)**; test by test, nothing that passed in upstream's run C or in run Q fails, and the 21 new tests pass. The bare-machine CI commands: 717 passed, 167 skipped, 0 failed, and the wheel builds and checks clean (127 files); `actionlint` on both workflows is clean.
- Nothing for users to do unless you want to try it on a project of your own: start with a copy.

## [0.11.2] - 2026-10-23

**Feature, Fix.** `decomp shift-prep`: step two of the N64 shiftable export. It makes an exported project's jump tables symbolic, **without changing what it builds**. And the audit's verdict is corrected: it was telling you something the build does not yet deliver.

- **What it does.** For each jump-table entry (a word holding an address in the middle of a function) and each `.word .L<address>` (a local label that the generated linker script defines as an absolute number), it inserts a global label `jtgt_<ADDRESS>` in the function's assembly right before the instruction at that address, and rewrites the word to use it. A word that is the exact start of a function becomes that
  function's name. It **previews unless you give `--apply`**, writes `shift-prep.json` listing every label and word it changed, is safe to run twice (the second run says "Nothing to do"), and never rewrites a word whose label it could not place. It leaves alone, and reports, what it does not handle yet (pointers into data or bss). It does not touch `build.py` or the linker script, and it is not run
  automatically on export: I cannot test it on real games, so it is yours to run.
- **The proof that it changes nothing, on the real demo:** 39 labels inserted and 39 table entries rewritten, and the tree's own `build.py` says `identical: build/game.z64 matches baserom.z64 byte for byte`, before and after. Then two known-correct functions (one touches data) are written in C and matched with the tree's own `build.py check`, and the whole tree rebuilds identical with them in C (`2 of 96 functions in C`). That
  last test is what answers a worry I had: the matcher parses the same assembly this step adds lines to and silently ignores lines it does not know; a silently ignored line is also one nobody would notice failing, so it is tested rather than assumed.
- **Fix: the audit's verdict was misleading.** After `shift-prep` it said "shiftable as exported: every reference this audit can see is a symbol", but the build **still pins every function to its original address**, so code cannot grow. The verdict now separates the two: `references_ready` (what the audit can see) and `shiftable_as_exported`, which is true only when the build's layout is also a shifting one (it is
  never true yet). The text says so: "the references are ready for a shiftable layout ... But the generated build still pins every function to its original address, so code cannot grow yet." `--strict` is about the references only. I noticed this by reading the output after applying it, not from a test, so there are now tests for it.
- **Fix: the audit was too optimistic about `.word .L<address>`.** It counted those as symbols, but the generated linker script pins every such label to a number, so they are as pinned as a raw address. They are now a category of their own and a blocker. The demo has none; exports in the style of Super Mario 64 have many, and `shift-prep` converts them.
- **Tests:** 13 in `test_maint_shift_prep.py` and 3 more in `test_maint_shift_audit.py`, with a shared small tree (`shift_fixture.py`). Six breakages each turn a test red: a word rewritten although its label could not be placed, the label one instruction off (after, not before), a label duplicated, a preview that writes, a function pointer given the wrong name, no manifest.
  While writing them I got an expected count wrong (two labels in the first function, not three); the tool was right and the test was fixed.
- **My own mistake while checking it by hand:** I ran the rebuild with the system `python3`, which cannot import the package, so `build.py` printed "install Function_2_C_Decompiler first" and checked nothing. The tests use the project's interpreter and passed; I redid the demonstration properly. (A tree's `build.py` needs the interpreter that has Function_2_C_Decompiler installed.)
- **Not done:** the layout that lets code flow, with the segment symbols computed by the linker and raw segments following the code; labels for pointers into data and bss; code that uses the global pointer; the checksum step; the growth test. Everything is N64 and demo-class only, and the limits in `maintenance/SHIFTABLE_EXPORT.md` stand.
- Verified: the whole suite with every free tool, the browser and the real-wheel test enabled: **811 passed, 0 failed, 52 skipped (863 items)**; test by test, nothing that passed in upstream's run C or in run P fails, and the 16 new tests pass. The bare-machine CI commands: 703 passed, 160 skipped, 0 failed, and the wheel builds and checks clean (126 files); `actionlint` on both workflows is clean.
- Nothing for users to do.

## [0.11.1] - 2026-10-23

**Feature.** `decomp shift-audit`: the first step of the N64 shiftable export. It reads an exported project and reports what is pinned to an absolute address, so that growing code would break it. It reads only and changes nothing.
New `rom/shiftaudit.py`, one subcommand, and 13 tests. (This version comes after the ROMday release commit: tag `v0.11.0` on the commit titled "0.11.0 ROMday: the first release", not on this one.)

- **What it reports.** In the code: address loads that are `%hi(symbol)` (the linker can move them) against `lui` with a number that looks like a RAM address (it cannot); calls and jumps to a symbol against to a number. In the data: words that are a symbol or label against
  words that are an absolute RAM address, each classified by what it points at (the middle of a function: a jump-table entry; the start of a function; data, named relative to the nearest data label; bss; or nothing in the program, a constant left alone). For a
  jump-table entry it says whether the function's assembly **already has a label at the target**. It ends with a verdict, the blockers, and what it does not look at. `--json` for the whole report, `--strict` to exit 1 if anything would break.
- **On the real demo export it reproduces the hand count and sharpens it:** 138 `%hi` loads, 147 calls and 211 jumps to symbols, no absolute number in the code; 26 words that are symbols; 40 absolute words, of which 39 are jump-table entries and 1 is a constant outside the program.
  **38 of the 39 entries have no label at their target.** My earlier note said "none of them" until the tool disagreed: one target (`0x80003A24`, in `func_8000321C`) is also a branch target and so already has a label. That 38 is the number the next step will be sized by:
  the disassembler never emitted labels for jump-table targets, so the shiftable build has to insert one at each.
- **What it is careful not to flag:** `lui $at, 0x3F80` is the float 1.0 and `0xA430` a hardware register, so only a top half of `0x8000` to `0x807F` counts as an address; numbers inside `/* ... */` listing comments are ignored (they would otherwise be read as code); small data constants are not addresses. A word it cannot classify (an expression such as
  `0x80000484 + 4`) is counted and said so, not guessed at.
- Tests: 13 in `test_maint_shift_audit.py`: synthetic trees with every number worked out by hand beforehand; the odd-assembly case; refusals (a folder that is not an export, a platform other than N64); the report's wording; the command, `--json` and `--strict`; and, where the compilers exist, the real demo export. Seven breakages (floats counted as addresses, comments read as code, a constant counted as a blocker,
  a wrong function boundary, labels always assumed present, a numeric `jal` counted as symbolic, the raw segment after the code not mentioned) each turn a test red. While writing them I found and fixed my own fixture (one function's listing ran past the address where the next begins) and two vacuous assertions (`... or True`).
- **Not done:** everything after step 1 of `maintenance/SHIFTABLE_EXPORT.md`: the layout mode, inserting the labels, the checksum fix (the algorithm is checked against the demo ROM's header but is not in the product), and the growth test. It supports N64 trees only.
- Verified: the whole suite with every free tool, the browser and the real-wheel test enabled: **795 passed, 0 failed, 52 skipped (847 items)**; test by test, nothing that passed in upstream's run C or in run O fails, and the 13 new tests pass. The bare-machine CI commands: 690 passed, 157 skipped, 0 failed, and the wheel builds and checks clean (125 files); `actionlint` on both workflows is clean.
- Nothing for users to do.

## [0.11.0] - 2026-10-23 - ROMday

**ROMday is the first release of Function_2_C_Decompiler**, a maintained fork of [decomp.wtf](https://github.com/i12bp8/decomp.wtf) (MIT, by sam wolfs; the original was discontinued at 0.10.6), maintained by PhantomThreads.
It points your AI agents at a game you own and turns its functions into C that compiles to the exact same bytes. This release collects everything done since the fork: 47 versioned changes (0.10.7 to 0.10.53), each in the history below.

**Safer**
- The updater, the installers, the app's links, the plugin and the generated files point at this repository only; nothing contacts the original project. The Windows installer refuses (Windows is not maintained here).
- Agent-written C is compiled only inside a sandbox (bubblewrap on Linux: `sudo apt install bubblewrap`). Running without one needs an explicit opt-out.
- A match is accepted only when the function itself is identical, not when a short fingerprint of it happens to be. Two real defects the new tests found in the original are fixed (an x86 crash on a relocation, and a hash treated as an identity).
- The hosted-network layer (a coordinator server, signup, donated compute) is removed: 42 files, 4,245 lines.

**Your work is protected**
- The database format is versioned. The first time an old database is opened a copy is kept beside it, with a checksum; a database from a newer version is refused untouched.
- **Daily automatic backups** (3 daily, 2 weekly, 1 monthly), each with a checksum, and a weekly check that the newest one really restores. `decomp backup` and `decomp restore` do the same by hand. They share your disk: copy `~/Decomp/backups/` elsewhere now and then.

**New**
- **`decomp run PROJECT --until 50%`** works until half of the project's starting functions are matched, stops gracefully, and **`--resume`** carries on without redoing or re-paying for anything. `--until-budget USD` is a separate limit. It keeps running if you close the terminal.
- **A provider-aware budget:** give each model endpoint its prices (OpenAI and DeepSeek charge less for cached tokens, and both are handled), and spend is logged by provider, agent and model, with subtotals in the app and one global cap.
- The built-in API agent retries a busy or briefly broken server in place instead of losing its conversation.
- `decomp toolchain list|install|path`; an eval harness to measure a model on the demo ROM (`maintenance/tools/eval_agent.py`); a new banner; releases built by CI with a `SHA256SUMS` file.
- The product is named Function_2_C_Decompiler wherever you read it. The command is still `decomp`, the package `decompnet`, and the names on disk that existing projects use are unchanged.

**Tested**: the original's own tests plus this fork's, 782 passed and 0 failed with every free compiler installed, and 679 passed on a bare machine with none; the same suite also passes from a fresh unpacked copy with no git. Every new feature was also broken on purpose to confirm its tests fail.

**Not verified, so you know what to try first**
- **GitHub CI has not run before this release.** This push is its first real run.
- **`decomp run` has never run with a real agent matching functions**: there was no agent or API key where it was built. Start small: `decomp run PROJECT --agent claude --until 5%`.
- The eval harness has not run against a real provider. PlayStation 2, GBA, DS, GameCube and Windows are unmeasured.
- The N64 **shiftable export is not built** (an analysis and a plan are in `maintenance/SHIFTABLE_EXPORT.md`). Today a rebuilt game matches the original byte for byte, at its original addresses.
- Checksums beside the downloads detect a damaged file; they do not prove who made it. Releases are not signed.
- The animated demo in the README still shows the old name in its title bar.

**Download and check**: put `SHA256SUMS` beside the files and run `sha256sum -c SHA256SUMS`. To install from a checkout, see "Install" in the README.

## [0.10.53] - 2026-10-23

**Docs, Tooling.** Status, the final measurements for 0.10.51 and 0.10.52, and the patch set; and the analysis for the N64 shiftable export, which **corrects something I said while starting it**. No change to the application.

- **Run N** in `maintenance/baseline/`: the maintained code at 0.10.52, with the browser (`CHROME`) and the real-wheel test (`BUILD_WHEEL=1`) enabled: **777 passed, 0 failed, 52 skipped (829 items)** with every free tool and `bwrap`. Test by
  test, nothing that passed in upstream's run C or in run M fails; against M, 77 items are new (all pass) and none is gone. The bare-machine CI commands, without those switches and including the wheel build and check: 674 passed, 155 skipped,
  0 failed; `actionlint` on both workflows: clean.
- **The shiftable export: analysis only, nothing implemented** (`maintenance/SHIFTABLE_EXPORT.md`). **Correction:** partway through I told you the export "does not pin functions to addresses". That was wrong. I had read splat's own linker script, which flows,
  but the build uses the one `build.py` writes: `. = 0x<offset>; <object>(.text)` for every function, data symbols and jump-table labels defined as absolute numbers, and segment-end symbols as constants. The layout is fixed on purpose.
- **Measured on the demo export** (96 functions): in the code, 138 `%hi(symbol)` loads and 147 symbolic `jal`s and **no** absolute number in a `lui`, `jal` or `j`; so the code is already relocatable. In the data, **40 words are absolute RAM addresses, and 39 of them are
  jump-table entries** (addresses inside functions written as raw numbers). Those are what break first when code grows: a `switch` would jump to the wrong place. (My first count said "0 point into a function": the function spans were empty, because `build.json`
  has no size field. I recomputed before writing anything down; the second count is the one in the note.)
- **The header checksum algorithm is validated against a real value:** with the standard routine and the CIC 6102 seed, the demo ROM's stored checksums (`6c8d30eb 81ee9bcf`) are reproduced exactly. A shifted ROM needs them recomputed. Not yet written into the product, and other boot chips are not verified.
- The note lays out what a shiftable layout needs, a verification order (an audit; a no-change build that must stay byte-identical; a growth test with a normalized comparison; an emulator check where one is available), and what is **out of scope for a first version**: overlays,
  compressed segments, ROM-offset and DMA tables, code that builds addresses arithmetically. **A first version could honestly grow the main program's code in a demo-class ROM; it must not be described as working on Super Mario 64, GoldenEye or Perfect Dark**, which have all of those.
- `check_wheel.py` now also requires `decompnet/app/runs.py`: the server imports it at start-up, so a wheel without it would install and then crash.
- `MAINTENANCE_PLAN.md`: status as of this version. Done from your answers: the provider-aware budget, the banner, automatic backups, `decomp run` with `--until`, `--until-budget` and `--resume`. In progress: the shiftable export (analysis). Still yours: the first release's name, signing, re-recording `demo.webp`.
- `maintenance/patches/`: regenerated, 47 patches (0.10.7 to 0.10.53).
- Nothing for users to do.

## [0.10.52] - 2026-10-23

**Feature.** `decomp run`: work on a project until N% of it is matched, stop gracefully, and resume later without redoing or re-paying for anything (owner's definitions). Schema version 3.

- **The command.** `decomp run [PROJECT] --until 50% [--until-budget USD] [--agent claude|codex|antigravity|opencode|api] [--count N] [--model M] [--endpoint ID ...] [--resume] [--stop] [--status] [--detach]`.
  It starts the same helper agents the Start button starts (one shared routine, so they cannot drift), prints progress when it changes, and ends with what happened and how to carry on. **The run lives in the app, not in the
  terminal**: closing the terminal does not end it, `--detach` starts it and returns, and Ctrl-C stops it gracefully (130) and says how to resume.
- **The definitions, exactly as you gave them.** *Total* is the functions open when the run starts, fixed for the run's life, also across resumes. A unit is *completed* when it is matched, by anyone (an agent of the run, the
  autopilot, a teammate). `--until N%` accepts a whole number from 1 to 100 and stops once at least ceil(total x N / 100) are completed: a share of the work, not of the time or the budget. A check can find that agents matched a few
  more since it last looked, so a run may end slightly past N%. **`--until-budget`** is separate and optional, and is counted from the run's own start, so resuming does not reset it.
- **Resume = continue from the last committed checkpoint, skip what is completed, start fresh if there is none.** The checkpoint *is* the database: a match is committed the moment it happens, so there is nothing to replay. The new
  `runs` table only records what is being resumed (the queue, the target, how the agents were started) and the progress at the last flush. So resuming **cannot redo or re-charge a completed function** (completed functions are no
  longer open, agents only take open ones, and the controller itself never spends anything: tested, including that the spend is unchanged by a stop and a resume). `--resume` can change the target or the agents; with no earlier run it says
  "no earlier run to resume: starting a new one"; resuming a run whose target was met meanwhile finishes it without starting anything; a second run while one is going is refused.
- **How a run ends** (`complete`, `budget`, `stopped`, `ended`, `interrupted`): the target or all done; the budget; you; the agents giving up by themselves; the app stopping or dying. Every note says how far it got and how to carry on.
  When the agents give up, the note says **why**: the newest session's summary plus the specific error its last attempt left. Found by running it: with Claude Code not installed here, the first version said only "the agents stopped on their
  own"; it now says "... the agent failed three times in a row. Open a terminal, run `claude` and sign in with /login."
- **After the app stops or dies.** A normal quit flushes every running run as `interrupted` with its progress; a run still marked running when the next app starts (it was killed) is marked interrupted at start-up with its progress
  recounted. Either can be resumed. A crash inside the watching loop halts the agents (so nothing spends with nobody watching), is recorded on the run and is not raised.
- Tests: 55 in `test_maint_runs.py` (the rules with a real database and fake agents: parsing, the rounded-up target, what counts and what does not, the budget baseline, stop, resume and its edge cases, recovery, the thread, the
  schema and a v2 database migrating with a copy kept) and 19 in `test_maint_runs_app.py` (the routes through the real app, with its real session list; the command against a stand-in for the API). **Ten breakages** each turn a test
  red (the target rounded down, counting every matched function of the project, a budget counted from zero, resume starting a new run, agents not halted, no recovery, no flush at shutdown, the route unguarded, the app not flushing or
  not recovering). 15 repeats of both files gave identical results.
- **Things the tests taught me, fixed:** a resume straight after a stop could be refused because the old watching thread had not yet noticed; the module now reads "is a run going" from the run's record, not from a thread. My first
  test for that caught the bug **1 time in 25** (the window is too small to hit by chance), so it is now deterministic: it builds the situation (a still-alive old watcher) and fails 10 of 10 against the old check. Two tests of mine had
  vacuous assertions (one compared a query with itself, one ended in `or`), and my fake agents never came back to life on launch; all fixed. A request that cannot work (no agent chosen, an unknown agent) is refused **before** it creates
  a run, so it leaves nothing behind.
- **Against the real app and the real command**, on the 95-function demo: bad `--until` and `--until-budget` values are refused with a sentence and exit 2; an unknown project says `no project 'nope'; projects here: demo-quest-64`
  (the engine's own wording named an MCP tool nobody on a command line can call); an unknown agent is refused; a real run starts with total 95 and target 10, shows its progress and ends with the reason above.
- **Not verified, and I want to be plain about it:** a run with a **real agent actually matching functions**. There is no agent installed or API key here, so the agents in every test are fakes, and the one real run failed at sign-in.
  What is verified is the plumbing and every rule around it; that Claude Code (or any agent) really matches 10% of a project under `decomp run` is untested until you try it: start small, e.g. `decomp run PROJECT --agent claude --until 5%`.
  There is no GUI for runs yet (the status is at `/api/run` and `decomp run --status`).
- Nothing for users to do.

## [0.10.51] - 2026-10-23

**Fix.** A reader that goes away is not an error: `decomp backup --status | head` no longer prints a traceback. Found in the cold-start check of the 0.10.50 zip.

- The problem: Python raises `BrokenPipeError` when it writes to a pipe whose reader has exited, and no `decomp` command handled it, so a person who piped any of them into `head`, `less` or `grep -m1` saw a traceback for
  something they did on purpose. `main()` now treats it as the end of the conversation: exit 0, nothing on stderr. Only that one exception is caught (a test shows a real error still propagates).
- **Two wrong turns, both caught by the tests and by looking at their output:** (1) my first version redirected file descriptor 1 to `/dev/null`, the documented recipe for a real process, but when `main()` is called
  from inside pytest that descriptor is *pytest's own capture file*, and pytest then failed to read its own output (`OSError: Bad file descriptor`). A command must not hijack the stdout of whatever called it, so it now
  redirects only when stdout is the process's real one. (2) Even then the real-pipe test still failed, because piped output is buffered and the failing write happens in the flush **as the interpreter exits, after the
  handler has returned**; I had guessed it was a re-wrapped stream. The output is now flushed inside the handler, where the error can be caught.
- Tests: 3 in `test_maint_cli_pipe.py` (2 failed before; the third guards that other errors still propagate): a command whose reader vanished ends quietly, and **a real pipe to a reader that has already exited** shows no
  traceback. By hand, `head -1`, `true` and `head -c 3` each leave stderr empty.
- Nothing for users to do.

## [0.10.50] - 2026-10-23

**Docs, Tooling.** Status, the final measurements for 0.10.47 to 0.10.49, and the patch set. One small change to a tool, none to the application.

- **Run M** in `maintenance/baseline/`: the maintained code at 0.10.49, measured the same way, **with the browser (`CHROME`) and the real-wheel test (`BUILD_WHEEL=1`) enabled** so those tests run instead of skipping:
  **700 passed, 0 failed, 52 skipped (752 items)** with every free tool and `bwrap`. Test by test, nothing that passed in upstream's run C or in run L fails; against L, 82 items are new (all pass) and none is
  gone. The bare-machine CI commands, without those switches and including the wheel build and check: 597 passed, 155 skipped, 0 failed; `actionlint` on both workflows: clean.
- `maintenance/tools/check_wheel.py` now also requires `decompnet/checksum.py`, `app/backup.py` and `app/autobackup.py`: the server imports them at startup, so a wheel without them would install and then crash.
- `MAINTENANCE_PLAN.md`: status as of this version. Done from your answers: the provider-aware budget (0.10.47), the new banner (0.10.48), automatic backups (0.10.49). Next, in your order: resume and `--until N%`,
  then the N64 shiftable export.
- `maintenance/patches/`: regenerated, 44 patches (0.10.7 to 0.10.50).
- Nothing for users to do.

## [0.10.49] - 2026-10-23

**Feature.** Automatic rolling backups (owner's decision): a verified snapshot every day, kept 3 daily, 2 weekly, 1 monthly, each with a checksum, with a restore test every week. (Plan Phase 3, item 6.)

- **What runs.** A thread started with the app (`app/autobackup.py`) wakes 45 seconds after start and then hourly; once the newest backup is a day old it takes a snapshot with the same verified, WAL-safe routine
  as `decomp backup` into `<home>/backups/auto/decomp-auto-YYYYMMDD-HHMMSS.sqlite`, writes `<file>.sha256` beside it in the format `sha256sum --check` reads, records what it held, and prunes. Switch it off in
  Settings, or with `DECOMP_NO_AUTO_BACKUP=1`. **Back up now** in Settings (or `decomp backup`) works whether it is on or off.
- **The retention rule, exactly** (my reading of "3 daily, 2 weekly, 1 monthly"; it is one small function, `plan_retention`, if you meant otherwise): keep the newest backup of each of the 3 most recent days that have one; of each of
  the 2 most recent ISO weeks before this week that have one; and of the most recent calendar month before this month that has one. At most six are kept however long the app has run; with few backups all are kept; the
  newest is never deleted. Checked against explicit histories, including the turn of an ISO year (2027-01-03 is a Sunday that still belongs to week 53 of 2026), and against a simulation of 60 days of daily pruning, which ends
  with exactly the six backups the rule gives for the whole history.
- **The restore test.** Right after the first backup and then weekly, it restores the newest backup into a scratch folder and checks it three ways: the checksum, SQLite's integrity check, and that the project, function and match counts
  equal what was recorded when the backup was made (not the live database's, which has moved on). A failure is shown in red in Settings and logged, and the backup that failed is **kept as evidence**, never deleted.
- **It will not fill the disk** (it needs about twice the database's size free, and says so when it skips), and **touches only files it named**: a stray `my-notes.txt` in its folder, and your manual backups, are untouched
  (tested through 60 simulated days).
- **Before a migration:** that copy already existed (0.10.31, `decomp.db.bak-v<N>`); it now has a checksum too. It is separate and not pruned. **`decomp restore` and `backup.restore` now refuse any backup whose `.sha256`
  says it changed**, and say why; a backup with no checksum (a manual one) restores as before. `decomp backup --status` prints what the app shows.
- **Checked on the real thing:** with no test switch, the app made its first backup **46 seconds after starting** (700 KB), `sha256sum --check` said OK, the weekly test had already run and passed ("restored 1 project,
  95 functions (0 matched), as recorded; integrity ok"), and Settings shows the toggle, the status line and the button (screenshot looked at).
- Tests: 28 in `test_maint_autobackup.py`, 7 in `test_maint_autobackup_app.py` (the state, the CSRF-guarded route, the setting, one clear error not a traceback, the thread stopping with the app). **Ten breakages**,
  one at a time, each turn a test red: the retention counting the current week, a pruner that deletes files it did not name, a restore test that skips the checksum or the comparison, no disk guard, a backup due every hour, the
  thread not stopping, the route skipping its guard, the setting ignored, the status missing. Three mistakes in my own tests, found and fixed: one expected no `status.json`, one asserted nothing at all (`... or len(ours) == 6`),
  and one **would have started failing by itself after October 25th** because it mixed a fixed clock with the real one.
- **What this does not protect against:** the backups are on the same disk as the database. They protect against a bug, a bad migration, an accidental deletion or a corrupted database, not against losing the disk.
  Copy `~/Decomp/backups/` somewhere else now and then. They also cost disk: up to six times the database's size, plus the pre-migration copy. API keys and settings are not in them (they are in `settings.json`).
- Nothing for users to do: it is on by default.

## [0.10.48] - 2026-10-22

**Docs, Tooling.** A new README banner, designed for this project (owner's decision), from a source that can be edited. Nothing under `src/` changed.

- **The banner is new.** The old one was upstream's artwork: its wordmark (`decomp.wtf`) and its tagline ("What the function?"). The new one puts the project's name first, set the way the app sets it: `Function_2_C_` over a green
  `Decompiler`. Beside it is a card that shows the product's idea in one look: real matching C, the demo ROM's `player_take_damage`, with a **score 0 · byte-identical** badge and a strip of functions turning green.
  The platform chips mark the three recommended platforms the way the README's table does. It uses the app's own colors and fonts (Geist and Geist Mono, SIL OFL, already shipped), so it looks like the product. Light
  and dark versions, 2560 x 800 (345 KB and 285 KB), served by the README's existing `<picture>`. I looked at both renders and changed two things I did not like in the first one: the strip of functions
  overlapped the end of the code (lines 10 and 11 were cut off), and the tagline ran into the chips.
- **It is editable.** `maintenance/assets/banner.html` is the source (one file, a theme switch in the URL hash); `maintenance/tools/make_banner.py` renders both PNGs with a headless Chromium (`CHROME=...`),
  and `maintenance/assets/README.md` says how. The code in the card is from the demo, which is CC0.
- The README's alt text is now the project name and the banner's own tagline. 12 tests in `test_maint_banner.py`: both files are PNGs of the expected size and under 600 KB; **neither is upstream's artwork** (checked
  by hash, which is what catches it: upstream's banner has the same dimensions); the `<picture>` serves dark to dark mode; **the alt text equals the source's tagline** (an image's words are invisible to a
  screen reader, so the alt text is all those readers get); the source spells the name as the app does and never as the original; its fonts exist and are the app's; its palette is the app's; the render command
  is right; and, with a browser, the real render gives both banners at the right size. Four breakages (the old alt text, the tagline edited without the README, **upstream's banner restored**, the dark
  source pointing at the light file) each turn exactly one test red.
- **Still showing the old name, found by looking:** `.github/assets/demo.webp`, the animated recording of the live view in the README, has `decomp.wtf / Demo Quest 64` in its title bar. It is a recording, so it
  cannot be edited frame by frame; fixing it means re-recording the animation, which is a separate piece of work (say if you want it). `how-light.png` and `how-dark.png` (the "How it works" diagram) carry no product name.
- Nothing for users to do.

## [0.10.47] - 2026-10-22

**Feature.** A provider-aware budget (owner's decision): prices per endpoint, so OpenAI's and DeepSeek's spend counts; every charge logged by provider, agent and model; one global cap that
counts everything together; subtotals in the app. (Plan Phase 3, item 1: the part I had left for you to decide.) Schema version 2.

- **Prices on an endpoint.** Three optional fields on the agent form (and in the saved endpoint): input, output and cached-input price, in US dollars per million tokens. With an input and an output
  price, a request's cost is computed from the token counts the provider reports; with only one, nothing is computed (the other half would silently be free). **Cached tokens are priced at their own rate**
  because both providers discount them and report them differently: OpenAI in `prompt_tokens_details.cached_tokens`, DeepSeek in `prompt_cache_hit_tokens`; without a cached price they cost the input rate,
  and a cached count larger than the prompt is capped so it cannot make the uncached count negative. **What the provider itself reports (OpenRouter's `cost`) still wins**, as in 0.10.39. A bad price
  (text, negative, NaN, infinity, a boolean) is refused with "a price is a number of US dollars per million tokens, like 0.27" and changes nothing; 0 or empty clears it. No prices are built in: they change,
  and a stale default would make the budget quietly wrong.
- **A log, not just totals.** New table `spend_log` (project, time, **provider, agent, model**, dollars, tokens), in the same transaction as the project's running totals, so the log always adds up to them. The tags
  are stored, so any later breakdown (by day, by model) needs no migration. A custom server is tagged by its name (`gpu-box`), not by the word "custom"; a command-line agent by its kind (`claude`, `codex`...).
  `add_spend` keeps working without tags (upstream's own test calls it that way); such a charge, and everything spent before this version, shows as **untagged**, never hidden: the subtotals plus untagged always equal the total.
- **One global cap.** The budget is still one number and `over_budget` still reads the total, so it crosses when the providers *together* do (0.6 on one plus 0.5 on another stops a 1.0 cap although neither is over).
  Per-provider caps were not asked for and are not built.
- **In the app.** The overview reads, for example, "$4.71 spent (Claude Code $2.20 · OpenAI $1.95 · DeepSeek $0.31 · earlier $0.25) · cost per match · budget $8.00" (checked in the real GUI with seeded data and a
  screenshot of the Agents and models page showing the price fields filled in). The overview API carries `spend_by` (providers, each with its agents and models).
- **Schema version 2** (`SCHEMA_VERSION = 2`): a version-1 database gains the empty table on open, keeping its `.bak-v1` copy first, as in 0.10.31; upstream's 0.10.6 database does too. Reversible: upstream's own code
  opens a version-2 database and ignores the table.
- Tests: 33 in `test_maint_spend_by_provider.py` (cost computation in both providers' styles, every unusable price and token count, provider's figure wins, the tagged log and its totals together, untagged charges, subtotals,
  the global cap across providers, tag normalisation, price saving and refusal, session options, two priced sessions through the real agent loop giving the right subtotal each, a custom server's tag, a
  command-line agent's tag, the GUI's fields). The schema tests' comparison helper now ignores tables a migration adds.
- **A bug the Python tests could not see, found by running the real thing:** my first GUI edit declared `const names` twice in one function, which stops the whole GUI script from loading, and all 135 Python tests passed because they only read
  `app.js` as text. `node --check` caught it. New `test_maint_gui_js.py` runs that syntax check on every script the GUI ships whenever Node is available, and is shown to fail on exactly that mistake.
- Not done: per-provider caps; entering prices from a provider's own price list (they would go stale); a history chart. The first of these is a one-line change to compare a provider's subtotal if you want it.
- Verified here: the spend, agent, server, bridge, schema and GUI tests; the whole suite runs at the next checkpoint.
- Nothing for users to do. Prices are optional: add them on the Agents and models page.

## [0.10.46] - 2026-10-22

**Docs.** Status, the final measurements for this pass, and the patch set. No change to the application.

- **Run L** in `maintenance/baseline/`: the maintained code at 0.10.45, measured the same way, **with `BUILD_WHEEL=1`** so the test that builds and checks the real wheel runs and passes (without it that one test is
  skipped): **617 passed, 0 failed, 53 skipped (670 items)** with every free tool and `bwrap`. Test by test, nothing that passed in upstream's run C or in run K fails; against K, 43 items are
  new (all pass) and 1 is gone: the CI guard test I renamed when I narrowed it (`test_no_workflow_uses_secrets_or_writes_to_the_repository` became
  `test_no_workflow_uses_secrets_or_pushes_and_only_the_release_workflow_may_write_at_all`, which is present and passes). The bare-machine CI commands, now including the wheel build and check:
  516 passed, 154 skipped, 0 failed; `actionlint` on both workflows: clean.
- `MAINTENANCE_PLAN.md`: status as of this version. Phase 4: the release workflow, the wheel check and the issue template are done; signing and the update channel are not, and the first release's number is yours.
- `maintenance/patches/`: regenerated, 40 patches (0.10.7 to 0.10.46).
- Nothing for users to do.

## [0.10.45] - 2026-10-22

**Tooling, CI.** A release workflow with checksums, a wheel checker, and a bug-report issue template that matches the app. (Plan Phase 4: "release wheels built by CI, with
checksums published next to them" and "an issue template that matches the app's Copy for a bug report output".) Nothing under `src/` changed.

- **`.github/workflows/release.yml`**: pushing a tag such as `v0.10.45` builds the wheel and the source distribution, checks them, and publishes a GitHub release whose notes are that version's
  changelog entry, with a `SHA256SUMS` file beside the downloads (`sha256sum -c SHA256SUMS`). Two jobs so the one that runs code is read-only: `build` (read-only token) checks that the tag equals the
  version in the code and that the changelog has an entry for it, runs the tests, builds, checks the wheel, **installs the wheel in a clean environment from outside the checkout and runs it**, and writes
  the checksums; `publish` is the only job with write access and runs no code from the repository: it downloads what `build` made and runs `gh release create --verify-tag`. Nothing else triggers it.
  All four actions are pinned by full SHA (`download-artifact` v8.0.1, seven months old, chosen over the 15-day-old v8.0.2 for a workflow that holds release-writing permission; the SHA CI already pins for
  `upload-artifact` v7.0.1 was confirmed against GitHub's real tag). **Not run on GitHub** (I cannot): `actionlint` is clean, and I rehearsed the build job here by running its `run:` steps in order, from the YAML itself, with GitHub's variables and its default `bash -e` (the lock install and the full suite skipped, as they are run separately). With a good tag every step passed and `release/` held the wheel, the source distribution, `SHA256SUMS` (listing both, and verifying) and the notes; **a wrong tag stopped it at the first step** with the `::error::` line; **a missing changelog entry stopped it** with exit 2. The clean-environment install fetched the wheel's dependencies from PyPI and ran. Adding one byte to the wheel makes `sha256sum --check` fail.
- **The existing CI guard narrowed, not weakened.** `test_maint_ci_workflow.py` forbade `contents: write` in every workflow. Now exactly one file, `release.yml`, may have it, and
  `test_maint_release_workflow.py` pins how (8 tests): triggers only on a pushed tag; read-only default token; write permission on the `publish` job alone, which has no checkout and runs only
  `gh release create`; no unpinned action; credentials not persisted; the tag/tests/wheel/checksum steps all present; the wheel installed from outside the checkout. Six dangerous edits (write access
  on `build`, a checkout in `publish`, a `pull_request` trigger, the wheel check dropped, a movable tag, write access in `ci.yml`) were each applied in turn: **every one turns a test red.**
- **`maintenance/tools/check_wheel.py`** (also a new CI step, so a broken wheel shows up on every push and not at release time): what a wheel must contain and must not. It lists the files the app cannot
  run without (the GUI page and scripts, the compiler registry, the demo ROM, the Ghidra script, 20+ agent guides), the `decomp` entry point, the LICENSE and the metadata (name and version), and rejects
  tests, docs, projects, caches, databases, settings and env files. The real wheel built from this tree passes (121 files, 644 KB), and **installed alone into a clean virtual environment it runs from outside
  the source tree**: `decomp --help` works and the package finds its own GUI, 21 guides, registry and demo ROM. 25 tests (a broken wheel for each defect: a missing GUI file, a stray `tests/`, a wrong
  version, no entry point, no license, too few guides, not a zip); one builds the real wheel and runs when `BUILD_WHEEL=1` (it passes).
- **`maintenance/tools/release_notes.py`**: prints one version's changelog entry for the release notes, and exits 2 with nothing on stdout if there is none, so a release can never go out with
  someone else's notes or none. (A test also checks the real changelog has notes for the version in `pyproject.toml`.)
- **`.github/ISSUE_TEMPLATE/bug_report.yml` and `config.yml`.** The app has one bug-report flow: when an import fails it shows **Copy for a bug report**, which copies `Importing:`, `Error:` and a fenced `Log:`.
  The form tells people to press exactly that button, to fall back to the **What happened** text if the clipboard is unavailable (the same fallback the app's own message gives), requires the report, and asks
  for the kind of game and the agent. It does not set `render:` on the report field, because the report contains its own code fence and GitHub would wrap the paste in a second one. It requires two boxes
  (no game file, disc image or commercial code attached; nothing private pasted), in line with the responsible-use constraint. `config.yml` points security reports at a private page of this repository
  (that page is a 404 until you switch on **private vulnerability reporting** in the repository settings). 9 tests read the app's own HTML and JS and hold the template in step in both directions; five edits to
  the app and the template (renaming the button, adding `render:`, dropping the `Error:` line, the app dropping its `Log:` line, making the no-game box optional) each turn one red.
- Verified here: the release-tool, workflow and template tests; `actionlint` on both workflows; the wheel built and installed. The whole suite runs at the next version.
- **For you:** this does nothing until it is on GitHub: push, then to release, bump the version (`maintenance/tools/bump_version.py`), write the changelog entry, commit, and push a tag `v<version>`. Switch on
  private vulnerability reporting for the security link. Version numbers stay as they are (`0.10.x`); whether the first public release should be named differently (the plan suggested `0.11.0-fork.1`, which
  PEP 440 does not allow as written) is yours to decide.
- Not done: signing the releases. Checksums beside the downloads tell you the files were not corrupted; they do not prove who made them, because an attacker who can replace the wheel can replace
  `SHA256SUMS` too. Signing needs a key you hold and a decision on where it lives, and the plan rightly makes an update channel wait for it. `decomp update` is unchanged.

## [0.10.44] - 2026-10-22

**Docs.** Status, the final measurements for this pass, and the patch set. No change to the application.

- **Run K** in `maintenance/baseline/`: the maintained code at 0.10.43, measured the same way: **575 passed, 0 failed, 53 skipped
  (628 items)** with every free tool and `bwrap`. Test by test, nothing that passed in upstream's run C or in run J fails; against J, 27 items are
  new (the backup tests, all pass) and none is gone. The bare-machine CI commands: 475 passed, 153 skipped, 0 failed; `actionlint` on the workflow: clean.
- `MAINTENANCE_PLAN.md`: status as of this version. Phase 3 item 6 says what is done (backup and restore) and what is not (resume after a crash; the headless run mode).
- `maintenance/patches/`: regenerated, 38 patches (0.10.7 to 0.10.44).
- Nothing for users to do.

## [0.10.43] - 2026-10-22

**Feature.** `decomp backup` and `decomp restore`: a safe way to keep a copy of your project work. (Plan Phase 3, item 6, the backup half.) New `app/backup.py`, two
subcommands in `app/cli.py`, a README line. Nothing existing changed.

- Your work (matches, attempts, notes, names) is one SQLite file, `~/Decomp/.decomp/decomp.db`, and there was no supported way to snapshot it. **`cp` is not safe**: while the
  app runs the database is in WAL mode, so committed work can still be only in the `-wal` file, which a copy of `decomp.db` misses. A test shows it, not assumes it: a note committed
  through an open `Store` is in the backup's snapshot and absent from a plain file copy of the same database.
- `decomp backup [DEST] [--force]`: a consistent snapshot through SQLite's online backup API, safe while the app is running and writing. The live database is opened query-only.
  The snapshot is written under a temporary name, **verified (a SQLite file, `integrity_check` ok, our tables, a format version this build understands) and only then renamed**, so a failed run
  never leaves something that looks like a backup. DEST can be a file or a folder (it gets a timestamped name); the default is `<home>/backups/decomp-backup-<time>.sqlite`. An existing file
  is never overwritten without `--force`, and backing up onto the live database is refused. It prints what it holds ("Backed up 1 project, 95 functions (0 matched), 0.7 MB") and what it does not.
- `decomp restore FILE [--yes]`: refuses while the app is running (replacing a database under a live connection corrupts it); without `--yes` it only says what it would do. It works on a **copy** of
  your backup (the file you give it is only ever read: its hash is unchanged), verifies that copy before touching anything, keeps the database it replaces as
  `decomp.db.before-restore-<time>` (never over an earlier one: a second restore in the same second gets `-2`), deletes stale `-wal`/`-shm` files, then swaps. A backup from a newer version, a
  file that is not a database, and a damaged copy are each refused with a reason, and the current database is left exactly as it was.
- **What it holds, and does not:** the project database. API keys and settings are in `settings.json`, so a backup can be shared without leaking them. Game files and forked projects' git repositories are
  yours and already live elsewhere. The command says so every time.
- Tests: 27 in `maintenance/tests/test_maint_backup.py`, found to be able to fail by **mutation checks** (each of four breakages of the module was applied in turn): a naive file copy fails 3 tests;
  ignoring a running app fails 2; skipping verification fails 1; and removing the stale-`-wal` cleanup **failed none**. The check caught that my first test for that was vacuous: restoring first snapshots the old
  database to keep it, and opening and closing a database makes SQLite tidy its own sidecar files, so the test's stale files were gone before the cleanup ran. A second test now uses orphaned
  sidecars with no database beside them, which only the cleanup removes, and the mutation fails it. (So in the ordinary case SQLite already tidies up; the explicit deletion covers orphans and is defense in depth.)
- **Against the real app, with the demo project:** `decomp backup` while the app was running worked; `decomp restore --yes` while it was still running was refused with the error line and changed nothing;
  after `decomp stop` the restore succeeded, reported where the replaced database was kept, and the restored database opened in `RomNetwork` with its 95 functions.
- Verified here: the 27 backup tests pass; lint clean. The whole suite runs at the next version.
- Not covered: automatic backups (they cost disk without asking, and a big game's database is large: say if you want a rolling daily one); backing up `settings.json` (it holds keys; copy it yourself if you
  want it); resume after a crash and the headless run mode, the other two items under plan Phase 3 item 6.
- Nothing for users to do. Try `decomp backup`.

## [0.10.42] - 2026-10-22

**Docs.** Status, the final measurements for this pass, and the patch set. No change to the application.

- **Run J** in `maintenance/baseline/`: the maintained code at 0.10.41, measured the same way: **548 passed, 0 failed, 53 skipped
  (601 items)** with every free tool and `bwrap`. Test by test, nothing that passed in upstream's run C or in run I fails; against I, 18 items are
  new (the eval-harness tests, all pass) and none is gone. The bare-machine CI commands: 448 passed, 153 skipped, 0 failed; `actionlint` on the workflow: clean.
  (A first full run of this tree showed three tests as skipped that had passed before: the ROM-order artifact of cleaning the build outputs, not a regression. It
  was rerun after rebuilding the ROMs, and run J is that rerun.)
- `MAINTENANCE_PLAN.md`: status as of this version. Phase 3 item 1 is done except for a run against a real provider, which needs your key.
- `maintenance/patches/`: regenerated, 36 patches (0.10.7 to 0.10.42).
- Nothing for users to do.

## [0.10.41] - 2026-10-22

**Tooling.** An eval harness: measure how well a model, or a prompt change, does on the demo ROM. (Plan Phase 3, item 1, the rest of it.) New
`maintenance/tools/eval_agent.py`; nothing under `src/` changed. ARCHITECTURE section 13 says what it does and, more to the point, what a result is not.

- How it measures: imports the demo into a throwaway home, runs the autopilot for the **free baseline (20 of 95 functions, the same 20 on both runs I made, and
  the same first functions chosen after it)**, then gives the first N open functions, smallest first, each to the model in a fresh session told to work on that one
  function only. Per function it records matched, tool steps, tokens, dollars (when the provider reports a cost), seconds and any error. `--max-usd` is a hard cap
  built on the 0.10.39 budget check; functions skipped for it are reported as skipped, never as misses. `--compare A.json B.json` shows what a change gained and lost.
- **It checks itself.** `--oracle` runs a scripted model that knows two answers through the *real* compiler and the real byte-for-byte judge: it must match both
  (2 steps each, exit 0), and it exits 1, saying the harness is broken and not a model, if it does not. A test makes it fail on purpose (a compiling but wrong answer)
  and asserts the failure is that, not a crash. No key and no network are needed for any of this.
- Bugs found by running it, all fixed (each is now pinned by a test): a capital-W/lower-case mismatch made the first oracle run answer "I don't know" to everything (the
  self-check caught it on its first run); `--functions`' default shadowed the oracle's own set; the baseline line printed "autopilot matched 0" when it had not been run;
  a spending-cap message read "$0.00" for a $0.0025 cap; a function skipped for the cap was being counted as a miss by the exit rule; and, worst, **the scripted model was
  installed by patching `httpx.Client` globally and never removed**, so a second call in one process wrapped the first and threw. That also meant my first "the self-check
  can fail" test passed *because of that crash*, not because of the wrong answer it was written to detect. Now the patch is scoped to the run, the test asserts the
  wrong answer was compiled and judged a miss (steps 2, no error), and a mutation check (putting the leak back) makes the relevant tests fail.
- A key can never be given on the command line: argparse accepts an unambiguous prefix, so `--api-key sk-...` had been read as `--api-key-env sk-...`, and the pasted
  secret was **printed back in an error message** as a missing variable's name. Abbreviations are off, `--api-key` is refused outright without repeating its value, and the key is
  read from `EVAL_API_KEY`. The result file keeps the endpoint's host only: a test feeds it a URL with a password and a `?key=` and checks neither appears.
- Tests: 18 in `maintenance/tests/test_maint_eval_harness.py`: the ordering, the oracle's script, the summary and report (a summary of nothing does not divide by zero), `--compare`,
  the key rules, and, where the compiler and sandbox exist (they do here), the oracle matching 2 of 2, the deliberate failure, a miss, the cap, an unknown function, and
  two runs in one process leaving no patch behind. Verified here: those 18 pass.
- **Not done, and not claimable:** a run against a real provider. That needs your key and costs money, and provider behaviour (tool-call formats, cost reporting,
  rate limits) is exactly what a scripted model cannot show. Start small: `EVAL_API_KEY=... uv run python maintenance/tools/eval_agent.py --base-url ... --model ... --functions 3 --max-usd 1`.
- Nothing for users to do.

## [0.10.40] - 2026-10-22

**Docs.** Status, the final measurements for this pass, and the patch set. No change to the application.

- **Run I** in `maintenance/baseline/`: the maintained code at 0.10.39, measured the same way: **530 passed, 0 failed, 53 skipped
  (583 items)** with every free tool and `bwrap`. Test by test, nothing that passed in upstream's run C or in run H fails; against H, 49 items are
  new and none is gone. All but one of the new ones pass; the one that does not is the screenshot-tool test that needs `CHROME=<a browser>`
  (it passed when a browser was supplied, in 0.10.37). The bare-machine CI commands: 436 passed, 147 skipped, 0 failed; `actionlint` on the workflow: clean.
- `MAINTENANCE_PLAN.md`: status as of this version. Phase 3 item 1 says how far it got (retries done, the cost cap done for providers that report a
  cost, the eval harness not started) and what is left for you to decide (per-agent prices).
- `maintenance/patches/`: regenerated, 34 patches (0.10.7 to 0.10.40).
- Nothing for users to do.

## [0.10.39] - 2026-10-22

**Fix.** The project budget can now stop the built-in API agent, and does so in the middle of a session. (Plan Phase 3, item 1, second half:
"cost caps per project".) Touches `app/agents.py` and one line of text in the Settings screen.

- The problem: the budget is in US dollars and was fed only by agents that report dollars (Claude Code and the like). The API agent recorded
  `{"tokens": ...}` and nothing else, so its spend stayed at **$0 and the cap could never fire for exactly the agents that bill per token**. And the
  cap was only looked at between sessions, so one session of up to 120 steps could spend past it.
- Now: **the cost a provider reports is recorded in dollars** (OpenRouter puts `cost` in every response's `usage`; that is the common case that needs no
  configuration), and **the budget is checked before every request**: when it is spent the session ends with "the project's budget is spent" in the agent's
  feed, and the run loop then stops the agent with its existing message. A session can overshoot by at most the one request in flight.
- The cost is never trusted blindly: only a real, positive, finite number counts. A string, `null`, a negative, NaN or infinity, a list, and **a JSON
  boolean** are ignored (Python's `float(True)` is 1.0, so a naive parse would book a dollar for a provider that sent `"cost": true`).
- **What this does not do, and the Settings label now says so:** a provider that reports no cost (OpenAI's own API, DeepSeek) is unchanged: tokens are
  recorded and the dollar budget does not apply to it. Making it apply needs prices entered per agent (two numbers on the agent form, carried through the save
  endpoint and the session options), which is a feature to decide on, not to slip in; it is left open in the plan.
- Tests: 19 in `maintenance/tests/test_maint_api_agent_budget.py`. **5 fail against the previous code** (measured): cost recorded, cost recorded without a
  token count, the budget ending a session mid-way (3 requests at 2 cents against a 5-cent budget), the same with no budget running to its end, and a
  budget already spent stopping before the first request. The other 14 pin what must not change (tokens-only providers; bad costs ignored; no budget means no
  limit; a dollar budget does not stop a provider that reports no cost). **Against a real socket:** a provider reporting 2 cents a request and a 5-cent budget
  sent 3 requests, recorded $0.06 and 3,000 tokens, and ended the session with the message.
- Verified here: the budget, retry, agent, server, bridge, naming, links and release-hygiene tests (120 passed, 1 skipped); lint clean; `app.js` parses. The whole suite runs at the next version.
- Nothing for users to do. Set the budget in Settings as before.

## [0.10.38] - 2026-10-22

**Fix.** The built-in API agent retries a request in place, so a blip between the app and the model's server no longer costs it the
conversation. (Plan Phase 3, item 1, first half: "retries and backoff in the built-in API agent".) Touches `app/agents.py` and one upstream test.

- What the plan said was missing was partly there already: throttling (429 and rate-limit wording) is detected and waited out at the session
  level, "no credit" is fatal, an over-long request is trimmed and resent, three failures in a row stop an agent, and a budget cap exists. What was
  really missing was at the level of the single request. `client.post(...)` was not guarded, so a connection reset or a timeout raised out of the
  loop, and a 502/503/504 returned "failed"; either way **the conversation was thrown away**, the turn counted as a failure (three in a row stop
  the agent), and a 429 restarted the whole session a minute later.
- Now `post_with_retries` sends the request again, in the same conversation, after a wait, when the failure is plausibly transient: a connection
  error or timeout, or a 429, 500, 502, 503 or 504. Up to 5 tries, waiting 2, 4, 8, 16 seconds, or what the server's `Retry-After` asks, never more than
  two minutes. The agent's feed says what is happening ("the model's server said 503: trying again in 2s"). Stopping the agent ends the waiting. After
  the last try the last answer or the network error comes back exactly as before, so everything downstream (the session-level throttle wait, the three
  failures rule) is unchanged.
- **Never retried**, because retrying cannot help: a bad request, a refused key, a missing model (400/401/403/404), payment required (402), "out of
  credit" (OpenAI reports that as a 429 `insufficient_quota`), and "context too long" (some servers report that as a 500, and the existing code
  trims and resends those itself). Eight such cases are pinned.
- **A server on this computer that is not running fails at once.** Retrying a refused connection to `127.0.0.1` cannot start Ollama, and without
  this the user would wait about 30 seconds per session to be told so. `is_local` decides (it counts any dotless host name, such as a docker-compose
  service called `ollama`, as local); a *busy* local server (llama.cpp answers 503 while it loads a model) is still retried. Found while testing:
  my first tests used a made-up host `mock`, which `is_local` treats as local, so they used a public address literal instead.
- Tests: 23 in `maintenance/tests/test_maint_api_agent_retry.py` (the helper alone with a scripted server and a fake clock; then through the real
  agent loop: one 503 and one connection reset in the middle of a session now leave a single conversation sent three times, no error, and a feed
  that says so. **22 of the 23 fail against the previous code** (measured by running them against it); the 23rd is a guard that a server
  that stays down is still reported as before). **Against real sockets and a real clock:** a
  throwaway HTTP server answering 503 twice with `Retry-After: 0.3` was retried at exactly 0.3 s intervals and then succeeded; a real refused
  connection to a local port raised in 27 ms.
- One upstream test adapted: `test_builtin_api_agent_out_of_credit` scripted one 429 and then a 402 as two separate sessions; a 429 is now retried
  in place, so it scripts a *persistent* 429 (`RETRY_ATTEMPTS` of them) for the first session, with a fake clock so no test sleeps. Its intent is
  unchanged: a throttled session is not a failure, and the next session meets the fatal no-credit.
- Verified here: the agent, server, bridge and retry tests (51 passed), lint clean; the whole suite runs at the next version.
- Behavior to know about: a remote provider that is down now takes up to about 30 seconds per session to report it, instead of failing at once.
- Nothing for users to do.

## [0.10.37] - 2026-10-22

**Tooling, Docs.** The sidebar layout, the one thing the rename (0.10.34) left unverified, is now checked in a real browser, and the
way to do that is a tool. No change under `src/`.

- **Verified by looking.** The product name is 23 characters where the old one had 10, in a 248 px sidebar. I could not see it in 0.10.34, so
  I made the CSS tolerant and said so. A real browser is obtainable here (the portable `ungoogled-chromium` 155.0.8059.84-1 from GitHub
  releases; **its sha256 matched the digest GitHub shows for that asset** before it was run, and it only ever loaded the app's own localhost
  page). Result: at 1280 px the wordmark `Function_2_C_Decompiler`, with `Decompiler` in green, sits inside the sidebar with room to spare; at 420 px
  the narrow header shows the menu button, the logo and the whole name on one line. Nothing overflows or wraps. The screenshots are kept in
  `maintenance/baseline/ui/`.
- New `maintenance/tools/screenshot_ui.py`: starts the app on a free port with a throwaway home and updates off, loads it headless at both widths,
  writes `desktop.png` and `phone.png`, and stops the app by its process id. Needs `CHROME=<a Chromium binary>`; a browser is not a dependency.
  Tests (4 in `test_maint_screenshot_tool.py`): the command it builds and its two widths, a polite refusal without a browser, and, only when
  `CHROME` is set, a real run that takes both screenshots and leaves no app process behind. All four pass here with the browser; three pass
  without it.
- Still showing the old name, found by looking at it: the README banner image (`.github/assets/banner-light.png`) shows the wordmark
  `decomp.wtf` and upstream's tagline "What the function?" beside the README's new alt text. It is artwork, so replacing it is your call; the
  documents now say exactly that instead of "banner images".
- Two stale statements in the plan corrected (the rebrand was still listed as an open decision, and the tools table in this folder's README missed
  three tools).
- Nothing for users to do.

## [0.10.36] - 2026-10-21

**Fix, CI.** The rename tool and its tests work in an unpacked zip. Found by the cold-start check of the 0.10.35 zip; **that zip had the
defect** (two tests fail when the suite is run from it), and this version replaces it. No change under `src/`.

- The problem: `maintenance/tools/rename_product.py` listed files with `git ls-files`, which exits 128 ("not a git repository") in an
  unpacked zip. So `test_no_covered_file_still_has_the_old_name_outside_a_protected_span` and
  `test_every_credit_link_to_the_original_project_is_intact_and_none_is_damaged` errored for anyone who unzipped the delivery and ran the
  suite. (They had passed in my working tree and in every run, which is why only the cold start from the actual zip showed it.)
- A quieter variant, fixed with it: unpacked *inside another git repository* (say, copied into a clone before committing), `git ls-files`
  succeeds and names nothing for these untracked files, and the checks would then **pass over zero files**. The file list now falls back to
  walking the folder when git cannot answer, or answers with nothing under `src/`, and a test asserts it is never empty.
- Tests: 3 new in `test_maint_naming.py` (2 failed before): the list works without git and has the same scope as with it; it is never empty when
  git lists nothing here; the checks look at a real number of files. Also run in a copy made like the zip, with the real interpreter: 32 passed.
- **CI now proves it every time:** a step in the `checks` job runs `maintenance/tests` from an unpacked `git archive HEAD`, which has no
  `.git`, in its own environment (`uv sync --locked`). Its commands were run here exactly as written, with `RUNNER_TEMP` set as GitHub sets
  it: 272 passed, 2 skipped, no `.git`. `actionlint` is clean, and the workflow guard test requires the step. `CLAUDE.md` gains the rule: tests and
  tools must work in an unpacked zip.
- Verified: **whole suite with every tool: 485 passed, 0 failed, 52 skipped (537 items)**; test by test, nothing that passed in run H fails and nothing is gone, and the 3 new tests pass.
  The bare-machine CI commands: 391 passed, 146 skipped, 0 failed. The delivered zip was then unpacked fresh and its whole suite, run from there, passes.
- `maintenance/patches/`: regenerated, 30 patches (0.10.7 to 0.10.36).
- Nothing for users to do.

## [0.10.35] - 2026-10-21

**Docs.** Status, the final measurements for this pass, and the patch set. No change to the application.

- **Run H** in `maintenance/baseline/`: the maintained code at 0.10.34, measured the same way: **482 passed, 0 failed, 52 skipped
  (534 items)** with every free tool and `bwrap`. Test by test, nothing that passed in upstream's run C or in run G fails; against G,
  29 items are new (the naming tests, all pass) and none is gone. The bare-machine CI commands: 388 passed, 146 skipped, 0 failed in 14 s; `actionlint` on
  the workflow: clean.
- `MAINTENANCE_PLAN.md`: status as of this version (item 1.1 is done, with the named exceptions). `README.md` (this folder's index) and the
  patches README are updated.
- `maintenance/patches/`: regenerated, 29 patches (0.10.7 to 0.10.35).
- Nothing for users to do.

## [0.10.34] - 2026-10-21

**Rename.** The product is called **Function_2_C_Decompiler** wherever a person reads it (owner's decision). Its identifiers, and the
original project's own name, are left exactly as they were. (Plan item 1.1, the staged rebrand.) 64 files changed, 715 insertions, 377 deletions.

- Why this was not a find-and-replace: the string `decomp.wtf` appeared in about 700 places and they were three different things: **the product's
  name** (renamed), **identifiers existing projects and installs depend on** (kept), and **the name of the original project** wherever this fork
  credits it (kept). The new `maintenance/tools/rename_product.py` does the renaming with the other two protected (dry run by default, a
  self-check that refuses to run if its protection ever damages what it protects). It changed 352 lines in 54 files: the app, the GUI and its
  page title and wordmark, CLI help and messages, agent prompts, the MCP server's title, generated READMEs and commit messages, installer text,
  the plugin and its skill, the README.
- **Kept on purpose** (pinned by tests): the project manifest `.decomp.wtf.json`; the `.decomp-wtf/` folder and `decomp-wtf` git branch the app
  creates in forks; the WSL distro, Docker container, `/etc/decomp-wtf-runtime` and systemd unit names; the Windows task and shortcut file names; the
  `/health` answer `"app": "decomp-wtf"` that processes recognise each other by; the browser `localStorage` keys (renaming resets everyone's saved
  settings); the logger name; the plugin and marketplace name. The package stays `decompnet` and the command `decomp`. See ARCHITECTURE section 12.
- Things a rename tool would have broken, found by reviewing its output before applying it (I reviewed all of it in two passes):
  1. **The original author's own notice** in the README ("I've decided to stop working on decomp.wtf and archive it") would have become Sam Wolfs
     announcing the end of *this* project in the new name. Protected, and a test pins his words.
  2. **A credit link would have been rewritten into a dead one**: my first protection pattern covered `[decomp.wtf](https://github.com/i12bp8` but
     not the `/decomp.wtf)` after it, so the upstream URL would have become `.../i12bp8/Function_2_C_Decompiler`. Fixed, with a built-in check
     and a test that no upstream URL is damaged.
  3. **Demo ROM credits**: `projects/demo-psx/build.py` writes `b"Demo Quest PS1 - made for decomp.wtf".ljust(40)` into a 40-byte header field. The
     new name makes it 49 bytes, and `ljust` does not truncate, so it would **overflow the field and corrupt the demo executable**. `projects/` is
     out of the tool's scope, and a test fails if any padded literal is longer than its width.
  4. "The decomp.wtf website" in `install.sh` means upstream's *domain*, not this product. Protected.
- **Git identity.** The app signed commits it makes (when git has no identity) as `decomp.wtf <noreply@decomp.wtf>`: an address at a domain this fork does
  not own, written into history people may publish. Now `Function_2_C_Decompiler <noreply@function-2-c-decompiler.invalid>` (`.invalid` can never
  resolve, RFC 2606), defined once in the package (`PRODUCT`, `NOREPLY_EMAIL`) and used by all three places. A real commit in a repo with no git identity
  shows it.
- The wordmark was split across markup (`decomp<b>.wtf</b>`, in two places), which no text search finds; it is now `Function_2_C_<b>Decompiler</b>`.
  **Layout: not viewed in a browser** (none was available). The name is 23 characters where it was 10 and the sidebar is 248 px, so `.brand` now
  has smaller type (13 px), `min-width: 0` and `overflow-wrap`; please look at the sidebar once. Still showing the old name: the README's banner
  images (they are pictures) and the demo ROMs' embedded credit.
- Verified on the real app: it prints `Function_2_C_Decompiler 0.10.34 on http://127.0.0.1:...`, serves a page whose title, both wordmarks and labels
  carry the new name with no old name left (apart from the credit links), and `/health` still answers `"app": "decomp-wtf"`.
- Tests: 29 in `maintenance/tests/test_maint_naming.py` (the product name, **eighteen identifiers that must not change**, the author's notice, credit
  links, the git identity, the wordmark, the demo-ROM field widths, and that re-running the tool changes nothing). One upstream test asserted the exact
  text of a message that contains the name (`test_toolchains`), so its expected string moved with the message; seven of my own tests did the same.
  **Whole suite with every tool: 481 passed and the changelog test this entry satisfies, 52 skipped, 0 failed**; test by test, nothing that passed in
  upstream's baseline or in run G fails, nothing is gone, and the 29 new tests pass.
- Not covered by the tool, on purpose: `maintenance/` (history and documentation about upstream, so the changelog keeps calling upstream's product by
  the name it had), the PowerShell installers (frozen), `tests/`.
- Nothing for users to do: the command is still `decomp`, and nothing on disk was renamed.

## [0.10.33] - 2026-10-21

**Docs.** The hash-only mode is recorded as no longer functional. The owner decided to leave it in place. No behavior change.

- Decision (owner): leave hash-only projects where they are, and note that they no longer work as a feature. They were the contributor
  side of the retired hosted network (the coordinator kept a one-way fingerprint and the contributor worked against their own copy
  with client tools); those tools were deleted in 0.10.25, and nothing in the app creates or serves such a project.
- A comment on `Network._hash_only` says so where a maintainer will meet it. `ARCHITECTURE.md` section 8 and the plan record the
  decision. The code paths and their tests stay (the 0.10.21 matching-integrity fixes cover them), and so does the unused
  `registrations` and `jobs` schema in `store.py`.
- Nothing for users to do.

## [0.10.32] - 2026-10-21

**Docs.** Status, the final measurements for this pass, and the patch set. No change to the application.

- **Run G** in `maintenance/baseline/`: the maintained code at 0.10.31, measured the same way: **453 passed, 0 failed, 52 skipped
  (505 items)** with every free tool and `bwrap`. Test by test, nothing that passed in upstream's run C or in run F fails; against F,
  24 items are new (the schema tests, all pass) and none is gone. The bare-machine CI commands: 359 passed, 146 skipped, 0 failed in 15 s.
- `MAINTENANCE_PLAN.md`: status as of this version. Phase 2 now also includes the schema versioning; what is left is refactors (only with
  coverage, and only if you want them) and your decision on the hash-only mode. `CLAUDE.md`: do not change the database format without
  raising `SCHEMA_VERSION` and a test from the version before.
- `maintenance/patches/`: regenerated, 26 patches (0.10.7 to 0.10.32).
- Nothing for users to do.

## [0.10.31] - 2026-10-21

**Fix, Test.** The database format is versioned, an old database is backed up before its first migration, and a database from a
newer version is refused untouched. (Plan Phase 2: schema migrations.) Touches `src/decompnet/store.py` and one `try` in
`src/decompnet/app/cli.py`; the migration steps themselves are unchanged and only moved into `Store._migrate`.

- The problem: upstream wrote `PRAGMA user_version` = 0 into every database and migrated by adding columns in place. Code therefore
  could not tell a database written by a newer version from one it knew, and **opened it anyway and rewrote its file**
  (shown by hand with the previous `store.py`: a version-99 database opened without complaint and the file changed). And the first
  migration of an old database runs `UPDATE` and `DELETE` statements on real work with no copy kept.
- Now: `SCHEMA_VERSION = 1` (0 = never stamped: upstream, or this fork before this version). **A newer database is refused before
  anything touches the file** (switching to WAL rewrites the header, so the check comes first) with "was written by a newer
  decomp.wtf: its database format is version N, and this one understands up to 1. Update decomp.wtf, or use a different database.
  The file has not been touched." The file is byte for byte unchanged, with no `-wal`, `-shm` or backup beside it. `decomp` shows that
  as one `error:` line and exits 1, not a traceback.
- **An older database is copied first**, to `<file>.bak-v<its version>` (so `decomp.db.bak-v0`) in the same folder, using SQLite's
  backup API (a consistent snapshot even mid-write), written under a temporary name and renamed so a copy that dies midway never
  looks complete. An existing backup is never overwritten. A new or empty database gets none. The copy holds exactly the same rows
  (not the same bytes: the backup API rewrites pages); restoring it is renaming it back, and it opens. **It is as large as the
  database, once; delete it when you are satisfied.**
- Migrations are unchanged and still repeatable, so one cut short finishes on the next open (tested).
- Fixture: `maintenance/tests/fixtures/db-0.10.6.sqlite`, a **real database written by upstream 0.10.6's own code** (the untouched
  `upstream-0.10.6` tree: 13 functions, 1 matched, an agent, attempts, notes, events, two header versions; `user_version` 0), with the
  generator and instructions beside it. No personal data.
- Tests: 24 in `maintenance/tests/test_maint_schema.py`. An upstream database opens, migrates and **keeps every row and column it
  had**; the backup is complete, passes `integrity_check` and restores; a failed backup stops the migration and leaves nothing that
  looks complete; each of the **eleven column migrations** works on a table that already holds rows and gives existing rows their
  default; the one-time recount of `abandons` runs once and is not repeated; a half-finished migration completes; and the app, through
  the real `Network` class, can register an agent against the migrated upstream database and claim a function, with the function upstream
  matched still matched. Verified by hand: the real `decomp` command against a version-42 database prints the error and exits 1.
  **Whole suite with every tool: 449 passed and the changelog test this entry satisfies, 0 failed**; test by test, nothing dropped, the 24
  new tests pass, and nothing regressed (three tests show as skipped only because the run started from a cleaned tree).
- **Reversible, verified:** a database stamped by this version opens and works in upstream's own 0.10.6 (it does not read the version).
- One thing you will notice: the first time an existing database is opened, `decomp.db.bak-v0` appears beside it in `~/Decomp/.decomp/`.
- Not covered: two programs opening an old database at the same instant during its first migration (not a case this app creates).
- Nothing for users to do.

## [0.10.30] - 2026-10-21

**Docs.** Status, the final measurements for this pass, and the patch set. No change to the application.

- **Run F** in `maintenance/baseline/`: the maintained code at 0.10.29, measured the same way: **429 passed, 0 failed, 52 skipped
  (481 items)** with every free tool and `bwrap`. Test by test, nothing that passed in upstream's run C or in run E fails;
  against E, 58 items are new (all pass) and 6 are gone, exactly the six legacy tests deleted in 0.10.25. The bare-machine CI
  commands: 335 passed, 146 skipped, 0 failed in 13 s; `actionlint` on the workflow: clean.
- `MAINTENANCE_PLAN.md`: status as of this version (Phase 2 now includes the matching-integrity tests, the legacy-layer deletion,
  the luvdis guard and the exception audit; still open: schema migrations, refactors, and your decision on the now client-less
  hash-only mode). `CLAUDE.md`: two more things not to do (a silent broad `except`, an unreachable module), each with the test
  that fails.
- `maintenance/patches/`: regenerated, 24 patches (0.10.7 to 0.10.30).
- Nothing for users to do.

## [0.10.29] - 2026-10-21

**Fix, Test.** No broad `except` can make a bug invisible any more. The audit of the inherited `except Exception` sites (plan
Phase 2). Behavior is unchanged: the same values are returned and the same errors are tolerated; what is added is a record.

- The audit: **30 broad handlers** (25 `except Exception`, and 5 `except BaseException` that clean up and re-raise). **None sits
  on a path that can produce a false match or corrupt state**: the code that judges and links a match (`scoring`, `elfobj`,
  `network`, `compiler`, `project`, `rom/match*.py`) has no broad handler at all, and the database wrapper rolls back and
  re-raises. Seven handlers re-raise, ten report through the exception or the GUI, and **thirteen swallowed the error
  without a trace** (7 + 10 + 13 = 30, counted by the same classifier the policy test uses; afterwards: 7 re-raise, 11 report,
  8 log, and the 4 allowlisted stay silent).
- Nine of those thirteen now log through the `decomp.wtf` logger (which the app writes to its log file), with the traceback:
  `agents.py` (three, in `_prepare`: twins and the permuter, the start-files check, starting files), `engine.py` (the twin
  hint, and **the autopilot's per-function handler**, where a crash such as the x86 one fixed in 0.10.22 would have shown only
  as one more function counted "fail"), `forkengine.py` (the background link, the twin hint, the data index), and
  `twins.py` (info level: an unreadable object means a missed free match, never a wrong one).
- The other four stay silent on purpose and are listed, each with its reason, in
  `maintenance/tests/test_maint_exception_policy.py`: a network blip while waiting for a room's host, releasing a claim in a room
  as an agent stops, `literals.py`'s deliberate "no verdict rather than a wrong one", and failing to open a browser on a server.
- Tests, 5 in `test_maint_exception_policy.py` (3 failed before): **a policy test over the whole source tree** that fails when
  anyone adds a broad handler that neither re-raises, reports, nor logs, or leaves a stale allowlist entry; a test that the
  judging and matching code stays free of broad handlers; and two that a failing twin lookup still returns an empty hint
  and now leaves a traceback.
- Verified: **whole suite with every tool: 428 passed and the changelog test this entry satisfies, 52 skipped, 0 failed**; test
  by test against the last full run, nothing dropped, the 32 new tests (added in 0.10.26 to 0.10.29) all pass, nothing regressed.
- Not changed: an unused import (`AUTO_NAME` in `engine.py`) that was already there and that CI's rule set (serious errors only)
  does not cover; fixing unrelated style would mix a refactor into this change.
- Nothing for users to do. If an agent helper or the autopilot misbehaves, the app's log now says why.

## [0.10.28] - 2026-10-21

**Test, Docs.** A guard for the git-installed tools' pins, and a correction to a claim I got wrong. No change to the application.

- **Correction.** The 0.10.18 entry said `m2c` is pinned by a 10-character commit id. That was false: the registry pins `m2c` to
  the full 40-character commit `708d2d2cb2698f091a92492b328f73b24209f72d`, exactly as it pins `luvdis`. I had read the installer's
  progress line, which prints `tc.commit[:10]`. The entry now carries a bracketed correction in place (the text is not rewritten
  silently), and no other document repeated the claim (searched).
- `maintenance/tests/test_maint_toolchain_check.py`: `test_every_tool_installed_from_git_is_pinned_to_one_full_commit`. `m2c` and
  `luvdis` are installed from a git commit rather than a hashed archive, so the commit id is the pin, and a branch name or an
  abbreviated id would not be one (a branch moves; an abbreviation can become ambiguous). Both pass today; the test is a guard
  against a future registry edit, not a fix, so there was no failing state to show.
- Also fixed: a grammar slip in the plan's Phase 2 status row from 0.10.27.
- Nothing for users to do.

## [0.10.27] - 2026-10-21

**Fix.** The luvdis stack fix refuses a luvdis it was not written for, instead of silently doing nothing. (Plan Phase 2:
`luvdis_run.py`.) Touches only `src/decompnet/rom/luvdis_run.py`.

- The problem: the GBA disassembler is run through a script that rewrites a piece of luvdis's source (`source.replace(PUSH,
  SAFE_PUSH, 1)`) to fix a stack emulation bug. If luvdis's code were ever different, the replace changed nothing and the
  script went on with the unpatched program. **Shown by hand against a luvdis that lacks the code: it printed "LUVDIS RAN,
  UNPATCHED" and exited 0**, so the crash it exists to prevent would have returned without any sign that the fix was missing.
- The fix: `patched(source)` insists on finding the code to replace exactly once. Otherwise it exits 1 with "expected the stack
  code it fixes exactly once in luvdis/analyze.py, found it N times. This is not the luvdis commit decomp.wtf pins
  (toolchains.toml), or luvdis has fixed the bug itself: update luvdis_run.py together with that pin." The GBA importer already
  shows the end of a luvdis failure to the user, so the message is seen.
- The plan also said to pin the luvdis version. It already was: a full 40-character commit in `toolchains.toml`
  (`ec3a4e3e...`), and a test now checks it stays one.
- Found while testing: the docstring understates the bug. With the original code a stack pointer of `-1` does not raise, because
  Python's negative indexing **silently overwrites the last word of the stack**; only below `-len(stack)` does it raise
  `IndexError`. So the fix is a correctness fix, not only a crash fix. A test pins both behaviors.
- Verified: 16 tests in `maintenance/tests/test_maint_luvdis_patch.py` (5 failed before): against the **real pinned luvdis**
  (installed with `decomp toolchain install luvdis`) the code to fix occurs exactly once and the patched source compiles;
  the three kinds of mismatch (absent, already fixed, twice) are refused; the script run end to end against a different luvdis
  stops with exit 1 and does not run luvdis; the patched luvdis starts from the script in its own environment; and the
  replacement code does what its docstring says for every stack pointer below zero, and is identical to the original for a normal push.
- Not verified: a full disassembly of a real GBA ROM, which needs `agbcc` and the Arm GNU toolchain to build one (hosts this
  sandbox cannot reach). Run `tests/test_gba.py` on your machine.
- Nothing for users to do.

## [0.10.26] - 2026-10-21

**Security.** What the app writes into other people's projects points at this fork, not at upstream's website. Closes the
last item the 0.10.17 and 0.10.25 entries listed as not done.

- The problem: an exported decompilation is handed to strangers, and its generated `build.py` says, when decomp.wtf is missing,
  **"install decomp.wtf first (https://decomp.wtf)"**, an instruction that sends the reader to the website of a different project,
  which serves upstream's installer. The exported READMEs said "started with decomp.wtf" with the same link and "needs decomp.wtf
  installed" with no source at all. Nine lines in six generator files.
- The fix: `decompnet.HOME_URL` (this fork's repository) and `decompnet.UPSTREAM_URL` (the original, as a credit) in
  `src/decompnet/__init__.py`. The exported READMEs (`rom/export.py`, `rom/export_gba.py`) and the fork-mode scratch READMEs
  (`forks/scratch_dtk.py`, `scratch_dsd.py`) use the constant, and now say *where* to get the tool ("needs decomp.wtf installed
  from <this fork's URL>"). The two build scripts (`rom/export_build.py`, `export_gba_build.py`) are copied into a project and
  run where `decompnet` cannot be imported, which is exactly when their message appears, so the URL is spelled out there; a
  test fails if the literal and the constant ever differ.
- Tests: 10 in `maintenance/tests/test_maint_generated_links.py` (all failed before). They cover the constants; a scan that no
  shipped source file contains `https://decomp.wtf`; both generated READMEs; the fork-mode READMEs; and **the build scripts run for
  real** under a system Python that does not have this package, in a folder laid out like an export (a `build.json` beside the
  script, which the script reads before it checks for the tool: my first version of the test skipped that and failed for the
  wrong reason, which is why it was rewritten).
- Verified: the real messages, from a faithful project folder, now read "install decomp.wtf first
  (https://github.com/FlyPhantomFly/Function_2_C_Decompiler)" (they read the old address before); the upstream tests that run real
  exports, builds and scratch projects pass (36 passed, 21 skipped for compilers and platforms this sandbox lacks).
- Not changed: the *name* "decomp.wtf" in commit messages and generated text ("Edited by X with decomp.wtf"). That is the staged
  rebrand (plan item 1.1): a name, not a link or an instruction.
- Nothing for users to do. Projects exported earlier keep upstream's text in their own `build.py` and README.

## [0.10.25] - 2026-10-21

**Removal.** The retired hosted-network layer is deleted. The owner decided to delete it (plan Phase 2, option (a)). 54 files
changed, 4,245 lines deleted and 200 added (the additions are tests, edits and documentation).

- What went, after an AST import graph (including imports inside functions, and a check for dynamic imports) showed that
  nothing under `app/` reaches it: `src/decompnet/{server,cli,registration,jobs,public,upstream,local}.py` (881 lines: the
  coordinator's HTTP and MCP server, the `decompnet` command, Turnstile signup, donated-compute jobs, public pages, the per-match
  git export, hash-only contributor tools); `site-redirect/`; and the website under `site/` (34 files: pages, the simulation, fonts,
  Cloudflare and Node packaging, build tools, and upstream's legal and privacy pages, which named upstream's operator and contact
  address and described *his* website). The `decompnet` console script is gone from `pyproject.toml`; `decomp` is the only one.
- Also removed: the volunteer half of `permuter.py` (`LocalScorer`, `search`, `_api`, `worker`: HTTP calls to a coordinator, a
  live file whose dead half the import graph cannot see), 239 lines to 130. The mutation helpers the app's local permuter uses stay.
- What stays on purpose: `network.py`, `policy.py`, `project.py` (the core the app builds on), the installers and container files
  in `site/public/`, and the files the import graph cannot see but that are used (scripts the exporter copies into generated
  projects, `luvdis_run.py` run as a subprocess, the DS template's tools). Two leftovers are named, not hidden: **hash-only
  projects** still exist in `network.py` and `project.py` and are tested, but nothing can create one from the app now; and the
  unused `registrations` and `jobs` tables stay in `store.py` so existing databases keep working.
- Fixed on the way: two messages in `network.py` told agents and users to run `decompnet local asm` and `decompnet local diff`,
  commands that no longer exist; they now say plainly that a hash-only project can only answer match or no match.
  `tests/test_phase23.py` keeps its three core tests (reputation gating, hash-only import and match, per-unit headers); its
  helper now creates the untrusted agent with the same `register_agent` call the deleted `Registrar` made. `tests/test_http.py`
  went whole; it tested only the deleted server.
- Dependencies: no declared dependency became unused (checked by import scan; `splat64`, `spimdisasm` and `ninja` are run as
  tools, not imported). The deleted modules' only third-party imports were `anyio`, `starlette` and `mcp`, which the app still uses.
- Tests: 14 in `maintenance/tests/test_maint_legacy_removed.py` (12 failed before), which pin the end state and **fail if an
  orphaned module ever appears again** (every module must be reachable from the app or be a listed script), if a hosted-service
  endpoint returns to the code, if any instruction names a deleted subcommand, or if the permuter grows network code.
  **Whole suite with every tool: 396 passed and the changelog test this entry satisfies, 52 skipped, 0 failed.** Test by test
  against the previous full run, the only items that disappeared are the six legacy tests (two in `test_http.py`, four in
  `test_phase23.py`), the 26 new ones pass (12 from 0.10.24, 14 here), and nothing that passed regressed.
- Documentation: `ARCHITECTURE.md` section 8 describes what was removed and what was kept; section 9 gains an **inventory of the
  hosts the code can contact**, read from the source (not captured traffic), replacing what upstream's privacy page said. Notably the
  app does not contact `decomp.dev` at runtime. The plan, `CLAUDE.md` and the README layout table are updated.
- Not done: generated export files and the export build scripts still link to `decomp.wtf` as text (next version).
- Nothing for users to do: `decomp` is unchanged. Anyone who used `decompnet serve` or its moderation commands should keep upstream's
  tag `upstream-0.10.6`.

## [0.10.24] - 2026-10-21

**Tooling.** `decomp toolchain list | install ID | path ID`, ported from the hosted-network CLI so that CLI can be deleted next.
First step of the legacy-layer removal the owner decided on; no code is deleted in this version.

- Why first: `decompnet toolchain ...` was the only command line way to install or find one specific pinned compiler, and the
  only way to install a proprietary one (`--accept-license`); `decomp setup` installs just the free default set. The old
  command was also named in runtime messages: `toolchains.require` told a user missing a compiler to run it, and so did
  `README.md`, `projects/demo-gc` and `demo-ds` build scripts, `seeds.py`, the registry's comments and several test skip
  messages. Deleting the old CLI first would have left all of them pointing at a command that does not exist.
- `app/cli.py`: new `toolchain` subcommand with `list`, `install ID [--accept-license] [--force]` and `path ID`, with the same
  behavior and output as before (clean `error: ...` on stderr and exit 1 for an unknown id, a missing toolchain or a refused
  license). Every reference above now says `decomp toolchain ...`, including `maintenance/baseline/setup-test-env.sh` and
  `maintenance/CLAUDE.md`. The old `decompnet toolchain` still works until the next version.
- Tests: 12 in `maintenance/tests/test_maint_toolchain_cli.py` (11 failed before): list and installed state, clean errors, the
  flags reaching `install`, **a proprietary compiler is never installed without `--accept-license` and nothing is downloaded
  before that is checked** (all four: `ido-7.1`, `ido-5.3`, `mwcc`, `mwccarm`), and a scan that fails if any file still tells
  anyone to run the old command. Real runs: `list`, idempotent `install`, `path`, the license refusal (exit 1), and the
  rewritten setup script, which now stops only at the zlib download this sandbox cannot reach.
- Nothing for users to do beyond using `decomp toolchain` instead of `decompnet toolchain`.

## [0.10.23] - 2026-10-21

**Docs.** Status, the final measurements for this pass, and the patch set. No change to the application.

- **Run E** in `maintenance/baseline/`: the maintained code at 0.10.22, measured the same way as the upstream baseline: **377
  passed, 0 failed, 52 skipped (429 items)** with every free tool and `bwrap`. Test by test, nothing that passed in
  upstream's run C or in run D fails, 64 items are new and pass, and nothing is xfailed. The bare-machine CI commands:
  284 passed, 145 skipped, 0 failed in 16 s.
- `MAINTENANCE_PLAN.md`: Phase 2 is marked started, with what is done (the matching-integrity tests, which found and fixed
  two defects in the core) and what is open (the legacy layer decision, `luvdis_run.py`, the `except Exception` audit,
  schema migrations, refactors). `CLAUDE.md`: invariant 1 notes its guard and the rule to decide a match with `same_as`.
- `maintenance/patches/`: regenerated, 17 patches (0.10.7 to 0.10.23).
- Nothing for users to do.

## [0.10.22] - 2026-10-21

**Fix.** A relocation inside bytes capstone cannot decode no longer crashes scoring on x86 and x86-64. Fixes defect 2 from
0.10.20. Touches `scoring.py` (review-first), as one self-contained version.

- The problem: capstone's SKIPDATA mode turns undecodable bytes into pseudo-instructions (`id == 0`) with no operand
  details. `scoring._symbolize` read `ins.disp_size` on them whenever a relocation fell inside one, which raises
  `CsError`, so `diff(f, f)` itself failed and the function could never be scored. Minimal case: `86 0d` (a truncated
  instruction) with a relocation at offset 1. It failed closed (no false match) and affected only x86 and x86-64; the
  MIPS, PPC, ARM and Thumb paths never read those details (tested). It would bite wherever x86 code embeds data with
  relocations, such as jump tables in `.text`.
- The fix: one condition. The x86 detail-reading branch of `_symbolize` now requires `ins.id`; a placeholder falls
  through to the generic symbolization the other architectures use, so the listing shows `.byte <a+0x1>` for the byte the
  relocation covers. Instructions that decode are untouched (`id` is non-zero), so nothing changes for real code.
- Verified: the xfail test now passes and its marker is removed; a control shows such a function still matches only itself
  (a different symbol or byte scores > 0); the 600-pair random sweep, which tolerated these crashes in 0.10.20, is now
  strict and passes; the other four architectures are tested explicitly. 184 tests pass across the maintenance tests and
  the x86 network suites; ruff is clean on the touched files including unused names.
- Nothing for users to do.

## [0.10.21] - 2026-10-21

**Security (correctness of the core).** A function is only a match for the function it really is. Fixes defect 1 from
0.10.20. This touches `scoring.py`, `elfobj.py` and `network.py`, which are on the review-first list: it is one self-contained
version so that it can be reviewed, or reverted, on its own.

- The problem: `fingerprint()` hashes the masked code and the relocation list as one unframed stream, and three places
  decided "match" by fingerprint equality alone, so a longer function with no relocations, whose tail spelled out the
  relocations' text, was credited as a match: `compile_and_diff` answered `MATCH! ... byte-identical to the target`, the
  hash-only path credited it, and the header re-check called it "still matching" (all three demonstrated in 0.10.20).
- The fix: new `FunctionObj.same_as(other)` compares the masked code and the sorted relocation keys directly, and
  `scoring.diff` uses it. The two hash-only comparisons in `network.py` (crediting a compile, and the header re-check)
  keep the fingerprint and also require the candidate's length to equal the `size` stored with it; the header re-check
  uses `same_as` where the target is stored. **A legitimate match can never be rejected by this:** equal masked code and
  equal relocations have equal length by definition, and the stored size is `len(code)` of the target (`project.py`). The
  fingerprint algorithm and every stored fingerprint are unchanged, so no migration and no invalidated data.
- Verified: the four tests that failed in 0.10.20 pass (their `xfail` markers are removed in this change, as strict xfail
  requires), with the three controls beside them. **Whole suite with every tool: 372 passed, 55 skipped, 1 xfailed (defect
  2), 0 failed. Test by test against the previous full run: nothing that passed fails, 63 items added, none dropped.**
- Still true, and pinned by `test_known_limitation_the_fingerprint_alone_cannot_tell_these_two_functions_apart`: the
  fingerprint by itself remains ambiguous, so any new code that has both functions must use `same_as`, and code that has
  only a stored fingerprint must also check the size. A reframed fingerprint would fix it at the root but invalidates
  stored fingerprints (hash-only projects, DBs), so it needs a versioned migration and is left as a decision for you.
- Nothing for users to do.

## [0.10.20] - 2026-10-21

**Test.** Matching-integrity tests for `scoring.py` and the three places a match is decided. They found two defects, which
are pinned as strict `xfail` tests and fixed in the next two versions. No change to the application. (Plan Phase 2.)

- `maintenance/tests/test_maint_scoring.py` (57 tests): a score of 0 happens **exactly** when the functions are the same,
  checked on 600 seeded random pairs against an oracle that does not use the hash; every kind of near miss costs exactly its
  documented penalty (1, 5, 10, 60, 100, 100) and keeps its order; the same instruction text in two encodings scores 1;
  relocation normalization is exact (**all 17 entries of the mask table, 2,176 single-bit flips: bits in a masked field are
  ignored, every other bit changes the fingerprint**); relocations cannot be traded for different ones (symbol, type, addend,
  position, missing, extra) or hide a neighbouring register or opcode bit (MIPS `lui`/`jal`, PPC `bl`); percentages never read
  100% before a match. On **real gcc output** (the demo's 13 functions): they match themselves, `-O0` never matches `-O2`, and
  **none of 1,212 bit flips in bytes outside relocations produced a match**, while changing the bytes a relocation fills in
  still matches. Needs `gcc`; the rest runs anywhere.
- `maintenance/tests/test_maint_match_integrity.py` (6 tests): for `scoring.diff`, the hash-only comparison and the header
  re-check in `network.py`, a control (a real solution is still credited) beside a forgery.
- **Defect 1, found (strict xfail, fixed in 0.10.21).** `FunctionObj.fingerprint()` hashes the masked code and the
  relocation list as one stream with no length or separator, so a longer function with no relocations whose bytes are the
  target's masked code followed by the text of its relocations has the same fingerprint. Demonstrated through the real
  code: `compile_and_diff` replied `MATCH! rng_next is byte-identical to the target`, the hash-only path credited it, and the
  header re-check reported nothing broken. Severity: low in practice, because C source compiled by the real toolchain cannot
  produce such bytes (the tests substitute the compiler's output); it is still a hole in the one invariant that matters.
- **Defect 2, found (strict xfail, fixed in 0.10.22).** On x86/x86-64, a relocation that falls inside bytes capstone cannot
  decode (e.g. a 2-byte truncated instruction `86 0d` with a relocation at offset 1) makes `scoring.disassemble` raise
  `CsError`, so `diff(f, f)` itself fails and the function can never be scored. It fails closed (no false match). MIPS, PPC,
  ARM and Thumb are not affected (tested). It matters where x86 code embeds data with relocations (jump tables in `.text`).
- Checked and fine: `percent_text` right up to the edge of 100; the mask table; the penalties.
- Not covered: the ROM-link verdict in `app/engine.py` (it compares real bytes in the linked ROM, so it does not use the
  fingerprint), the `twins` fingerprint (grouping only), and `forks/` judging (objdiff).
- Nothing for users to do.

## [0.10.19] - 2026-10-21

**Docs.** Status, the final measurements, and the patch set. No change to the application.

- `maintenance/MAINTENANCE_PLAN.md`: a status table (what is done, in which version, what is left) and "your next steps";
  the fork-name decision is recorded as made. It says plainly what is **not** done: the product-name rebrand, Phase 2
  (the scoring property tests are the recommended next piece of work) and the legacy layer, and CI having never run on
  GitHub. `maintenance/CLAUDE.md` gains the installer/plugin invariant and the checker command;
  `maintenance/README.md` lists the new tool.
- `maintenance/baseline/`: **run D**, the maintained code measured the same way as upstream's runs A to C.
  With every free tool and `bwrap`: **310 passed, 55 skipped, 0 failed (365 items)**. Test by test against run C:
  nothing that passed there fails now, the one test that failed there passes, 95 of the 97 new tests pass and 2 skip
  (no PowerShell), and the one upstream test I renamed is accounted for. On a bare machine (the commands of CI's `checks`
  job): 220 passed, 145 skipped, 0 failed. What still skips is what needs compilers or platforms this sandbox lacks.
- `maintenance/patches/`: one `git am` patch per version, 0.10.7 to 0.10.19, and `tools/make_patches.sh` to regenerate
  them. Verified against your real repository: a clone of `FlyPhantomFly/Function_2_C_Decompiler` at `575b4a3` has the
  same tree hash as my import of upstream 0.10.6 (`f65de84`, 273 files), and `git am` of the patches onto it applies
  cleanly and produces a tree identical to this one (minus the patches folder). The commits are authored "Maintainer
  (Claude session)"; `maintenance/patches/README.md` shows how to re-author them as yourself.
- Nothing for users to do.

## [0.10.18] - 2026-10-21

**Tooling, CI.** A checker for the pinned compiler downloads. (Plan item 1.7.)

- `maintenance/tools/check_toolchains.py`: reads `src/decompnet/toolchains.toml` and (1) enforces the registry's rules
  (every download is https and has a 64-hex `sha256`), (2) checks every unique URL still exists (HEAD, falling back to a
  one-byte GET for hosts that refuse HEAD), (3) with `--verify`, downloads each file and compares its sha256 with the
  pin. Failures are classified: `dns` (this machine can't resolve the host, often only its network), `http` (a dead
  link), `sha` (the file changed under its pin), `timeout`, `tls`. Exit 1 on any failure.
- Why: every compiler this app runs comes from a third-party URL. Links rot, and `toolchains.install` accepts an entry
  with no hash and "pins it on first use", which would install unverified code. `install()` is not changed (it is on the
  review-first list and all 62 parts are pinned today); instead
  `maintenance/tests/test_maint_toolchain_check.py::test_every_download_in_the_real_registry_is_https_and_pinned_by_sha256`
  fails if anyone adds an unpinned or non-https entry.
- CI: a `toolchain-urls` job (nightly and on demand) runs it, `continue-on-error` until its first run on a runner shows
  whether hosts such as developer.arm.com answer a build server; delete that line then.
- Verified against the real registry, from the sandbox: 58 unique downloads in 23 toolchains, **52 resolve (all GitHub),
  0 rule violations, 0 dead links**; the 6 failures are all `dns`, on `archive.archlinux.org`, `snapshot.debian.org`,
  `developer.arm.com` and `files.decomp.dev`, which this sandbox cannot reach (run it on your machine to cover them).
  `--verify` on `gcc-2.7.2-kmc`, `gcc-2.7.2-psx`, `binutils-mips` and `objdiff-cli`: 14 real files downloaded, **all 14
  sha256 match their pins**. 7 tests, offline (a local HTTP server stands in for the hosts: live, 404, HEAD refused,
  file changed, unresolvable host, and the exit codes).
- Not covered: tools installed from a git revision instead of a hashed archive (`m2c`: pinned by a 10-character commit
  id), and the hosts above until run elsewhere. **[Correction, 0.10.28: wrong. `m2c` is pinned by a full 40-character commit,
  like `luvdis`; ten characters appear only in the installer's log line. The checker still does not cover git-installed
  tools, but a test now pins that their commits are full.]**
- Nothing for users to do.

## [0.10.17] - 2026-10-21

**Security.** The app's own links, the team-room page and the Claude Code plugin send people, and agents, to this fork
only. (Plan item 1.1, the live-app half.)

- **The plugin's skill told the AI agent to run `curl -fsSL https://decomp.wtf/install.sh | bash`** (and an `irm ... | iex`
  for PowerShell) when the decomp tools were missing. An agent follows such a line. `SKILL.md` now says: ask the user,
  then clone this repository and run `bash site/public/install.sh` from it (needs bubblewrap; on Windows, from a Linux
  shell in WSL 2), and never run an installer the user did not give it or fetch one from another address.
- `plugin.json` and `marketplace.json`: author/owner `PhantomThreads`, homepage and repository this fork. The plugin's
  own version moves 0.9.8 to 0.9.9 (both files) because its skill text changed and clients use that number to see
  updates. The names `decomp-wtf` stay, so `/plugin install decomp-wtf@decomp-wtf` still works with the marketplace
  added from this repository (README updated in 0.10.15).
- `static/app.js` and `static/index.html`: the bug-report and issue links go to this fork's issues; Settings shows
  "Source code" (this fork) and "Original project" (upstream's repository, a credit and the only upstream link left in
  the app). The row that linked to upstream's website is gone. `app/collab.py`: the team-room page's "Don't have the
  app?" link goes to this fork.
- Tests: 5 in `maintenance/tests/test_maint_links.py` (all failed before): no page links to `https://decomp.wtf`; exactly
  one upstream link, the credit; bug-report, source and join links go to this fork; the skill never pipes a download
  into a shell or names upstream; manifests agree on name, owner and version. `app.js` still parses (`node --check`);
  150 related tests pass (28 skipped for missing compilers).
- **Not changed, still open:** the legacy hosted-network layer. The old `decompnet` admin CLI (`src/decompnet/cli.py`)
  still prints an invitation line `curl .../network.sh | bash` built on `https://decomp.wtf`, and `server.py` builds
  that command. That is the retired hosted service, which the plan decides to delete or keep (Phase 2); do not send
  those printed lines to anyone meanwhile. Also not changed: the marketing site under `site/` and the many `decomp.wtf`
  product names in app text (the staged rebrand).
- Nothing for users to do; plugin users re-add the marketplace from this repository.

## [0.10.16] - 2026-10-21

**Security.** The updater never offers a downgrade. (Found while installing from a clone for real, after 0.10.15.)

- The problem: an install made from a clone records `channel = branch` and the clone's commit. If that commit was never
  pushed, GitHub answers 404 to the compare call, and `_check_branch` ignored that and offered the branch's newest
  commit as an update, whatever it contained. Demonstrated with real data: your repository's `main` is `575b4a3`, which
  is still upstream's untouched 0.10.6 (with the old, upstream-pointing updater). The previous updater, installed from
  an unpushed 0.10.15 tree, offered "update to 0.10.6" and a one-click install of that archive.
- The fix, in `src/decompnet/app/updates.py`: a branch commit is only an update if its `pyproject.toml` version can be
  read and is not older than the installed one. Commits at the same version still count (normal work between bumps),
  newer versions still count. Same demonstration on the fixed code: not offered.
- Tests: 5 added to `maintenance/tests/test_maint_updater.py` (3 failed before: unpushed install with older branch,
  older version with a known commit, unreadable version). `tests/test_updates.py::test_branch_update` stubbed the branch
  version as `0.10.0`, which is older than any version of this fork and so encoded the old behavior; its stub is now
  `99.0.0` and it still covers the update flow. 31 updater tests pass.
- Cost of the safe choice: a branch whose version line can't be fetched is never offered, until the fetch works.
- **Push this work to `main` before relying on it:** the app compares against your repository, and until its `main`
  holds this code, any installed copy is rightly told it is ahead.

## [0.10.15] - 2026-10-21

**Security.** The installers install this fork's code or nothing; the README no longer tells anyone to run upstream's.
(Plan item 1.1, the installers and the install instructions.)

- Before: the README's install commands (`curl ... decomp.wtf/install.sh | bash`, and the same from upstream's GitHub)
  ran upstream's installer, which, piped from curl, fetched upstream's wheel from the decomp.wtf website (falling back
  to upstream's GitHub tag); `--source branch:<name>` installed *upstream's* branch; `dev.sh` and `dev.ps1` piped
  upstream's installer into a shell; `install.ps1` downloaded scripts from decomp.wtf and ran them as root inside WSL;
  `docker-compose.yml` installed the `release` (upstream's) on first start. Even run from a checkout, `install.sh`
  recorded `--repo i12bp8/decomp.wtf`.
- `site/public/install.sh`: `REPO` is this fork's. The `release` source now refuses (this fork publishes no release and
  has no download site) with instructions, unless the user names a package with `DECOMP_WHEEL`. Run from a checkout it
  installs that checkout, as before, and fetches no code. `dev.sh` runs this fork's installer from this fork's
  GitHub. Messages no longer tell Linux users to run a PowerShell command from decomp.wtf.
- `install.ps1`, `dev.ps1`: refuse at the top, before any network call, saying why. Windows is not supported by this
  fork yet (plan: frozen). `docker-compose.yml`: `DECOMP_SOURCE: branch:main`, which installs this fork's main branch
  from GitHub on first start.
- `README.md`: a fork notice above upstream's own notice (kept as its author wrote it, including the request to use
  this only on games you own); the Install section is clone-and-run with the bubblewrap requirement; issue links, the
  Claude Code plugin line and the server and branch-testing instructions point at this fork. The two links left to
  upstream are credits to its repository.
- Verified: 14 tests in `maintenance/tests/test_maint_installers.py`, which run the real `install.sh` and `dev.sh` with
  recording stand-ins for `curl`, `uv` and `decomp` and assert on every call (12 failed before the change). The two
  PowerShell scripts were parsed with a real PowerShell 7.6.6 (downloaded and its sha256 checked against Microsoft's
  published file) and executed: both exit 1 at the guard; the parser was shown to reject a broken file. **The documented
  command was run for real** from a clone, with an isolated `HOME`: exit 0, installed `decompnet 0.10.14`, compilers
  downloaded from their pinned GitHub release URLs, `install.json` records this fork's repo, no proprietary license
  accepted.
- Not verified: the Docker route (no Docker here; checked by reading). Not changed: the marketing site under `site/`,
  the legacy hosted-network layer, and the many `decomp.wtf` names in app text (the staged rebrand, plan item 1.1).
- Users: install with the commands in the README. `curl ... | bash` no longer installs anything.

## [0.10.14] - 2026-10-21

**Docs.** Attribution and package metadata. (Plan item 1.3.)

- `LICENSE`: added `Copyright (c) 2026 PhantomThreads` under upstream's `Copyright (c) 2026 Sam Wolfs`. The original
  notice and the MIT permission text are unchanged and stay first, which is what the license requires of a fork.
- `pyproject.toml`: `maintainers = [PhantomThreads]` (the original author stays under `authors`); `Homepage` and
  `Source` now point at `github.com/FlyPhantomFly/Function_2_C_Decompiler`; a new `Upstream` link credits
  `github.com/i12bp8/decomp.wtf` (a credit, nothing downloads from it). The `decomp.wtf` website is not this fork's.
- Verified: 3 tests in `maintenance/tests/test_maint_attribution.py` (failed before); `uv lock --check` passes; a real
  wheel was built and its `METADATA` shows `Author: sam wolfs`, `Maintainer: PhantomThreads`, the three links and
  `License-File: LICENSE`.
- Not changed: the name "decomp.wtf" in code and text. It is upstream's brand, not covered by the MIT license, and
  replacing it is the staged rebrand (plan item 1.1), still open and separate from this change.
- Nothing for users to do.

## [0.10.13] - 2026-10-21

**CI.** GitHub Actions workflow `.github/workflows/ci.yml`. (Plan item 1.6.)

- `checks` (every push to `main` and every pull request, bare machine): `uv sync --locked`, `uv lock --check`,
  version agreement across the three places, `compileall` (including `site/` and `projects/`), `ruff` limited to
  syntax errors, undefined names and bad comparisons (`E9,F63,F7,F82`), then the whole test suite. Skips are listed with
  their reasons in the job summary and `junit.xml` is uploaded.
- `sandbox` (every push and pull request): installs bubblewrap, checks it can really create a sandbox, and runs the
  sandbox tests plus the tests that compile agent code inside it. **`continue-on-error: true` for now** (see below).
- `toolchains` (nightly, and on demand): runs `maintenance/baseline/setup-test-env.sh` (free toolchains, zlib source)
  and the whole suite with compilers.
- Supply chain: the three actions are pinned to full commit SHAs, each resolved from the repository, not typed from
  memory, and one release back for `setup-uv` (v10.2.0) and `upload-artifact` (v7.0.1) because the newest were under two
  weeks old. The token is read-only, there are no secrets, no `pull_request_target`, and checkout does not persist
  credentials. `maintenance/tests/test_maint_ci_workflow.py` (6 tests) fails if any of that is loosened.
- Why not the default `ruff` rules: they report 428 style findings in the inherited code, and reformatting it would
  mix a large refactor into this change. Revisit once the code is ours.
- Verified here: `actionlint` passes the workflow (exit 0) and rejects a deliberately broken one (exit 1), so the check is
  real; every command of `checks` ran in order on a machine with no `bwrap`, `lld`, `llvm-objcopy`, toolchains or
  zlib source, ending **188 passed, 143 skipped, 0 failed in 12 s**; the `sandbox` job's commands ran with `bwrap`
  (40 passed).
- **Not verified, because it cannot run outside GitHub:** the workflow itself on a runner. Specifically (1) whether the
  Ubuntu 24.04 runner allows bubblewrap to create namespaces after the `kernel.apparmor_restrict_unprivileged_userns=0`
  step, which is why `sandbox` may fail without failing the build until its first run shows otherwise; (2) the nightly
  job end to end (its script was run here; the runner was not). Look at the first runs and adjust.
- Nothing for users to do. To use it, push this tree to the repository and enable Actions.

## [0.10.12] - 2026-10-21

**Dependencies.** `mcp` is bounded to the 2.x API the app is built on. (Plan item 1.5, the bound.)

- `pyproject.toml`: `mcp>=2.3.0` became `mcp>=2.3.0,<3`. The app imports `mcp.server.mcpserver` and `mcp.Client`, which
  exist only in 2.x; with no ceiling, anything that installs without `uv.lock` could pick up a future 3.x.
- `uv.lock` regenerated with `uv lock`: the diff is the one specifier line, and `mcp` stays at 2.3.0. `uv lock --check`
  and `uv run --locked` pass.
- Tests: `maintenance/tests/test_maint_dependencies.py` (the bound excludes 3.0.0 and includes 2.3.0 to 2.99; the
  installed `mcp` satisfies it and has the modules the app imports). The bound test failed before the change.
- Nothing for users to do. Installing from the lock file is unchanged; `uv sync --locked` is still the way (CI will use it).

## [0.10.11] - 2026-10-21

**Security.** Agent-written C is no longer compiled outside the sandbox unless someone explicitly says so. (Plan item 1.4.)

- Before: `sandbox = "auto"` quietly became `"none"` when `bwrap` was not installed, leaving only `prlimit`. Shown live on
  the old code with `bwrap` removed: the compile ran as uid 0 and could read the host's `/etc/passwd`.
- Now, in `src/decompnet/compiler.py`: with no sandbox, `compile_source` returns a failed result and `run_in` raises
  `SandboxUnavailable`, both saying why and how to fix it (`sudo apt install bubblewrap`). Nothing is run.
  `compiler.sandbox_problem()` reports the same thing, and `decomp` prints it as a `WARNING:` at startup, before an
  agent spends tokens on compiles that cannot run.
- The ways to compile without `bwrap` are all explicit: `DECOMP_UNSAFE_NO_SANDBOX=1` (only `1`, `true` or `yes`
  count); a project that sets `sandbox = "none"` is refused the same way unless that is set; and upstream's own
  environments are left as designed, because there the machine is the boundary: a Linux marked by
  `/etc/decomp-wtf-runtime` (what upstream's `linux-base.sh` writes in its WSL distro and Docker image, which ship
  without `bwrap`) and any Docker container. A user's own general-purpose WSL distro is **not** exempt:
  `hostenv.runtime()` says "wsl" for any Linux that can see Windows, so it is not used as the signal.
- `trusted=True` does not buy a way around it. It only skips the source filter, and `export_build.py` /
  `export_gba_build.py` pass it for matched *agent-written* code. A test pins that.
- With `bwrap` present nothing changes, and the opt-out does not switch off a sandbox that is there.
- Tests: 21 new in `maintenance/tests/test_maint_sandbox.py`, including one that proves isolation (the compiler
  cannot see `/etc/passwd` inside `bwrap`, and can outside it). `tests/test_hostenv.py` simulates the marked Linux its
  docstring describes. `tests/conftest.py`: on a machine without `bwrap` the demo-code tests run with the opt-out set
  and the pytest header says so, so the suite behaves as before there.
- Verified with `bwrap` really removed: the startup banner shows the warning; through the real tool path an agent
  gets `COMPILE ERROR ... not compiled without a sandbox`; the full suite is 271 passed, 52 skipped, 0 failed. With
  `bwrap`: the compile-path test files and all maintenance tests, 94 passed.
- **Users on a machine without bubblewrap must install it**, or compiles stop. Not changed: if `bwrap` is installed but
  cannot create a namespace (some hardened kernels) every compile already fails closed with bwrap's own error, and it
  is not probed in advance; `bwrap` finds `prlimit` through the inherited `PATH`, so a `PATH` without `/usr/bin` also
  fails closed.

## [0.10.10] - 2026-10-21

**Security.** The updater reads from and installs from this fork's repository only. (Plan items 1.1 and 1.2, the
updater half.)

- Before: the updater looked at `i12bp8/decomp.wtf` and `https://decomp.wtf`, 20 seconds after launch and every 5
  minutes, on by default. An `install.json` written by upstream's installer pinned upstream's repo even if the
  constant changed. A copy of this fork would have offered to replace itself with upstream's code.
- Now, in `src/decompnet/app/updates.py`:
  - `REPO = "FlyPhantomFly/Function_2_C_Decompiler"` and `SITE = ""` (no release site yet; releases come from the
    repository's GitHub tags). An **empty `REPO` turns updates off entirely**: `check()` returns a `disabled` answer,
    nothing is contacted, `install()` and `Updater.apply()` refuse.
  - `installed()` always reports `REPO`, ignoring any repo recorded in `install.json`; `record()` never stores another.
  - `install()` refuses any package that is not under `https://github.com/<REPO>/archive/` (or `SITE/dl/` when a site is
    set), whatever `check()` produced. The version read from the network must look like a version, and a branch's
    commit id must be 40 hex characters, because both are put into the URL that gets installed.
  - The Windows and no-`uv` messages no longer tell users to run upstream's installer (`irm https://decomp.wtf/...`).
  - The `User-Agent` of the check no longer says `decomp.wtf`.
- `app/server.py`: the background watcher and the GUI endpoint honor "no update source".
  `app/cli.py`: `decomp update` says updates are off and exits 1 instead of printing "up to date"; the installers'
  `--repo` option is accepted and ignored.
- Verified: 18 new tests in `maintenance/tests/test_maint_updater.py` (16 failed before the change); the 8 tests in
  `tests/test_updates.py` were adapted to read `updates.REPO` / `updates.SITE` instead of hard-coding upstream's
  values and still pass. **Live check:** the real updater, against the real network, opens exactly one URL,
  `raw.githubusercontent.com/FlyPhantomFly/Function_2_C_Decompiler/main/site/public/install.sh`, and offers nothing
  (that file says 0.10.6, older than this build); with `REPO` empty it opens none.
- What this does not do: a copy already installed from *upstream's* installer still runs upstream's updater until it is
  replaced with this code. `site/public/install.sh`, `install.ps1` and the README's install commands still fetch
  upstream's wheel; the README and installers are a separate change. Updates stay manual-approval:
  `auto_update` is off by default and was not touched.
- Nothing for users to do. To switch updates off completely, set `REPO = ""` or `DECOMP_UPDATES=off`.

## [0.10.9] - 2026-10-21

**Test.** On a machine without the optional tools the suite now skips with a reason instead of failing or erroring.

- Measured goal: on a bare fresh clone (no toolchains, no `lld` or `llvm-objcopy`, no zlib source) the suite had
  2 failures and 1 error after 0.10.8; it now has **0 failed of 284 (143 passed, 141 skipped)**. With every free tool
  installed it is **231 passed, 53 skipped, 0 failed** (baseline C was 218 passed, 1 failed).
- New `maintenance/testgates.py`: one function, `demo_rom_problem(toolchain)`, that says what is missing for the demo
  ROM to be built (the toolchain, `ld.lld`, `llvm-objcopy`, zlib's source) and is used as the skip reason. It replaces
  the `ld.lld`-only checks in `test_rom`, `test_app_engine`, `test_collab`, `test_speed`, `test_psx` and `test_export`.
  The demo-ROM build scripts need `llvm-objcopy` and zlib's source, which the old checks never looked at.
- `test_app_server::test_the_api_agent_stays_within_a_small_local_context` gets the `@needs_demo` mark its neighbours
  have; `test_forks::test_near_miss_gets_a_diff_and_release_restores_the_best` gets `@needs_tools`;
  `test_bridge` also requires `gcc-2.7.2-kmc`, not just a leftover ROM file.
- `test_app_engine`: the "brief contains an m2c draft" assertion applies only when m2c is installed (it used to fail
  three tests in a row without it), and the autopilot test is skipped without m2c.
- The autopilot test waits up to 5 minutes instead of 60 s. It returns the moment the autopilot finishes, so fast
  machines are not slower; it takes about 70 s where it used to time out.
- Not changed: `test_bridge` and the two `test_overlays` tests still skip on the first run in a clean tree and run on
  the second (see `baseline/README.md`).
- Note: upstream's tests now import `maintenance.testgates`, so deleting `maintenance/` breaks them.
- Nothing for users to do.

## [0.10.8] - 2026-10-21

**Fix.** A fresh checkout can import the `projects/demo` project.

- `project.import_project` ran a project's `build` command (the demo's `gcc ... -o target/game.o`) without creating the
  directory the output goes in. A clone has no `projects/demo/target/` (the `.o` files are gitignored and git does not
  keep empty directories), so the first import died in gcc with "can't create target/game.o". It now creates each
  output's parent directory first, as the neighbouring `build_from` path already did. Two lines in
  `src/decompnet/project.py`.
- This was 21 of the 23 non-passing items on a fresh checkout in the Phase 0 baseline (`test_network`, `test_http`,
  `test_phase23`).
- Verified: the new `maintenance/tests/test_maint_fresh_checkout.py` fails on 0.10.7 with the gcc error above and passes
  now; `tests/test_network.py`, `tests/test_http.py` and `tests/test_phase23.py` (26 tests, 21 of them failing before)
  pass with `target/` absent.
- Nothing for users to do.

## [0.10.7] - 2026-10-21

**Docs, Tooling, Test.** No change to the application's behavior.

- Added the `maintenance/` folder, the one place for everything generated while maintaining this fork:
  `ARCHITECTURE.md`, `MAINTENANCE_PLAN.md`, `CLAUDE.md`, `README.md`, this changelog, `baseline/`, `tools/`, `tests/`
  and `patches/`. A one-line root `CLAUDE.md` points into it so Claude Code finds the instructions.
- **Phase 0 baseline recorded** in `maintenance/baseline/` (raw pytest output, JUnit files, a classified summary and
  a script to rebuild the test environment). Result on a fresh checkout: 107 passed, 3 failed, 20 errors, 139 skipped.
  With the free toolchains installed: 218 passed, 1 failed, 50 skipped. Every failure is explained there; the
  causes are fixed in the entries above this one as they land.
- Added `maintenance/tools/bump_version.py` (bumps the three version places together and refuses if they already
  disagree) and `maintenance/tools/summarize_junit.py` (turns a JUnit file into the test-to-requirement table).
- Added `maintenance/tests/test_maint_release_hygiene.py` (version agreement, changelog discipline, and the bump
  tool's refusal cases). `pyproject.toml` now lists `maintenance/tests` in pytest's `testpaths`.
- Updated the handoff documents with what running the code showed. `ARCHITECTURE.md`: the test count is 246
  functions / 269 collected items in 38 files, and section 10 now separates what was read from what was verified by
  running (findings 8 to 12) and lists what is still open. `MAINTENANCE_PLAN.md`: Phase 0 step 3 now names every
  prerequisite that proved necessary (`llvm-objcopy`, `m2c`, the zlib download), which the original omitted.

## [0.10.6] - upstream

Upstream's last release (decomp.wtf by sam wolfs, MIT). This repository is that code, untouched, plus the entries
above. The upstream notice says the project is discontinued.
