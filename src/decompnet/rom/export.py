"""Export a ROM project as a rebuildable source tree: the base for ports and mods.

The tree is a normal decomp project. splat's assembly for every function and all data (with the project's names),
the matched functions as C, a linker script and a build script that rebuilds the game's image and checks it against
the original byte for byte. Each function is its own object: a matched one is compiled exactly the way Function_2_C_Decompiler
verified it, the rest are assembled. Data stays labeled assembly; a matched function's own constants (strings,
jump tables) are mapped onto the game's copy at the addresses the matcher verified, so nothing is duplicated.

Anyone can keep working on it outside Function_2_C_Decompiler: edit src/, run build.py, and the build says whether it still
matches.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
from bisect import bisect_left, bisect_right
from pathlib import Path

import yaml

from .. import HOME_URL, elfobj, toolchains
from ..forks import csource
from ..limits import capped
from . import match
from .symbols import AUTO_NAME

AS_FLAGS = {
    "n64": ["-EB", "-march=vr4300", "-mabi=32"],
    "psx": ["-EL", "-march=r3000", "-mabi=32"],
    "ps2": ["-EL", "-march=r5900", "-mabi=eabi"],
}
LD_ENDIAN = {"n64": "-EB", "psx": "-EL", "ps2": "-EL"}
IMAGE_EXT = {"n64": ".z64", "psx": ".exe", "ps2": ".bin"}
_ADDR_COMMENT = re.compile(r"/\*\s*([0-9A-F]+)\s+([0-9A-F]{8})\b")
_BSS_COMMENT = re.compile(r"/\*\s*([0-9A-F]{8})\s*\*/\s*\.space")
_DEFINES = re.compile(r"^\s*(?:glabel|dlabel|jlabel|alabel|ehlabel)\s+(\w+)|^\s*\.globl\s+(\w+)|^\s*(\w+):", re.M)
DISCARD = ["*(.reginfo)", "*(.MIPS.abiflags)", "*(.MIPS.options)", "*(.pdr)", "*(.comment)", "*(.mdebug*)",
           "*(.gnu.attributes)", "*(.note*)", "*(.gptab.*)"]


class ExportError(RuntimeError):
    pass


def _strip_extra_functions(net, proj, header: str, name: str, source: str, compiled):
    """Drop other function definitions from a compiled source and recompile it; return (source, compiled, extras)."""
    extra = [n for n in elfobj.list_functions(compiled.obj) if n != name]
    if extra:
        trimmed = csource.without(source, extra)
        if trimmed != source:
            again = net._compile(proj, header, trimmed)
            if again.ok:
                source, compiled = trimmed, again
                extra = [n for n in elfobj.list_functions(compiled.obj) if n != name]
    return source, compiled, extra


def _first_address(path: Path) -> tuple[int | None, int | None]:
    """(ROM offset, VRAM) of the first instruction or data word in a splat assembly file."""
    text = path.read_text(errors="replace", encoding="utf-8")
    m = _ADDR_COMMENT.search(text)
    if m:
        return int(m.group(1), 16), int(m.group(2), 16)
    m = _BSS_COMMENT.search(text)
    if m:
        return None, int(m.group(1), 16)
    return None, None


_CODE_SUBSEGMENTS = frozenset({"c", "cpp", "asm", "asmtu", "hasm", "textbin"})


class _SpanIndex:
    """Half-open integer spans with a sorted start list and prefix-maximum ends for overlap lookup."""

    def __init__(self, spans):
        ordered = sorted((lo, hi) for lo, hi in spans if hi > lo)
        self.starts = [lo for lo, _ in ordered]
        reach = []
        far = -1
        for _, hi in ordered:
            far = max(far, hi)
            reach.append(far)
        self.reach = reach

    def shift(self, offset: int, *, include_start: bool) -> int:
        """Return `offset`, or the first point past the span(s) overlapping it."""
        if not self.starts:
            return offset
        probe = bisect_right if include_start else bisect_left
        while True:
            i = probe(self.starts, offset) - 1
            if i < 0 or self.reach[i] <= offset:
                return offset
            offset = self.reach[i]

    def inside(self, offset: int) -> bool:
        """Whether `offset` lies strictly after a span's start and before its end."""
        return self.shift(offset, include_start=False) != offset


def _offset_of(entry) -> int | None:
    """Explicit integer ROM offset of a splat segment or subsegment, otherwise None."""
    if isinstance(entry, list):
        raw = entry[0] if entry else None
    elif isinstance(entry, dict):
        raw = entry.get("start")
    else:
        raw = None
    if isinstance(raw, int) and not isinstance(raw, bool):
        return raw
    return None


def _kind_of(entry) -> str | None:
    """Type name of a splat segment or subsegment, or None when it has no type."""
    if isinstance(entry, list):
        return str(entry[1]) if len(entry) > 1 else None
    if isinstance(entry, dict) and "type" in entry:
        return str(entry["type"])
    return None


def _moved_entry(entry, new_offset: int):
    """Copy `entry` with its start moved to `new_offset`; dict VRAM moves by the same delta."""
    if isinstance(entry, list):
        return [new_offset, *entry[1:]]
    copy = dict(entry)
    before = _offset_of(entry)
    copy["start"] = new_offset
    vram = copy.get("vram")
    if before is not None and isinstance(vram, int) and not isinstance(vram, bool):
        copy["vram"] = vram + new_offset - before
    return copy


def _next_offset(entries, fallback: int | None) -> int | None:
    for entry in entries:
        offset = _offset_of(entry)
        if offset is not None:
            return offset
    return fallback


def _room_before_bss(code_seg: dict, new_end: int) -> bool:
    """Whether a code segment can reach ROM end `new_end` without passing an explicit bss/sbss VRAM start."""
    start = _offset_of(code_seg)
    vram = code_seg.get("vram")
    if start is None or not isinstance(vram, int) or isinstance(vram, bool):
        return True
    end_vram = vram + (new_end - start)
    for sub in code_seg.get("subsegments") or ():
        if isinstance(sub, dict) and sub.get("type") in ("bss", "sbss"):
            bss_vram = sub.get("vram")
            if (isinstance(bss_vram, int) and not isinstance(bss_vram, bool)
                    and end_vram > bss_vram):
                return False
    return True


def _align_splat_boundaries(config: dict, spans: list[tuple[int, int]], image_size: int | None = None) -> bool:
    """Move splat's non-code boundaries past project functions that cross them, in place.

    Delay-slot recovery at import can extend a function beyond the boundary splat recorded in its config. When that
    function is matched in C its object overlaps the next data chunk. ROM offsets (not VRAM) identify the function
    even in overlays. Returns True when the config changed.
    """
    segment_list = config.get("segments")
    if not isinstance(segment_list, list):
        return False
    lookup = _SpanIndex(spans)
    if not lookup.starts:
        return False

    changed = False
    retained = []
    active_code: dict | None = None
    for pos, segment in enumerate(segment_list):
        offset = _offset_of(segment)
        kind = _kind_of(segment)
        if kind == "code":
            retained.append(segment)
            active_code = segment if isinstance(segment, dict) else None
            continue
        if active_code is not None and offset is not None and kind is not None and kind != "header":
            target = lookup.shift(offset, include_start=False)
            if target != offset and _room_before_bss(active_code, target):
                changed = True
                limit = _next_offset(segment_list[pos + 1:], image_size)
                if limit is not None and target >= limit:
                    continue
                segment = _moved_entry(segment, target)
        retained.append(segment)
        if kind is not None:
            active_code = None
    if changed:
        config["segments"] = retained

    for pos, segment in enumerate(retained):
        if not isinstance(segment, dict) or segment.get("type") != "code":
            continue
        subs = segment.get("subsegments")
        if not isinstance(subs, list) or not subs:
            continue
        segment_end = _next_offset(retained[pos + 1:], image_size)
        rewritten = []
        after_code = False
        subs_changed = False
        for i, sub in enumerate(subs):
            offset = _offset_of(sub)
            kind = _kind_of(sub)
            if offset is None or kind is None:
                rewritten.append(sub)
                continue
            if kind in _CODE_SUBSEGMENTS:
                target = (lookup.shift(offset, include_start=False)
                          if after_code else offset)
                if target != offset:
                    subs_changed = True
                    limit = _next_offset(subs[i + 1:], segment_end)
                    if limit is not None and target >= limit:
                        continue
                    sub = _moved_entry(sub, target)
                rewritten.append(sub)
                after_code = True
                continue
            if after_code:
                target = lookup.shift(offset, include_start=True)
                if target != offset:
                    subs_changed = True
                    limit = _next_offset(subs[i + 1:], segment_end)
                    if limit is not None and target >= limit:
                        continue
                    sub = _moved_entry(sub, target)
            rewritten.append(sub)
            after_code = False
        if subs_changed:
            segment["subsegments"] = rewritten
            changed = True

    return changed


def _target_path_yaml(text: str, base: str) -> str:
    """Set `options.target_path` in splat YAML text, parsing and re-dumping when no line matches."""
    rewritten, matches = re.subn(r"(^\s*target_path:\s*).*$", rf"\g<1>{base}", text, count=1, flags=re.M)
    if matches:
        return rewritten
    document = yaml.safe_load(text)
    if not isinstance(document, dict):
        document = {}
    options = document.get("options")
    if not isinstance(options, dict):
        options = {}
        document["options"] = options
    options["target_path"] = base
    return yaml.safe_dump(document, sort_keys=False, default_flow_style=False)


def _symbol_lines(net, proj) -> list[str]:
    """symbol_addrs.txt entries for every function and every named symbol, so splat writes the project's names.

    Named symbols strictly inside a function are skipped: splat would otherwise inject an inner label there that
    hides the symbol from the linker once the function exports as C."""
    syms = net.symbols(proj["id"])
    rows = net.store.all("SELECT name, vram, size FROM functions WHERE project_id=?", proj["id"])
    funcs = {r["vram"]: r for r in rows}
    function_spans = _SpanIndex(
        (r["vram"], r["vram"] + r["size"]) for r in rows if r["vram"] is not None and r["size"])
    lines = []
    for vram, r in sorted(funcs.items()):
        lines.append(f"{r['name']} = 0x{vram:08X}; // type:func")
    for s in sorted(syms.by_name.values(), key=lambda s: s.address):
        if s.address in funcs or AUTO_NAME.match(s.name) or function_spans.inside(s.address):
            continue
        lines.append(f"{s.name} = 0x{s.address:08X};")
    return lines


def _segments(config: dict) -> list[dict]:
    """Segments in ROM order with start/end offsets."""
    raw = config.get("segments", [])
    starts = []
    for seg in raw:
        starts.append(seg[0] if isinstance(seg, list) else seg.get("start"))
    out = []
    for i, seg in enumerate(raw):
        start = starts[i]
        end = next((s for s in starts[i + 1:] if s is not None), None)
        if isinstance(seg, list):
            if len(seg) == 1:
                continue  # the end marker
            seg = {"start": seg[0], "type": seg[1], "name": seg[2] if len(seg) > 2 else f"{seg[0]:X}"}
        out.append(dict(seg) | {"start": start, "end": end})
    return out


def export_rom(net, slug: str, out: Path, log=print) -> dict:
    """Write the rebuildable tree to `out`, build it once and report: {"path", "identical", "matched", ...}."""
    proj = net._project(slug)
    cfg = net.cfg(proj)
    platform = cfg.get("platform", "n64")
    if platform not in AS_FLAGS:
        raise ExportError(f"exporting a rebuildable project isn't supported for {platform} yet")
    work = Path(proj["root"])
    configs = sorted(work.glob("*.yaml"))
    if not configs:
        raise ExportError("this project has no splat configuration to export from")
    image_name = cfg["rom"]["file"]
    image = (work / image_name).read_bytes()

    if out.exists():
        keep = {".git"}
        for child in out.iterdir():
            if child.name not in keep:
                shutil.rmtree(child) if child.is_dir() else child.unlink()
    out.mkdir(parents=True, exist_ok=True)

    # 1. splat again, with the project's names
    log("writing the assembly with the project's names (splat)")
    shutil.copyfile(configs[0], out / "splat.yaml")
    rom_spans = [
        (int(r["rom_offset"]), int(r["rom_offset"]) + int(r["size"]))
        for r in net.store.all("SELECT rom_offset, size FROM functions WHERE project_id=?", proj["id"])
        if r["rom_offset"] is not None and r["size"]
    ]
    splat_cfg = yaml.safe_load((out / "splat.yaml").read_text(encoding="utf-8"))
    if isinstance(splat_cfg, dict) and _align_splat_boundaries(splat_cfg, rom_spans, image_size=len(image)):
        (out / "splat.yaml").write_text(yaml.safe_dump(splat_cfg, sort_keys=False, default_flow_style=None),
                                        encoding="utf-8")
    shutil.copyfile(work / image_name, out / image_name)
    for extra in ("reloc_addrs.txt",):
        if (work / extra).exists():
            shutil.copyfile(work / extra, out / extra)
    (out / "symbol_addrs.txt").write_text("\n".join(_symbol_lines(net, proj)) + "\n", encoding="utf-8")
    res = subprocess.run([sys.executable, "-m", "splat", "split", "splat.yaml"], cwd=out, capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    if res.returncode != 0:
        raise ExportError("splat failed:\n" + (res.stdout + res.stderr)[-1500:])
    escape_header_strings(out / "asm" / "header.s")
    for generated in (out / "src").glob("*.c"):
        generated.unlink()  # splat's INCLUDE_ASM files: this tree builds one object per function instead
    for ld in out.glob("*.ld"):
        ld.rename(out / f"splat-{ld.name}")

    # 2. which function is where, and which are matched
    rows = {r["vram"]: r for r in net.store.all("SELECT * FROM functions WHERE project_id=?", proj["id"])}
    units = net._unit_contexts(proj["id"])
    header = net._context(proj["id"])["header"]
    (out / "include").mkdir(exist_ok=True)
    (out / "include" / "common.h").write_text(header, encoding="utf-8")
    for u in units:
        (out / "include" / f"common_{u}.h").write_text(net._context(proj["id"], u)["header"], encoding="utf-8")
    functions = []
    for path in sorted((out / "asm" / "nonmatchings").glob("**/*.s")):
        rom_off, vram = _first_address(path)
        if vram is None:
            continue
        functions.append({"name": path.stem, "seg": path.parent.name, "vram": vram, "rom": rom_off,
                          "asm": path.relative_to(out).as_posix()})
    functions.sort(key=lambda f: f["vram"])

    objects, private, as_fallback = [], [], []
    for f in functions:
        row = rows.get(f["vram"])
        f["obj_asm"] = f"build/{Path(f['asm']).with_suffix('.o').as_posix()}"
        if row is None or row["status"] != "matched" or not row["matched_source"]:
            f["kind"] = "asm"
            continue
        unit = net._effective_unit(row, units)
        hdr = net._context(proj["id"], unit)["header"]
        source = row["matched_source"]
        compiled = net._compile(proj, hdr, source)
        if not compiled.ok:
            as_fallback.append((f["name"], "doesn't compile any more"))
            f["kind"] = "asm"
            continue
        # one object per function, placed at that address: any other definition would overlap what follows
        source, compiled, extra = _strip_extra_functions(net, proj, hdr, row["name"], source, compiled)
        if extra:
            as_fallback.append((f["name"], "defines other functions too"))
            f["kind"] = "asm"
            continue
        linked = match.link(compiled.obj, row["name"], net._rom_target(row), net.symbols(proj["id"]), net.reader(proj))
        if not linked.exact:
            as_fallback.append((f["name"], "no longer matches"))
            f["kind"] = "asm"
            continue
        bases, ok = {}, True
        for section, offsets in linked.placements.items():
            base = {addr - off for off, addr in offsets.items()}
            if len(base) != 1:
                ok = False
                break
            bases[section] = base.pop()
        if not ok:
            as_fallback.append((f["name"], "its own data isn't laid out like the game's"))
            f["kind"] = "asm"
            continue
        src = out / "src" / f["seg"] / f"{f['name']}.c"
        src.parent.mkdir(parents=True, exist_ok=True)
        include = "common.h" if not unit else f"common_{unit}.h"
        src.write_text(f'#include "{include}"\n\n{source.strip()}\n', encoding="utf-8")
        f["kind"] = "c"
        f["src"] = src.relative_to(out).as_posix()
        f["obj"] = f"build/src/{f['seg']}/{f['name']}.o"
        private += [(f["obj"], section, base) for section, base in bases.items()]

    # 3. everything else splat wrote: entry code, data, bss, binary blobs
    config = yaml.safe_load((out / "splat.yaml").read_text(encoding="utf-8"))
    segments = _segments(config)
    pieces = []  # (segment name, vram or None, rom offset or None, object, sections)
    for path in sorted((out / "asm").glob("*.s")) + sorted((out / "asm" / "data").glob("**/*.s")):
        rom_off, vram = _first_address(path)
        obj = f"build/{path.relative_to(out).with_suffix('.o').as_posix()}"
        objects.append({"kind": "asm", "src": path.relative_to(out).as_posix(), "obj": obj})
        pieces.append((path, vram, rom_off, obj))
    blobs = []
    for seg in segments:
        if seg.get("type") == "bin":
            name = seg.get("name") or f"{seg['start']:X}"
            blob = out / "assets" / f"{name}.bin"
            if not blob.exists():
                blob.parent.mkdir(exist_ok=True)
                blob.write_bytes(image[seg["start"]:seg["end"] or len(image)])
            stub = f"asm/bin/{name}.s"
            obj = f"build/asm/bin/{name}.o"
            objects.append({"kind": "asm", "src": stub, "obj": obj})
            blobs.append((seg, obj, stub, f"assets/{name}.bin"))

    # 4. what the linker needs: segments, pieces, functions, symbols (build.py writes game.ld from it)
    defined = set()
    for path in (out / "asm").glob("**/*.s"):
        defined.update(next(x for x in m.groups() if x) for m in _DEFINES.finditer(path.read_text(errors="replace",
                                                                                                  encoding="utf-8")))
    defined.update(f["name"] for f in functions)
    layout = []
    for seg in segments:
        kind = seg.get("type")
        name = re.sub(r"\W", "_", str(seg.get("name") or f"{seg['start']:X}"))
        if kind == "header" or (kind == "hasm" and "vram" not in seg):
            layout.append({"name": name, "kind": "raw", "start": seg["start"], "objects": [f"build/asm/{seg.get('name', 'header')}.o"]})
        elif kind == "bin":
            _, obj, stub, blob = next(b for b in blobs if b[0] is seg)
            layout.append({"name": name, "kind": "raw", "start": seg["start"], "objects": [obj], "stub": stub,
                           "incbin": blob})
        elif kind == "code":
            vram, start, end = int(seg["vram"]), int(seg["start"]), seg["end"] or 1 << 32
            data, bss = [], []
            for path, pv, prom, obj in pieces:
                if prom is not None and start <= prom < end:
                    data.append({"vram": pv, "obj": obj})
                elif prom is None and pv is not None and vram <= pv and path.name.endswith(".bss.s"):
                    bss.append({"vram": pv, "obj": obj})
            bss_vram = next((int(sub["vram"]) for sub in seg.get("subsegments", [])
                             if isinstance(sub, dict) and sub.get("type") == "bss" and "vram" in sub), None)
            layout.append({"name": name, "kind": "code", "start": start, "end": seg["end"], "vram": vram,
                           "bss_vram": bss_vram, "bss_size": int(seg.get("bss_size") or 0),
                           "pieces": sorted(data, key=lambda d: d["vram"]), "bss": sorted(bss, key=lambda d: d["vram"])})
    syms = net.symbols(proj["id"])
    absolute = {s.name: s.address for s in syms.by_name.values() if s.name not in defined}
    for auto in ("undefined_syms_auto.txt", "undefined_funcs_auto.txt"):
        p = out / auto
        if p.exists():
            for m in re.finditer(r"^\s*(\w+)\s*=\s*(0x[0-9A-Fa-f]+)\s*;", p.read_text(encoding="utf-8"), re.M):
                if m.group(1) not in defined:
                    absolute.setdefault(m.group(1), int(m.group(2), 16))
    for f in functions:
        absolute.update(unlisted_targets((out / f["asm"]).read_text(errors="replace", encoding="utf-8"), defined | set(absolute)))
    fn_json = []
    for f in functions:
        entry = {"name": f["name"], "seg": f["seg"], "vram": f["vram"], "rom": f["rom"], "asm": f["asm"]}
        if f["kind"] == "c":
            entry["c"] = f["src"]
            entry["own"] = {sec: base for (obj, sec, base) in private if obj == f["obj"]}
        fn_json.append(entry)

    # 5. build description, build script, objdiff, docs
    ext = IMAGE_EXT[platform]
    base = f"baserom{ext}"
    (out / image_name).rename(out / base)
    yml = out / "splat.yaml"
    yml.write_text(_target_path_yaml(yml.read_text(encoding="utf-8"), base), encoding="utf-8")
    build = {
        "title": proj["name"], "platform": platform, "image": base, "output": f"build/game{ext}",
        "sha1": hashlib.sha1(image).hexdigest(), "compiler": cfg["compiler"], "gp": cfg.get("gp") or 0,
        "big_endian": platform == "n64",
        "as_flags": [*AS_FLAGS[platform], "-G0", "-no-pad-sections", "-I", "include"],
        "ld_flags": [LD_ENDIAN[platform], "--no-check-sections"],
        "assembly": objects, "segments": layout, "functions": fn_json,
        "symbols": {k: v for k, v in sorted(absolute.items(), key=lambda kv: kv[1])},
    }
    (out / "build.json").write_text(json.dumps(build, indent=1), encoding="utf-8")
    shutil.copyfile(Path(__file__).with_name("export_build.py"), out / "build.py")
    units_json = []
    for f in functions:
        unit = {"name": f"{f['seg']}/{f['name']}", "target_path": f["obj_asm"],
                "metadata": {"complete": f["kind"] == "c", "source_path": f.get("src")}}
        if f["kind"] == "c":
            unit["base_path"] = f["obj"]
        units_json.append(unit)
    (out / "objdiff.json").write_text(json.dumps({"build_base": False, "build_target": False, "units": units_json}, indent=2),
                                      encoding="utf-8")
    matched = sum(1 for f in functions if f["kind"] == "c")
    _write_docs(out, proj["name"], platform, base, matched, len(functions), as_fallback)
    # everything made from the game itself stays local: build.py regenerates it from your copy
    (out / ".gitignore").write_text("build/\nbaserom*\nasm/\nassets/\n*.ld\n*_auto.txt\n.splat/\n*.d\n",
                                    encoding="utf-8")

    # 6. prove it
    log("building the exported project to check it rebuilds the game byte for byte")
    proc = subprocess.run(capped([sys.executable, "build.py"]), cwd=out, capture_output=True, text=True, timeout=3600,
                          encoding="utf-8", errors="replace")
    identical = proc.returncode == 0 and "identical" in proc.stdout
    if not identical:
        log((proc.stdout + proc.stderr)[-3000:])
    return {"path": str(out), "identical": identical, "matched": matched, "functions": len(functions),
            "fallback": as_fallback, "log": (proc.stdout + proc.stderr)[-3000:]}


def _write_docs(out: Path, title: str, platform: str, base: str, matched: int, total: int, fallback) -> None:
    names = {"n64": "Nintendo 64", "psx": "PlayStation", "ps2": "PlayStation 2"}
    notes = "".join(f"\n- `{n}`: kept as assembly, {why}" for n, why in fallback)
    (out / "README.md").write_text(f"""# {title} (decompilation)

A matching decompilation of {title} for the {names[platform]}, started with [Function_2_C_Decompiler]({HOME_URL}).
{matched} of {total} functions are C that compiles to exactly the original code; the rest are still assembly.
`build.py` rebuilds the game from this tree and checks it against your original, byte for byte.

## Build

1. Put your own copy of the game here as `{base}` (it is in `.gitignore`; never commit it).
2. `python build.py` (needs Function_2_C_Decompiler installed from {HOME_URL} for the period compiler and assembler).

## Layout

| Path | What it is |
| :-- | :-- |
| `src/<segment>/<function>.c` | Decompiled functions, one per file, each matching the original. |
| `asm/nonmatchings/` | Assembly of every function (the target for the decompiled ones). |
| `asm/data/`, `asm/*.s`, `assets/` | Data, start-up code and binary parts, still as assembly or binary. |
| `include/common.h` | Types, structs and prototypes worked out so far. |
| `game.ld` | Places every function and data block at its original address. |
| `build.json`, `build.py` | How each file is built, and the build. |
| `objdiff.json` | Per-function units for [objdiff](https://github.com/encounter/objdiff). |

Keep going with any tool: write a function in C under `src/`, add it to `build.json` (see the existing entries),
run `build.py`. When it says *identical*, the function matches. This is the base for ports and mods: once
everything is C, the game can be rebuilt, changed and moved to other platforms.

The game's code and data belong to their rights holder: keep this tree to yourself unless you have the right to
share it.{chr(10) + chr(10) + '## Notes' + notes if notes else ''}
""", encoding="utf-8")
    (out / "AGENTS.md").write_text("""# Working on this decompilation

- Goal: C that the original compiler turns into exactly the original bytes. `python build.py` must end with
  "identical".
- Pick a function from `asm/nonmatchings/`, write it as `src/<segment>/<name>.c` (one function, `#include
  "common.h"` first), add an entry `{"kind": "c", "src": ..., "obj": ...}` to `build.json` objects and point the
  function's line in `game.ld` at the new object.
- Shared types and prototypes go in `include/common.h`. Never edit `baserom*`, `asm/` or the addresses in
  `game.ld` to force a match.
""", encoding="utf-8")


_ASCII_LINE = re.compile(r'^(\s*\.ascii\s+")(.*)("\s*(?:/\*.*)?)$')
_UNPRINTABLE = re.compile(r"[^\x20-\x7e]")


def escape_header_strings(path: Path) -> None:
    """splat writes the header's text fields into `.ascii "..."` as the raw bytes. A ROM whose internal name is empty (all zero bytes) or has bytes that are not printable ASCII then makes
    asm/header.s something the assembler refuses ("unrecognized opcode"), so the export could not rebuild the game. Escape those bytes as octal: the same bytes, assembled the same."""
    if not path.exists():
        return
    lines = path.read_text(encoding="utf-8", errors="replace").split("\n")
    for i, line in enumerate(lines):
        if m := _ASCII_LINE.match(line):
            lines[i] = m.group(1) + _UNPRINTABLE.sub(lambda c: f"\\{ord(c.group()) & 0xFF:03o}", m.group(2)) + m.group(3)
    path.write_text("\n".join(lines), encoding="utf-8")


def unlisted_targets(asm: str, known: set[str]) -> dict[str, int]:
    """Jumps and calls to an automatically named address (`func_8400103C`) that nobody defined: splat's auto lists miss some, for example from data it read as code. The name spells the address."""
    found = {}
    for m in re.finditer(r"\b(?:jal|j)\s+(\w+)\s*$", asm, re.M):
        if m.group(1) not in known and (auto := AUTO_NAME.match(m.group(1))):
            found[m.group(1)] = int(auto.group(1), 16)
    return found


def only_function(source: str, keep: str) -> str:
    """`source` without the definitions of functions other than `keep` (prototypes, types, data and preprocessor lines stay)."""
    masked = list(source)  # same length as the source, with comments and literals blanked, so braces in them don't count
    i, n = 0, len(source)
    while i < n:
        two = source[i:i + 2]
        if two == "/*":
            j = source.find("*/", i + 2)
            j = n if j < 0 else j + 2
        elif two == "//":
            j = source.find("\n", i)
            j = n if j < 0 else j
        elif source[i] in "\"'":
            j = i + 1
            while j < n and source[j] != source[i] and source[j] != "\n":
                j += 2 if source[j] == "\\" else 1
            j = min(j + 1, n)
        else:
            i += 1
            continue
        for k in range(i, j):
            if masked[k] != "\n":
                masked[k] = " "
        i = j
    text = "".join(masked)
    out, start, depth, i = [], 0, 0, 0
    while i < n:
        c = text[i]
        if depth == 0 and not text[start:i].strip() and c == "#":  # a preprocessor line (with its continuations) is its own piece
            j = i
            while j < n and (text[j] != "\n" or text[j - 1] == "\\"):
                j += 1
            out.append(source[start:j])
            start = i = j
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                head = text[start:text.index("{", start)]
                if head.rstrip().endswith(")") and "=" not in head:  # a function definition, not a struct or an initialiser
                    name = re.findall(r"(\w+)\s*\(", head)
                    if name and name[0] != keep:
                        start = i + 1
                        i += 1
                        continue
                out.append(source[start:i + 1])
                start = i + 1
        elif c == ";" and depth == 0:
            out.append(source[start:i + 1])
            start = i + 1
        i += 1
    out.append(source[start:])
    return "".join(out)
