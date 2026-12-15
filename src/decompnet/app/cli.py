"""`decomp`: start Function_2_C_Decompiler (or bring the running one to the front) and open it in the browser."""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import socket
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .. import hostenv

DEFAULT_PORT = int(os.environ.get("DECOMP_PORT") or 6464)


def home_dir() -> Path:
    return Path(os.environ.get("DECOMP_HOME", Path.home() / "Decomp")).expanduser()


def _alive(port: int) -> bool:
    return _running_version(port) is not None


def _running_version(port: int) -> str | None:
    """The version of the Function_2_C_Decompiler answering on this port ("" when it doesn't say), or None."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1.5) as r:
            data = json.loads(r.read())
            return str(data.get("version") or "") if data.get("app") == "decomp-wtf" else None
    except (OSError, ValueError):
        return None


def _version_key(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3]) or (0,)


def replace_older(state_file: Path, log=print) -> dict | None:
    """The running app's {port, secret} when it's this version or newer. An older one (still running after an
    upgrade) is stopped, so the new version starts in its place: returns None then, and when nothing runs. A newer
    app is never stopped by an older `decomp mcp` (an agent may still be set up with an older install's path)."""
    try:
        prev = json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    running = _running_version(prev.get("port") or 0)
    if running is None:
        return None
    mine = __import__("decompnet").__version__
    if running == mine or _version_key(running) > _version_key(mine):
        return prev
    log(f"Function_2_C_Decompiler {running} is still running; restarting it as {mine}")
    req = urllib.request.Request(f"http://127.0.0.1:{prev['port']}/api/quit", method="POST", data=b"{}",
                                 headers={"Cookie": f"decomp_live={prev['secret']}", "X-Decomp": "1",
                                          "Host": f"127.0.0.1:{prev['port']}", "Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=10)
    except OSError:
        pass
    for _ in range(100):
        if _running_version(prev["port"]) is None:
            break
        time.sleep(0.1)
    return None


def _bind_address() -> str:
    """127.0.0.1, except in Function_2_C_Decompiler's Docker container: there the published port (127.0.0.1 on the computer
    itself) arrives from outside the container. Host headers are still checked on every request (server.py)."""
    return os.environ.get("DECOMP_BIND") or ("0.0.0.0" if hostenv.runtime() == "docker" else "127.0.0.1")


def _listen(start: int, exact: bool = False) -> socket.socket:
    """A listening socket on the first free port from `start`, kept open and handed to the server: two Function_2_C_Decompiler
    instances starting at the same moment can't both pick the same port. `exact`: that port or nothing (a restart
    into an update keeps its port, so the open browser tab carries on; Docker publishes one port)."""
    for port in range(start, start + (1 if exact else 50)):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if sys.platform != "win32":  # the previous run's connections may linger in TIME_WAIT for a minute
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        for attempt in range(50 if exact else 1):
            try:
                sock.bind((_bind_address(), port))
                sock.listen(128)
                return sock
            except OSError:
                time.sleep(0.2 if exact else 0)
        sock.close()
    raise SystemExit(f"port {start} is taken" if exact else "no free port for Function_2_C_Decompiler")


def _open_when_ready(url: str, port: int) -> None:
    def wait():
        for _ in range(100):
            if _alive(port):
                hostenv.open_url(url)
                return
            time.sleep(0.2)
    threading.Thread(target=wait, daemon=True).start()


def _restart_state() -> dict | None:
    """Set by updates.restart: this process just became the new version and keeps the old one's port and secret."""
    raw = os.environ.pop("DECOMP_RESTART", "")
    try:
        data = json.loads(raw) if raw else None
        return data if isinstance(data, dict) and data.get("port") and data.get("secret") else None
    except ValueError:
        return None


def run(args) -> int:
    import uvicorn

    from ..store import StoreError
    from .engine import RomNetwork
    from .server import build

    home = home_dir()
    internal = home / ".decomp"
    internal.mkdir(parents=True, exist_ok=True)
    if sys.stdout is None:  # started without a console (pythonw: Windows' startup apps): what it says goes to app.log
        sys.stdout = sys.stderr = open(internal / "app.log", "a", encoding="utf-8", buffering=1)
    state_file = internal / "server.json"
    restarted = _restart_state()
    prev = None if restarted else replace_older(state_file)
    if prev:
        url = f"http://127.0.0.1:{prev['port']}/?k={prev['secret']}"
        print(f"Function_2_C_Decompiler is already running: {url}")
        if not args.no_browser and not hostenv.open_url(url):
            print("open that address in your browser")
        return 0

    sock = _listen(restarted["port"] if restarted else args.port, exact=bool(restarted) or _fixed_port())
    port = sock.getsockname()[1]
    secret = restarted["secret"] if restarted else secrets.token_urlsafe(24)
    state_file.write_text(json.dumps({"port": port, "secret": secret, "pid": os.getpid()}), encoding="utf-8")
    try:
        os.chmod(state_file, 0o600)
    except OSError:
        pass
    try:
        net = RomNetwork(internal / "decomp.db", home)
    except StoreError as e:  # a database from a newer version: say so in a sentence, not a traceback
        sock.close()
        print(f"error: {e}", file=sys.stderr)
        return 1
    mcp, manager, security = build(net, internal, port, secret)
    app = mcp.streamable_http_app(transport_security=security, max_request_body_size=80 * 1024 * 1024, host="127.0.0.1")
    url = f"http://127.0.0.1:{port}/?k={secret}"
    print(f"Function_2_C_Decompiler {__import__('decompnet').__version__} on {url}\nyour projects: {hostenv.shown_path(home)}"
          + ("\nupdated and restarted" if restarted else "\nstop with Ctrl-C"), flush=True)
    from .. import compiler

    if problem := compiler.sandbox_problem():  # say it now, not after an agent has spent its tokens on compiles that can't run
        print(f"WARNING: {problem}", flush=True)
    if not args.no_browser and not restarted:
        _open_when_ready(url, port)
    try:
        uvicorn.Server(uvicorn.Config(app, log_level="warning")).run(sockets=[sock])
    finally:
        manager.stop()
        manager.on_stop()
    return 0


def _fixed_port() -> bool:
    """Docker publishes exactly one port: Function_2_C_Decompiler must listen on it, not on the next free one."""
    return hostenv.runtime() == "docker" and bool(os.environ.get("DECOMP_PORT"))


def url_cmd(args) -> int:
    """Print the address that opens the app (starting it in the background first if needed)."""
    from .bridge import ensure_app

    info = ensure_app(home_dir())
    print(f"http://127.0.0.1:{info['port']}/?k={info['secret']}")
    return 0


def update_cmd(args) -> int:
    """Look for a newer Function_2_C_Decompiler and install it (the running app restarts into it)."""
    from . import updates

    state_file = home_dir() / ".decomp" / "server.json"
    running = None
    try:
        running = json.loads(state_file.read_text(encoding="utf-8"))
        if not _alive(running.get("port", 0)):
            running = None
    except (OSError, ValueError):
        pass
    found = updates.check()
    if found.get("disabled"):  # not "up to date": nothing was checked
        print(found["why_not"])
        return 1
    cur = found["current"]
    where = f" ({cur['branch']} @ {(cur.get('commit') or '?')[:7]})" if cur["channel"] == "branch" else ""
    if found.get("error"):
        print(found["error"])
        return 1
    if not found["available"]:
        print(f"Function_2_C_Decompiler {cur['version']}{where} is up to date")
        return 0
    latest = found["latest"]
    print(f"update: {latest.get('version') or ''} {('@ ' + latest['commit'][:7]) if latest.get('commit') else ''}".strip())
    for note in found.get("notes") or []:
        print(f"  - {note}")
    if args.check:
        return 0
    if running:  # the app installs it and restarts itself (its page follows along)
        _api("/api/update", {"apply": True})
        print("Function_2_C_Decompiler is installing the update and restarts when it's done")
        return 0
    updates.install(found, log=print)
    print("updated")
    return 0


def install_info(args) -> int:
    """Remember how Function_2_C_Decompiler was installed (by the installers): where its updates come from."""
    from . import updates

    print(json.dumps(updates.record(args.channel, args.branch, args.commit, args.repo)))
    return 0


def toolchain_cmd(args) -> int:
    """`decomp toolchain list | install ID | path ID`: one pinned compiler or tool at a time (setup installs the free set).
    Ported from the hosted-network CLI, which is gone; it is the way to install a proprietary one, with --accept-license."""
    from .. import toolchains
    try:
        if args.tc_cmd == "list":
            print(f"{'id':16} {'platform':9} {'license':18} {'state':10} name")
            for r in toolchains.status():
                state = "installed" if r["installed"] else "-"
                pin = "" if r["pinned"] else "  (pinned on first install)"
                print(f"{r['id']:16} {r['platform'] or r['kind']:9} {r['license']:18} {state:10} {r['name']}{pin}")
            print(f"\ninstall dir: {toolchains.root()}")
        elif args.tc_cmd == "install":
            toolchains.install(args.id, accept_license=args.accept_license, force=args.force)
        elif args.tc_cmd == "path":
            print(toolchains.require(args.id))
    except toolchains.ToolchainError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


def setup(args) -> int:
    """Install what Function_2_C_Decompiler needs on this computer: the free compilers and the draft decompiler."""
    from .. import toolchains
    from . import agents

    plat = toolchains.current_platform()
    print(f"Setting up Function_2_C_Decompiler tools for {plat}")
    if why := toolchains.unsupported_cpu():
        print(f"  ! {why}: the games can be imported and looked at here, not matched")
    for tid in ("gcc-2.7.2-kmc", "m2c", "objdiff-cli"):
        tc = toolchains.get(tid)
        if not tc.supported:
            print(f"  - {tc.name}: no build for {plat} (projects that need it can't be matched here yet)")
            continue
        try:
            toolchains.install(tid, log=lambda line: print(f"  {line}"))
        except Exception as e:  # keep going: the app shows what's missing
            print(f"  ! {tc.name}: {e}")
    print("  IDO (most first-party games) is proprietary: install it from the app if you accept its license.")
    found = [a["name"] for a in agents.detect() if a["installed"] and a["id"] != "api"]
    print("AI agents found: " + (", ".join(found) if found else "none yet (the app helps you add one)"))
    return 0


def stop(args) -> int:
    state_file = home_dir() / ".decomp" / "server.json"
    try:
        prev = json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        print("Function_2_C_Decompiler is not running")
        return 0
    if not _alive(prev.get("port", 0)):
        print("Function_2_C_Decompiler is not running")
        return 0
    req = urllib.request.Request(f"http://127.0.0.1:{prev['port']}/api/quit", method="POST", data=b"{}",
                                 headers={"Cookie": f"decomp_live={prev['secret']}", "X-Decomp": "1",
                                          "Host": f"127.0.0.1:{prev['port']}", "Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=5)
    except OSError:
        pass
    print("Function_2_C_Decompiler stopped")
    return 0


def _app_running(home: Path) -> bool:
    """Is the app running against this home folder? The same question `decomp stop` asks."""
    try:
        prev = json.loads((home / ".decomp" / "server.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return _alive(prev.get("port", 0))


def _summary(info: dict) -> str:
    n = info["projects"]
    return f"{n} project{'s' if n != 1 else ''}, {info['functions']:,} functions ({info['matched']:,} matched)"


def backup_cmd(args) -> int:
    """Save a verified snapshot of your project work: matches, attempts, notes, names. Safe while the app is running."""
    from . import backup

    home = home_dir()
    if args.status:
        from . import autobackup

        try:
            setting = json.loads((home / ".decomp" / "settings.json").read_text(encoding="utf-8")).get("auto_backup", True) is not False
        except (OSError, ValueError):
            setting = True
        print("\n".join(autobackup.status_lines(autobackup.AutoBackup(home, home / ".decomp" / "decomp.db").status(), setting)))
        return 0
    dest = Path(args.dest).expanduser() if args.dest else backup.default_destination(home)
    try:
        info = backup.snapshot(home / ".decomp" / "decomp.db", dest, force=args.force)
    except backup.BackupError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(f"Backed up {_summary(info)}, {info['bytes'] / 1e6:.1f} MB, to {info['path']}")
    print("It holds your project work. It does not hold your API keys or settings, your game files, or the git repositories of forked projects.")
    return 0


def restore_cmd(args) -> int:
    """Replace your project work with a backup. The app must be stopped; the database it replaces is kept beside it."""
    from . import backup

    home = home_dir()
    db, source = home / ".decomp" / "decomp.db", Path(args.file).expanduser()
    try:
        backup.check_sidecar(source)
        backup.verify(source)
        info = backup.describe(source)
        if not args.yes:
            print(f"This replaces your projects database ({db}) with {source}: {_summary(info)}.")
            print(f"Your current database is kept beside it as {db.name}.before-restore-<time>. Run again with --yes to go ahead.")
            return 1
        kept = backup.restore(source, db, running=_app_running(home))
    except backup.BackupError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(f"Restored {_summary(info)} from {source}.")
    if kept:
        print(f"The database it replaced is kept as {kept}")
    return 0


def shift_audit_cmd(args) -> int:
    """`decomp shift-audit TREE`: what in an exported N64 tree is pinned to an absolute address, so that growing code would break it. Reads only; changes nothing."""
    from ..rom import shiftaudit

    tree = Path(args.tree).expanduser()
    if not (tree / "build.json").exists() and (tree / "source" / "build.json").exists():
        tree = tree / "source"  # the project folder: its export is in `source`
    try:
        report = shiftaudit.audit(tree)
    except shiftaudit.AuditError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=1) if args.json else shiftaudit.render(report))
    return 1 if args.strict and not report["verdict"]["references_ready"] else 0


def shift_prep_cmd(args) -> int:
    """`decomp shift-prep TREE`: make an exported N64 tree's jump tables and function pointers symbolic, without changing what it builds. Previews unless --apply."""
    from ..rom import shiftaudit, shiftprep

    if args.layout and args.apply:  # two separate steps: --apply first, then --layout once the references are ready
        print("error: --layout and --apply are separate steps: run `shift-prep --apply` first, then `shift-prep --layout`", file=sys.stderr)
        return 2
    tree = Path(args.tree).expanduser()
    if not (tree / "build.json").exists() and (tree / "source" / "build.json").exists():
        tree = tree / "source"
    try:
        if args.layout:
            done = shiftprep.enable_layout(tree)
            print(f"The layout is now a shifting one ({', '.join(done['changed']) or 'nothing needed changing'}). The old build.py, if it was replaced, is kept as build.py.before-shift.")
            print("Now run `python build.py` in the tree: a tree you have not changed must still say `identical`; after you grow some code it says what moved and fixes the header checksums.")
            return 0
        plan = shiftprep.prepare(tree, apply=args.apply)
    except shiftaudit.AuditError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(plan, indent=1))
        return 0
    n, m = len(plan["labels"]), len(plan["words"])
    s = lambda k, w: f"{k} {w}{'' if k == 1 else 's'}"  # noqa: E731
    if not n and not m:
        print("Nothing to do: no jump-table entry, `.L` word or function pointer in the data is still a number.")
    elif plan["applied"]:
        print(f"Inserted {s(n, 'label')} and rewrote {s(m, 'word')}. Every change is listed in {tree / shiftprep.MANIFEST}.")
        print("Now run `python3 build.py` in the tree: it must still say `identical`. The layout has not changed.")
    else:
        print(f"Would insert {s(n, 'label')} and rewrite {s(m, 'word')} in {tree}. Nothing was changed: run again with --apply to do it.")
    if plan["left_alone"]:
        print(f"Left alone ({len(plan['left_alone'])}, not handled yet):")
        for item in plan["left_alone"][:8]:
            print(f"  {item['file']}:{item['line']}  {item['value']:#010x}  {item['reason']}")
    return 0


def work_cmd(args) -> int:
    """`decomp run`: work on a project until N% of it is matched (or a budget is spent), or carry on a run that stopped. The run lives in the app, so closing this terminal does not end it."""
    from . import runs
    from .bridge import ensure_app

    try:
        until = runs.parse_until(args.until) if args.until is not None else None
        budget = runs.parse_budget(args.until_budget) if args.until_budget is not None else None
    except runs.RunError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    ensure_app(home_dir())
    slug = args.project
    slugs = [p["slug"] for p in _api("/api/state")["projects"]]
    if not slug:
        if len(slugs) != 1:
            raise SystemExit(f"which project? {', '.join(slugs) or 'there are none yet: import a game first'}")
        slug = slugs[0]
    elif slug not in slugs:
        raise SystemExit(f"no project {slug!r}; projects here: {', '.join(slugs) or 'none'}")
    if args.stop:
        run = _api("/api/run/stop", {"slug": slug})["run"]
        print(run["note"] if run else f"no run on {slug}")
        return 0
    if args.status:
        run = _api(f"/api/run?slug={slug}")["run"]
        print(f"{run['state']}: {runs.progress_line(run)}\n{run['note']}" if run else f"no run on {slug}")
        return 0
    body = {"slug": slug, "resume": args.resume, "until": until, "until_budget": budget, "kind": args.agent, "count": args.count, "model": args.model, "endpoints": args.endpoint}
    run = _api("/api/run", {k: v for k, v in body.items() if v is not None})["run"]
    if run["note"] and run["state"] == "running":
        print(run["note"].strip())
    goal = f"{run['until']}% ({run['target']} of {run['total']} functions)" if run["until"] else f"all {run['total']} functions"
    print(f"Running {slug} until {goal}" + (f" or ${run['until_budget']:g} spent" if run["until_budget"] else "") + f". {runs.progress_line(run)}")
    if args.detach or run["state"] != "running":
        if run["state"] != "running":
            print(run["note"])
        return 0
    last = ""
    try:
        while run["state"] == "running":
            time.sleep(2)
            run = _api(f"/api/run?slug={slug}")["run"]
            if (line := runs.progress_line(run)) != last:
                last = line
                print(f"  {line}")
    except KeyboardInterrupt:
        run = _api("/api/run/stop", {"slug": slug})["run"]
        print(f"\nstopped. {run['note']}")
        return 130
    print(run["note"])
    return 0 if run["state"] in ("complete", "budget") else 1


def connect_agents(args) -> int:
    """Give the AI agents you use Function_2_C_Decompiler's tools: then ask them to decompile your game."""
    from . import agents, connect

    if "gemini" in args.agents:
        print("Gemini CLI was retired by Google; its successor is Antigravity CLI (agy): connecting that instead.")
    args.agents = [agents.kind_id(a) for a in args.agents]
    unknown = [a for a in args.agents if a not in connect.LABEL]
    if unknown:
        print(f"unknown agent {unknown[0]!r}: use claude, codex, antigravity or opencode")
        return 2
    found = [a for a in agents.detect() if a["id"] in connect.LABEL and a["installed"]]
    wanted = [a for a in found if not args.agents or a["id"] in args.agents]
    if not found:
        print("No agent CLI found (Claude Code, Codex, Antigravity CLI or opencode). Install one, then run `decomp connect`.")
        return 1
    for a in wanted:
        if args.list:
            print(f"{a['name']}: {'connected' if connect.status(a['id']) else 'not connected'}")
            continue
        try:
            connect.connect(a["id"])
            print(f"{a['name']}: connected")
        except (ValueError, OSError) as e:
            print(f"{a['name']}: {e}")
    if not args.list:
        print('Now ask your agent, for example: "decompile my game at ~/roms/game.z64"')
    return 0


def _api(path: str, body: dict | None = None) -> dict:
    """Call the running app's API (for commands that act on it, like `decomp share`)."""
    state = home_dir() / ".decomp" / "server.json"
    try:
        info = json.loads(state.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise SystemExit("Function_2_C_Decompiler isn't running: start it with `decomp --no-browser`") from None
    if not _alive(info.get("port", 0)):
        raise SystemExit("Function_2_C_Decompiler isn't running: start it with `decomp --no-browser`")
    req = urllib.request.Request(f"http://127.0.0.1:{info['port']}{path}", method="POST" if body is not None else "GET",
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Cookie": f"decomp_live={info['secret']}", "X-Decomp": "1",
                                          "Host": f"127.0.0.1:{info['port']}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise SystemExit(json.loads(e.read() or b"{}").get("error") or str(e)) from None


def _wait(job: str, what: str) -> dict:
    last = ""
    for _ in range(7200):
        st = _api(f"/api/job?id={job}")
        if st["log"] and st["log"][-1] != last:
            last = st["log"][-1]
            print(f"  {last}")
        if st["state"] != "running":
            break
        time.sleep(0.5)
    if st["state"] != "done":
        raise SystemExit(st.get("error") or f"{what} failed")
    return st["result"]


def host(args) -> int:
    """One command for a home PC or a server: run Function_2_C_Decompiler in the background, import your copy of the game and open
    a room for your team. Prints the invite link."""
    from .bridge import ensure_app

    game = Path(args.game).expanduser()
    if not game.is_file():
        raise SystemExit(f"no file at {game}")
    if not args.own_copy:
        if not sys.stdin.isatty():
            raise SystemExit("confirm that this is your own legally obtained copy of the game: add --own-copy")
        if input(f"Is {game.name} your own legally obtained copy of the game? [y/N] ").strip().lower() not in ("y", "yes"):
            raise SystemExit("Function_2_C_Decompiler only works with your own copy of a game")
    if args.service:
        from . import service

        print(service.install())
    ensure_app(home_dir())
    print(f"importing {game.name}")
    slug = _wait(_api(f"/api/import?confirmed=1&path={urllib.parse.quote(str(game))}", {})["job"], "importing")["slug"]
    print(f"project: {slug}")
    args.project = slug
    return share(args)


def join(args) -> int:
    """Join a team's room with your own copy of the game (Function_2_C_Decompiler starts in the background if needed)."""
    from .bridge import ensure_app

    game = Path(args.game).expanduser()
    if not game.is_file():
        raise SystemExit(f"no file at {game}")
    if not args.own_copy:
        if not sys.stdin.isatty():
            raise SystemExit("confirm that this is your own legally obtained copy of the game: add --own-copy")
        if input(f"Is {game.name} your own legally obtained copy of the game? [y/N] ").strip().lower() not in ("y", "yes"):
            raise SystemExit("Function_2_C_Decompiler only works with your own copy of a game")
    info = ensure_app(home_dir())
    q = urllib.parse.urlencode({"link": args.link, "name": args.name, "confirmed": "1", "path": str(game.resolve())})
    req = urllib.request.Request(f"http://127.0.0.1:{info['port']}/api/collab/join?{q}", method="POST",
                                 data=b"", headers={"Cookie": f"decomp_live={info['secret']}", "X-Decomp": "1",
                                                                  "Host": f"127.0.0.1:{info['port']}",
                                                                  "Content-Type": "application/octet-stream"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            job = json.loads(r.read())["job"]
    except urllib.error.HTTPError as e:
        raise SystemExit(json.loads(e.read() or b"{}").get("error") or str(e)) from None
    slug = _wait(job, "joining")["slug"]
    print(f"In the room as {args.name}: project {slug}. Start agents in the app, or ask your own agent (decomp connect).")
    return 0


def service_cmd(args) -> int:
    from . import service

    if args.action == "install":
        print(service.install())
    elif args.action == "remove":
        print(service.remove())
    else:
        print("Function_2_C_Decompiler runs as a service" if service.installed() else "Function_2_C_Decompiler doesn't run as a service")
    return 0


def share(args) -> int:
    """Share a project with a team from this computer or a server (decomp --no-browser keeps running)."""
    state = _api("/api/state")
    slugs = [p["slug"] for p in state["projects"]]
    if args.project not in slugs:
        raise SystemExit(f"no project {args.project!r}; projects here: {', '.join(slugs) or 'none'}")
    body = {"slug": args.project, "visibility": "public" if args.public else "private", "approve": args.approve,
            "mode": "address" if args.address else "tunnel", "address": args.address or "", "port": args.port}
    result = _wait(_api("/api/collab/start", body)["job"], "sharing")
    print(f"Sharing {args.project} ({body['visibility']}{', you approve each member' if args.approve else ''}).")
    print(f"Invite link: {result['link']}")
    print("Teammates open Function_2_C_Decompiler, choose Join a friend's room, paste the link and pick their own copy of the game.")
    return 0


def shortcut(args) -> int:
    from .launcher import install_launcher

    if hostenv.runtime() != "native":
        print("the installer adds Function_2_C_Decompiler to your computer's menu (this is Function_2_C_Decompiler's own Linux)")
        return 0

    print(install_launcher())
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="decomp", description="Function_2_C_Decompiler: your AI agents decompile your games, matching byte for byte")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--no-browser", action="store_true", help="don't open the browser")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("setup", help="install the compilers and tools this computer needs")
    tc = sub.add_parser("toolchain", help="list, install or locate one pinned compiler or tool (sha256-verified)")
    tcsub = tc.add_subparsers(dest="tc_cmd", required=True)
    tcsub.add_parser("list", help="show every toolchain and whether it is installed")
    ti = tcsub.add_parser("install", help="download, verify and install a toolchain")
    ti.add_argument("id")
    ti.add_argument("--accept-license", action="store_true",
                    help="required for proprietary toolchains: running them is your own licensing decision")
    ti.add_argument("--force", action="store_true", help="reinstall even if present")
    tp = tcsub.add_parser("path", help="print a toolchain's install directory")
    tp.add_argument("id")
    sub.add_parser("stop", help="stop the running app")
    sa = sub.add_parser("shift-audit", help="what in an exported N64 project is pinned to an absolute address, so that growing code would break it (reads only)")
    sa.add_argument("tree", help="the export: a project folder, or its `source` folder (the one with build.json)")
    sa.add_argument("--json", action="store_true", help="print the whole report as JSON")
    sa.add_argument("--strict", action="store_true", help="exit 1 if any reference would break (it is about the references, not the layout)")
    sp = sub.add_parser("shift-prep", help="make an exported N64 project's jump tables and function pointers symbolic, without changing what it builds (previews unless --apply)")
    sp.add_argument("tree", help="the export: a project folder, or its `source` folder (the one with build.json)")
    sp.add_argument("--apply", action="store_true", help="make the changes (without it, only say what would change)")
    sp.add_argument("--json", action="store_true", help="print the plan as JSON")
    sp.add_argument("--layout", action="store_true", help="switch the build to the shifting layout (only once the references are ready: run --apply first)")
    rn = sub.add_parser("run", help="work on a project until N%% of it is matched (or a budget is spent); --resume carries on a stopped run")
    rn.add_argument("project", nargs="?", help="the project (default: the only one)")
    rn.add_argument("--until", metavar="N%", help="stop once this share of the functions open at the start is matched, 1 to 100")
    rn.add_argument("--until-budget", metavar="USD", help="stop once this run has spent this much (counted from its own start)")
    rn.add_argument("--resume", action="store_true", help="carry on the last run that stopped, from where it got to (a new run if there is none)")
    rn.add_argument("--agent", help="claude, codex, antigravity, opencode or api (default: the one you used last)")
    rn.add_argument("--count", type=int, help="how many agents at once")
    rn.add_argument("--model", help="the model for the agent")
    rn.add_argument("--endpoint", action="append", help="with --agent api: a saved endpoint's id; repeat to spread over several")
    rn.add_argument("--stop", action="store_true", help="end the run now; --resume carries on")
    rn.add_argument("--status", action="store_true", help="show the last run of the project")
    rn.add_argument("--detach", action="store_true", help="start the run and return at once")
    bk = sub.add_parser("backup", help="save a snapshot of your project work (safe while the app runs)")
    bk.add_argument("dest", nargs="?", help="a file, or a folder to put a timestamped file in (default: <home>/backups/)")
    bk.add_argument("--force", action="store_true", help="replace the destination if it already exists")
    bk.add_argument("--status", action="store_true", help="show the automatic backups instead: how many, the last one, the last restore test")
    rs = sub.add_parser("restore", help="replace your project work with a backup (stop the app first; your current work is kept)")
    rs.add_argument("file", help="a backup made by `decomp backup`")
    rs.add_argument("--yes", action="store_true", help="do it (without this, only say what would happen)")
    sub.add_parser("shortcut", help="add Function_2_C_Decompiler to your apps menu / desktop")
    sub.add_parser("url", help="print the address that opens the app (starts it if needed)")
    up = sub.add_parser("update", help="install the newest Function_2_C_Decompiler (the running app restarts into it)")
    up.add_argument("--check", action="store_true", help="only say whether there is one")
    ii = sub.add_parser("install-info", help=argparse.SUPPRESS)  # the installers: where updates come from
    ii.add_argument("--channel", choices=["release", "branch"], default="release")
    ii.add_argument("--branch", default="")
    ii.add_argument("--commit", default="")
    ii.add_argument("--repo", default="", help=argparse.SUPPRESS)  # ignored: this build updates only from its own repo
    c = sub.add_parser("connect", help="give your AI agents (Claude Code, Codex, Antigravity CLI, opencode) Function_2_C_Decompiler's tools")
    c.add_argument("agents", nargs="*", metavar="agent", help="claude, codex, antigravity (agy) or opencode (default: every one installed)")
    c.add_argument("--list", action="store_true", help="only show which are connected")
    sh = sub.add_parser("share", help="share a project with your team (the app must be running)")
    sh.add_argument("project", help="the project's slug (see the app, or `decomp share x` lists them)")
    sh.add_argument("--address", help="the address teammates use, e.g. http://my-server:6481 (default: a quick tunnel)")
    sh.add_argument("--port", type=int, default=6481, help="port for --address (default 6481)")
    sh.add_argument("--public", action="store_true", help="anyone with the address can join (default: invite link)")
    sh.add_argument("--approve", action="store_true", help="you let each new member in")
    ho = sub.add_parser("host", help="host a game for your team: import your copy and open a room (home PC or server)")
    ho.add_argument("game", help="your copy of the game (ROM, disc image or program file)")
    ho.add_argument("--own-copy", action="store_true", help="confirm it's your own legally obtained copy")
    ho.add_argument("--address", help="the address teammates use, e.g. http://my-server:6481 (default: a quick tunnel)")
    ho.add_argument("--port", type=int, default=6481, help="port for --address (default 6481)")
    ho.add_argument("--public", action="store_true", help="anyone with the address can join (default: invite link)")
    ho.add_argument("--approve", action="store_true", help="you let each new member in")
    ho.add_argument("--service", action="store_true", help="also run Function_2_C_Decompiler as a service that starts with the computer")
    jo = sub.add_parser("join", help="join a team's room with your own copy of the game")
    jo.add_argument("link", help="the invite link (or the room's address for a public room)")
    jo.add_argument("game", help="your copy of the same game")
    jo.add_argument("--name", required=True, help="your name in the room")
    jo.add_argument("--own-copy", action="store_true", help="confirm it's your own legally obtained copy")
    sv = sub.add_parser("service", help="run Function_2_C_Decompiler in the background, starting with the computer")
    sv.add_argument("action", choices=["install", "remove", "status"])
    m = sub.add_parser("mcp", help="serve Function_2_C_Decompiler to the AI agent you talk to (stdio MCP; starts the app if needed)")
    m.add_argument("--name", default=os.environ.get("DECOMP_AGENT_NAME") or "chat",
                   help="how this agent shows up in the app (e.g. claude-code; or set DECOMP_AGENT_NAME)")
    args = ap.parse_args(argv)
    __import__("decompnet").utf8_output()
    if args.cmd == "mcp":
        from .bridge import main as bridge
        return bridge(args.name)
    handler = {"setup": setup, "toolchain": toolchain_cmd, "stop": stop, "run": work_cmd, "shift-audit": shift_audit_cmd, "shift-prep": shift_prep_cmd, "backup": backup_cmd, "restore": restore_cmd, "shortcut": shortcut, "connect": connect_agents, "share": share,
               "host": host, "join": join, "service": service_cmd, "url": url_cmd, "update": update_cmd,
               "install-info": install_info}.get(args.cmd, run)
    try:
        code = handler(args)
        if sys.stdout is not None:
            sys.stdout.flush()  # piped output is buffered: the write that fails would otherwise happen as the interpreter exits, out of reach
        return code
    except BrokenPipeError:  # `decomp backup --status | head`: the reader went away on purpose. Not an error, and no traceback.
        if sys.stdout is sys.__stdout__:  # the real standard output of this process (not a capture or a stream someone else gave us)
            try:  # point it at nowhere so that flushing it when the interpreter exits cannot raise the same error again
                os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
            except (OSError, ValueError):
                pass
        return 0


if __name__ == "__main__":
    sys.exit(main())
