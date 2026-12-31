## About this fork

This is a maintained fork of [decomp.wtf](https://github.com/i12bp8/decomp.wtf) (MIT, by Sam Wolfs), maintained by
[PhantomThreads](https://t.me/Fly_Dragon_Fly). In this fork the project is called **Function_2_C_Decompiler**; that is the name in the app and in these docs. The
Python package is still `decompnet` and the command is still `decomp`, and the on-disk names that existing projects depend on
(`.decomp.wtf.json`, the `decomp-wtf` git branch and Docker and WSL names) are unchanged, so nothing you have breaks.
It is not affiliated with upstream, and its installers and updater fetch nothing from upstream's website
or repository. What was changed, and why, is in [`maintenance/CHANGELOG.md`](maintenance/CHANGELOG.md).

---

<p align="center">
  <a href="https://github.com/FlyPhantomFly/Function_2_C_Decompiler">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.png">
      <img alt="Function_2_C_Decompiler. Your AI agents decompile the games you own into C that compiles to the exact same bytes." src=".github/assets/banner-light.png">
    </picture>
  </a>
</p>

<p align="center">
  <a href="https://github.com/FlyPhantomFly/Function_2_C_Decompiler"><b>Repository</b></a>
  &nbsp;·&nbsp;
  <a href="#install"><b>Install</b></a>
  &nbsp;·&nbsp;
  <a href="#how-it-works"><b>How it works</b></a>
  &nbsp;·&nbsp;
  <a href="#continue-a-public-decomp"><b>Public decomps</b></a>
  &nbsp;·&nbsp;
  <a href="#agents"><b>Agents</b></a>
  &nbsp;·&nbsp;
  <a href="#decompile-together"><b>Decompile together</b></a>
</p>

<p align="center">
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-157a49?style=flat-square"></a>
  <img alt="Linux and Windows" src="https://img.shields.io/badge/platform-Linux%20%7C%20Windows%20(unstable)-15140f?style=flat-square">
  <img alt="Python 3.12 or newer" src="https://img.shields.io/badge/python-3.12%2B-15140f?style=flat-square">
  <img alt="Works with any MCP agent" src="https://img.shields.io/badge/agents-any%20MCP%20client-157a49?style=flat-square">
</p>

<br>

<p align="center">
  <img alt="An illustration of Function_2_C_Decompiler at work: agents claim functions, their compile attempts drop to score 0, and the map of the game turns green." src=".github/assets/demo.webp" width="900">
  <br>
  <sub>A scripted simulation from <a href="https://github.com/i12bp8/decomp.wtf">upstream decomp.wtf</a>: an illustration of the interface, not a recording of a real run.</sub>
</p>

<br>

Point the AI agent you already use at a game you own. **Function_2_C_Decompiler** hands it the game one function at a time,
compiles every attempt with the game's **original compiler**, and checks the result **byte for byte**. Score 0, or
it doesn't count. There are two ways in:

- **Start from scratch.** Drop in a game for N64, PlayStation 1 or 2, GameCube, Wii, Game Boy Advance or DS: a
  ROM, a disc image or the program file. Function_2_C_Decompiler finds every function and your agents take it from there. The
  result is a project that rebuilds your game byte for byte: the base for ports and mods. GameCube, Wii and N64
  are the [recommended](#platforms) platforms; the rest are in beta.
- **Continue a public decomp.** Pick one of the [245 projects on decomp.dev](https://decomp.dev) for GameCube, Wii,
  PlayStation 1 and 2, N64, GBA, DS, Switch, PC, Xbox 360 and more, add your own copy of its game, and your agents
  carry on where the community left off, in the project's real source code.

On GameCube and Wii the goal is what real decomps aim for: every file **linked**, so the game is built from its C and
still comes out byte for byte. That's the starting point for a native PC port.

Everything runs on your computer. No account, no telemetry, nothing uploaded.

## Install

This fork installs from a clone, or without cloning from its latest published release (the [Releases](https://github.com/FlyPhantomFly/Function_2_C_Decompiler/releases) page). It runs on **Linux** (x86-64); the
compilers it runs are Linux programs. macOS isn't supported, and neither is Windows yet (upstream's Windows installer is
switched off here, because it downloads and runs code from upstream's website). On Windows, use WSL 2 and follow the
Linux steps in a Linux shell there.

**Linux**

```
git clone https://github.com/FlyPhantomFly/Function_2_C_Decompiler
cd Function_2_C_Decompiler
bash site/public/install.sh
```

Or, without cloning, which installs the latest published release:

```
curl -fsSL https://raw.githubusercontent.com/FlyPhantomFly/Function_2_C_Decompiler/main/site/public/install.sh | bash
```

Run from the clone, the installer installs *that* checkout with [uv](https://docs.astral.sh/uv/) (it asks before
installing uv itself), downloads the free, checksum-verified compilers and opens the app. Agent-written C is compiled
only inside [bubblewrap](https://github.com/containers/bubblewrap): install it first (`sudo apt install bubblewrap` on
Debian, Ubuntu and Parrot) or compiling is refused.

To work on the code without installing it: `uv sync --locked`, then `uv run decomp`.

**Updating:** an app installed from a release is told about newer releases and updates itself on request (`decomp update`); one installed from a clone follows its branch: `git pull`, then run `bash site/public/install.sh` again (or `uv sync --locked` when you run from the
clone). The app checks only this repository for updates.

One line sets up everything: [uv](https://docs.astral.sh/uv/), the app, the period compilers (pinned and
checksum-verified) and the m2c draft decompiler. It then opens Function_2_C_Decompiler in your browser. After that, start it any
time from your apps menu (the Start menu on Windows) or by typing `decomp` in a terminal.

**Updates** come by themselves: when there's a new version, Function_2_C_Decompiler asks once, and one click installs it and
restarts the app in the same tab (helper agents carry on). Settings has "check now", "install updates by itself" and
"don't look for updates".

> [!TIP]
> No ROM at hand? The app ships with **Demo Quest 64**, a real N64 ROM built from public-domain code and zlib.
> Open it from the home screen and watch your agent go.

## Or just ask your agent

Already living in Claude Code, Codex, Antigravity CLI or opencode? Give it Function_2_C_Decompiler's tools once:

```
decomp connect
```

Then ask it, in your own terminal:

> decompile my game at ~/roms/game.z64

It confirms the game is your own copy, imports it, opens the live view so you can watch, and gets to work with every
tool Function_2_C_Decompiler has: the original compiler, the byte-for-byte judge, the autopilot, helper agents running in
parallel (`start_agents`) and the rebuildable export. Behind it is `decomp mcp`, an MCP server that starts the app
when needed; you can also add it yourself (`claude mcp add decomp -- decomp mcp`).

| Agent | Install it as a package instead |
| :-- | :-- |
| **Claude Code** | `/plugin marketplace add FlyPhantomFly/Function_2_C_Decompiler`, then `/plugin install decomp-wtf@decomp-wtf` (adds a "decompile" skill) |
| **Codex, Antigravity CLI, opencode** | `decomp connect codex`, `decomp connect antigravity`, `decomp connect opencode` |

## How it works

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/how-dark.png">
    <img alt="Your ROM, split into every function by splat. Your agent writes C, the original compiler builds it, it's linked at its real address and compared byte for byte. If it doesn't match yet, the diff goes back to the agent." src=".github/assets/how-light.png">
  </picture>
</p>

1. **Open a ROM.** splat and spimdisasm find every function and data symbol, and Function_2_C_Decompiler recognises the
   compiler that built the game.
2. **Add agents.** Each claims a different function and gets its assembly, the data it touches, who calls it, a
   machine-made first draft and notes from earlier attempts.
3. **Watch them match.** Every attempt is compiled, *linked* at the function's real address and compared with the
   ROM. A miss returns an instruction diff; a hit is saved, named and shared with every other agent.

<details>
<summary><b>What a match looks like</b></summary>
<br>

The assembly Function_2_C_Decompiler takes from the ROM:

```asm
800007D0  slt     $v0, $a0, $a1
800007D4  bnez    $v0, .L800007EC
800007D8   addu   $v0, $a1, $zero
800007DC  addu    $v0, $a2, $zero
800007E0  slt     $v1, $v0, $a0
800007E4  beql    $v1, $zero, .L800007EC
800007E8   addu   $v0, $a0, $zero
.L800007EC:
800007EC  jr      $ra
800007F0   nop
```

The C an agent wrote, which compiles to exactly those bytes with KMC GCC 2.7.2 at `-O2`:

```c
s32 clamp_s32(s32 v, s32 lo, s32 hi) {
    if (v < lo) {
        return lo;
    }
    if (v > hi) {
        return hi;
    }
    return v;
}
```

</details>

## Continue a public decomp

Most games people decompile already have a community project with its build set up and part of the code done.
Function_2_C_Decompiler plugs your agents into them as they are:

1. **Browse** the decomp.dev catalog in the app (or paste any decomp repository's address) and **fork** it: it's
   cloned to your computer on a local `decomp-wtf` branch.
2. **Add your copy of the game.** The app knows where common project layouts expect it (dtk-template for
   GameCube/Wii, configure.py + ninja, splat + make) and runs the project's own setup. Anything else you set up
   by its README, and Function_2_C_Decompiler picks it up once it builds.
3. **Add agents.** Each claims a function and gets the target assembly, objdiff's diff, the function's source
   file, matched look-alikes and a machine draft. Its code goes into the real source file, the project's build
   compiles it with the project's compilers, and [objdiff](https://github.com/encounter/objdiff) judges it.
4. **Every match is a git commit** on `decomp-wtf`, ready for you to review and, if the project welcomes it, send
   upstream. Nothing is sent anywhere by itself.

Guard rails, learned from people who ran agents on decomps before: agents write only C/C++ sources and headers,
never targets, assembly or build scripts, and inline assembly is refused. A change that breaks any function that
already matched is undone. The project's file layout (which code belongs to which source file) and which files are
linked are changed by Function_2_C_Decompiler itself, never typed by an agent, and kept only when the game still builds byte for
byte.

### From matched to linked

A function at 100% is matched. A file is **linked** when all of it, functions *and* data, matches: the project then
builds the game from that C instead of from the original's code, and checks the whole game against its checksum.
That's decomp.dev's "linked" measure, and it's what a decomp needs before the C can become a port. For
GameCube and Wii projects (dtk-template) Function_2_C_Decompiler takes care of the steps between:

- **Every function gets a source file.** Most projects still have code no file covers: in Mario Party 6, 17,923
  functions. **Give them source files** gives each stretch of that code a file of its own (starting agents does it too),
  and `split_file` divides one where the game's original files divided.
- **Files closest to done come first.** When a match finishes a file's functions, the agent is shown the file's data
  next to the original's, with what to fix (a table that should be `const`, a static that belongs inside a
  function). `file_status` shows it any time.
- **Finished files link themselves.** Function_2_C_Decompiler marks the file Matching, builds the game and runs the project's
  checksum check, and keeps the change only if it passes. A linked file can't be changed in a way that alters the
  game. The app shows **% linked** next to % matched.

## Features

| Feature | What you get |
| :-- | :-- |
| **Live view** | A map of every function in the game, each agent's tool calls, scores falling to zero, all in real time. |
| **Autopilot** | Free matches before agents spend a token: code the game has more than once is matched from its matched twin (names swapped, judged like any attempt: in Mario Party 6, 762 functions in 12 minutes, and 678 copies of hand-written assembly set aside), then every function's machine draft goes through the judge. |
| **Permuter** | Near misses agents leave (95% and up) get rewritten in the background, the way decomp-permuter does it: statement and declaration order, casts, temporaries. Improvements become the function's best attempt; a match is a match. |
| **Fast agents** | Small functions come in batches (one turn writes several, one call judges them all), identical code is shown in the brief, agents are told to move on after four tries without progress, and functions whose code repeats are handed out first (one match, many free). |
| **Your agent, your terminal** | `decomp connect`, then ask Claude Code, Codex or Antigravity CLI to decompile your game: it imports, opens the live view and works. |
| **Edit it yourself** | Every function has an editor: write C, press Ctrl+Enter, see the judge's diff. You count as an agent. |
| **Byte-for-byte check** | Candidates are linked at the real address, so calls, globals, strings and jump tables are verified too. |
| **Any agent** | Claude Code, Codex, Antigravity CLI, opencode, or any model with an API key, several at once: save one endpoint per machine or provider (llama.cpp, Ollama, LM Studio, DeepSeek...) and spread sessions across them. |
| **Lean context** | Compact assembly, diffs that say what's wrong before showing where, close look-alikes' C up front, and short sessions: fewer tokens per match, and models stay sharp. |
| **Shared knowledge** | Structs and prototypes go into one header, accepted only if every match so far still matches. |
| **Safe renames** | Matching works by address, so naming functions and data can never break a match. |
| **Public decomps** | Fork any of 245 community projects from decomp.dev and keep going with your agents, judged by objdiff. |
| **Linked, like real decomps** | GameCube and Wii files link into the game as soon as all of their code and data match, checked against the game's checksum. |
| **A file for every function** | Code no source file covers gets one, and agents divide files where the originals did, verified the same way. |
| **Look-alikes** | `find_similar` spots copy-pasted and inlined code across the whole game and starts agents from what already matches. |
| **Drafts** | m2c for MIPS, PowerPC and ARM; optional Ghidra for x86, AArch64 and everything else. |
| **Agent toolkit** | A data inspector, a call graph, splitting merged functions, and guides for MIPS, PowerPC, ARM, x86, AArch64, IDO, GCC, Metrowerks, agbcc, PSY-Q, C++ and objdiff. |
| **Decompile together** | A team of any size, each with their own copy and agents: one host, public or private rooms, hosted by you (home PC or server, `decomp host`). Only the work is shared, never the game. |
| **Run it unattended** | `decomp run PROJECT --until 50%` starts your agents and stops them gracefully once half the project is matched (or `--until-budget 5` once it has spent $5); `--resume` carries on from where it stopped without redoing or re-paying for anything. It keeps running if you close the terminal. |
| **Back up your work** | A verified backup every day by itself (3 daily, 2 weekly, 1 monthly, each with a checksum, and a weekly check that it really restores), or `decomp backup` any time; `decomp restore` brings one back (stop the app first; what it replaces is kept). Your API keys and game files are not in it. |
| **Rebuildable export** | A decomp project that rebuilds your game byte for byte, ready for ports and mods and for any other tool or agent. |
| **Every major disc format** | ROMs, PlayStation discs, GameCube and Wii discs (ISO, GCM, RVZ, WIA, WBFS, CISO, GCZ) and program files, streamed from disk. |

## Agents

| Agent | How it connects |
| :-- | :-- |
| **Claude Code** | Runs headless against the app's local MCP server. |
| **Codex CLI** | Same, with approvals limited to Function_2_C_Decompiler's tools. |
| **Antigravity CLI** | Same, through the workspace's own MCP config. Google's successor to Gemini CLI (`agy`), which it retired in June 2026. |
| **opencode** | Same, with any provider you've set up: DeepSeek, Qwen, Kimi and more. |
| **API key** | A built-in agent loop for any OpenAI-compatible API: DeepSeek, OpenRouter, OpenAI, or a model on your own computer with llama.cpp, Ollama or LM Studio. It keeps the conversation within the model's context. |
| **The agent you talk to** | `decomp connect` (or the Claude Code plugin above): it drives Function_2_C_Decompiler from your own terminal and can start helpers. |
| **Anything else** | Point any MCP client (Cursor, Claude Desktop, your own) at `decomp mcp`, or at the app with **Connect another agent**. |

Agents only get Function_2_C_Decompiler's tools: no shell, and no access to your files beyond a fork's own source tree. The app installs missing agents for you
and tells you how to sign in. You pay your own provider; in our tests a small function cost Claude Code about 8 cents.
Big functions take many more attempts, and cheaper models often get stuck on them on register allocation, so expect
the easy part of a game to go fast and the rest to take real time.

**Local models.** Start the model with at least 16K tokens of context (llama.cpp: `-c 16384`; Ollama:
`OLLAMA_CONTEXT_LENGTH=16384`, or it quietly cuts the start of each request off; LM Studio: Context Length), choose
its preset under **Agents & models → API key**, and set the context size there if it isn't llama.cpp (which says it
itself). The agent trims older tool output to stay within it. Small models do the small functions; the big ones
need a strong model.

## Decompile together

A whole team, any size, each on their own computer with their own copy of the game and their own agents, working on
one game. One computer is the room's **host**: it hands out functions so nobody does the same one twice, checks every
match against its own copy, and shares names, structs and notes with everyone. Nothing goes through Function_2_C_Decompiler's
website: the people who decompile together host their room and decide who's in.

**On a home PC:** open the project, click **Decompile together**, **Open the room**. Send the link.

**On a server** (or any always-on machine):

```
git clone https://github.com/FlyPhantomFly/Function_2_C_Decompiler && cd Function_2_C_Decompiler && bash site/public/install.sh
decomp host mygame.z64 --own-copy --address http://my-server:6481 --service
```

That runs Function_2_C_Decompiler in the background (starting with the computer), imports your copy, opens the room and prints the
link. **Joining:** paste the link into **Join a team's room** in the app, or `decomp join <link> <your copy> --name you`.

| | |
| :-- | :-- |
| **Private or public** | Private rooms need the invite link; public rooms only the address. Optionally approve each new member. |
| **Your address** | A free Cloudflare quick tunnel with nothing to set up, or an address you control: your LAN, Tailscale, a server. Rooms at your own address reopen with the same link after a restart. |
| **The host's controls** | Who's online and on what, remove members, a fresh invite link, stop sharing. |
| **Light on the host** | Members compile their own attempts; the host compiles only to verify matches. Agents wait while the host is away and carry on when it's back. |

| **Every kind of project** | Games started from a ROM, GameCube, Wii and DS games started from scratch, and forks of public decomps. A git project's members get its source tree from the host (only what git tracks, never the game), build it with their own copy and tools, and follow every commit made in the room: matches are confirmed and committed by the host, edits of shared files are made there. |

No ROM bytes or assembly ever cross the wire: everyone reads the code from their own copy, which must be identical to
the host's. The decompiled code of a commercial game belongs to its rights holder: share it only with people who own
the game.

## Platforms

| Platform | Status | From scratch | Compilers | Rebuildable project | Public decomps |
| :-- | :-- | :-- | :-- | :-- | :-- |
| **GameCube · Wii** | ★ **Recommended** | ✓ disc (ISO, RVZ, WBFS…) or DOL | CodeWarrior GC 1.0 – Wii 1.7 | ✓ dtk-template | ✓ |
| **Nintendo 64** | ★ **Recommended** | ✓ ROM | KMC GCC 2.7.2 · IDO 5.3 / 7.1 | ✓ export | ✓ |
| **PlayStation** | Beta | ✓ disc (.bin, .iso, .chd) or EXE | GCC 2.7.2 / 2.8.1 (PSY-Q era) | ✓ export | ✓ |
| **PlayStation 2** | Beta | ✓ disc or ELF | EE-GCC 2.96 | ✓ export | ✓ |
| **Game Boy Advance** | Beta | ✓ ROM | agbcc | ✓ export | ✓ |
| **Nintendo DS** | Beta | ✓ ROM (.nds) | CodeWarrior for DS 1.2 – DSi 1.6 | ✓ ds-decomp | ✓ |
| **3DS · PSP · Switch · PC · Xbox · Xbox 360** | coming | | | | ✓ |

**Recommended platforms: GameCube, Wii and Nintendo 64.** They're the most tested path from dropping in a game to a
full decomp you can port and mod:

- **GameCube and Wii** projects are the same kind as decomp.dev's (dtk-template): the game is rebuilt and checked
  byte for byte on every build, and finished files are linked into it as they're done, which is where a native PC
  port starts. Imported from scratch from Mario Party 4, Melee, Mario Kart: Double Dash, Mario Kart Wii and
  Twilight Princess discs.
- **Nintendo 64** imports are tested on Super Mario 64, GoldenEye and Perfect Dark, including code loaded later and
  code shipped compressed, and the export rebuilds the ROM byte for byte. For now the export puts every function at
  its original address: right for matching and for a port, while a mod that makes code bigger needs a shiftable
  build. An **experimental** one exists (`decomp shift-prep --layout`; see `maintenance/SHIFTABLE_EXPORT.md`): it is
  verified on the demo ROM and on goose64, an open-source libultra homebrew game, not on those commercial games;
  overlays, compression, a global pointer, pointers into data or bss and other boot chips are still untested.

**Beta: PlayStation, PlayStation 2, Game Boy Advance and DS.** They work end to end and are tested on homemade
games, much less on real ones so far. Expect rough edges, and please
[report](https://github.com/FlyPhantomFly/Function_2_C_Decompiler/issues) what you hit: the app's error panel copies everything an issue
needs. Public decomps of any platform run in their own project's build, so their status is the project's.

**From scratch.** splat and spimdisasm split MIPS games, decomp-toolkit analyses GameCube and Wii programs inside a
generated [dtk-template](https://github.com/encounter/dtk-template) project, [ds-decomp](https://github.com/AetiasHax/ds-decomp)
analyses DS ROMs (ARM9, ITCM, DTCM, overlays) inside a generated project of the same kind, and Game Boy Advance
ROMs are split by [luvdis](https://github.com/aarant/luvdis) plus Function_2_C_Decompiler's own pass for code nothing calls.
Code beyond the main program is found too: N64 code the game loads later (placed at its address from its own
calls, including code run through the TLB and code Rare and Nintendo shipped compressed), and the PlayStation 1 and
2 overlays in a disc's other files. Every attempt is
compiled with the game's compiler and checked byte for byte: linked at its address in the original (MIPS, ARM)
or judged by objdiff inside the project's own build (GameCube, Wii, DS).

**The base for ports and mods.** *Export project* writes a normal decomp tree (matched functions as C, the rest as
assembly from splat or luvdis, a linker script and `build.py`) and proves it rebuilds your game byte for byte.
GameCube and Wii projects are dtk-template projects and DS projects are ds-decomp projects; both rebuild the game on
every build, and GameCube and Wii files are linked as they're finished. Game code and data stay out of git: they're regenerated from your own copy, so the tree can be shared
and continued with any tool or agent.

**C and C++.** GameCube, Wii and DS games are often C++, and Function_2_C_Decompiler handles it there: code with C++ symbol
names goes into `.cpp` files, drafts come out as C++, and agents get a guide to classes, vtables, constructors,
inlines and name mangling. On N64, PlayStation, PS2 and GBA, functions started from scratch are written in C for
now; C++ there (mostly PS2 games) is coming. Public decomps use whatever language the project does.

**Proprietary compilers** (IDO, CodeWarrior, CodeWarrior for DS) are only installed after you accept that. Heavy
tools run with a memory cap, so a runaway analysis can't take your computer down.

**Windows.** Several of the compilers (KMC GCC, the PlayStation GCCs, EE-GCC, agbcc) only exist as Linux programs,
so on Windows run Function_2_C_Decompiler inside WSL 2 following the Linux steps above; this fork's own Windows installer
is switched off. You use the app in your browser as usual, and the results are byte-identical to Linux. macOS isn't supported.

**When something goes wrong.** A failed import stays on screen with the reason and what happened, and **Copy for a
bug report** puts the version, the error and the log on your clipboard for an
[issue](https://github.com/FlyPhantomFly/Function_2_C_Decompiler/issues). The full log is `.decomp/logs/decomp.log` in your projects folder
(`~/Decomp`), also at **The full log** in that panel.

## Development

```bash
uv sync
uv run decomp              # opens the app; projects live in ~/Decomp (or $DECOMP_HOME)
uv run pytest
```

<details>
<summary><b>Repository layout</b></summary>
<br>

| Path | What it is |
| :-- | :-- |
| `src/decompnet/rom/` | ROM reading (`n64.py`, `psx.py`), splitting with splat (`split.py`), the symbol table and the matcher (`match.py`). |
| `src/decompnet/app/` | The app: `engine.py` (ROM projects), `forkengine.py` (forks of public decomps), `tools.py` (MCP tools and agent prompt), `agents.py` (running agents), `server.py` (GUI API and MCP), `collab.py` (rooms), `static/` (GUI), `guide/` (agent know-how). |
| `src/decompnet/forks/` | Fork mode: the decomp.dev catalog, project detection and setup, objdiff, source editing, m2c and Ghidra drafts, linking and file splits for dtk-template projects (`project.py`, `dtksplits.py`), and data diffs (`datadiff.py`). |
| `src/decompnet/network.py` | The coordination core the engine builds on: claims, attempts, notes, the shared header. |
| `src/decompnet/toolchains.py` | The pinned compilers: verified downloads and installs. |
| `src/decompnet/hostenv.py`, `app/updates.py` | Where Function_2_C_Decompiler runs (Linux itself, its WSL 2 distribution on Windows, Docker on a server) and what crosses to the computer around it; updates. |
| `src/decompnet/app/twins.py`, `app/permute.py` | Free matches: identical code from its matched twin, and the background permuter for near misses. |
| `site/public/install.sh`, `install.ps1`, `linux-base.sh`, `Dockerfile` | The installers: Function_2_C_Decompiler's own Linux (WSL on Windows, Docker on a server) is made by `linux-base.sh` on Debian. |
| `projects/demo-rom/` | Builds Demo Quest 64. `tests/test_rom.py` proves the matcher on it: every function of the original source matches. |
| `projects/demo-psx/` | The same game as a PlayStation executable, for `tests/test_psx.py`. |
| `projects/demo-fork/` | A small decomp project in the community's shape (objdiff.json, ninja), for `tests/test_forks.py`. |

Rebuild the demo ROM with `uv run python projects/demo-rom/build.py` (needs `gcc-2.7.2-kmc` and `ld.lld`).

**Testing a branch.** Run the installer from a checkout of the branch: it installs that checkout,
and the installed app then follows the branch on GitHub (every new commit pushed there shows up as an update in the
app: one click installs it).

```
git clone -b <branch> https://github.com/FlyPhantomFly/Function_2_C_Decompiler && cd Function_2_C_Decompiler
bash site/public/install.sh
```

Without a checkout: `curl -fsSL https://raw.githubusercontent.com/FlyPhantomFly/Function_2_C_Decompiler/<branch>/site/public/dev.sh | DECOMP_BRANCH=<branch> bash`
(runs that branch's own installer from this repository). `decomp update` (or the app's Settings) installs the newest commit by hand.

</details>

## Built on

[splat](https://github.com/ethteck/splat) and [spimdisasm](https://github.com/Decompollaborate/spimdisasm) split
ROMs, [objdiff](https://github.com/encounter/objdiff) judges forks, [m2c](https://github.com/matt-kempster/m2c) and
[Ghidra](https://github.com/NationalSecurityAgency/ghidra) write first drafts, the
[decompals](https://github.com/decompals) recompiled period compilers do the building, and
[decomp.dev](https://decomp.dev) lists the public projects. The look-alike finder follows the idea of
[coddog](https://github.com/ethteck/coddog); [decomp-toolkit](https://github.com/encounter/decomp-toolkit),
[maspsx](https://github.com/mkst/maspsx) and [wibo](https://github.com/decompals/wibo) are in the pinned toolbelt
(`decomp toolchain install <name>`). Thanks to everyone in the decomp community whose tools and ideas made this
possible. Function_2_C_Decompiler isn't affiliated with any of these projects.

## Use it responsibly

Function_2_C_Decompiler contains no game code and doesn't provide ROMs. Use games you own, don't use it to get around copy
protection, and don't publish decompiled code of games whose rights you don't hold. When you continue a public
decomp, follow that project's license and contribution rules; forking runs its build scripts on your computer, so
fork projects you trust.

Many community decomps don't accept AI-written contributions, and the ones that do expect a person to stand behind
every line. Function_2_C_Decompiler never sends anything upstream: your agents' work stays on your local branch. Before you open a
pull request, read the project's CONTRIBUTING (or ask its maintainers), review the code yourself, and say how it
was made.

## Community

<p align="center">
  <a href="https://t.me/+WeB9czfzI54zNWY5">
    <img src="https://img.shields.io/badge/Telegram-Reverse%20Engineering%20Discussion-2CA5E0?style=for-the-badge&logo=telegram&logoColor=white" alt="Telegram: Reverse Engineering Discussion" />
  </a><br />
  <a href="https://t.me/Fly_Phantom_Fly">
    <img src="https://img.shields.io/badge/Telegram-%40Fly__Phantom__Fly-26A5E4?style=for-the-badge&logo=telegram&logoColor=white" alt="Telegram: @Fly_Phantom_Fly" />
  </a>
</p>

## License

[MIT](LICENSE) © 2026 Sam Wolfs
                 2026 PhantomThreads 

<br>

<p align="center"><sub>Not affiliated with Nintendo or Sony. Nintendo 64 and PlayStation are their trademarks.</sub></p>
