"""ESL (light plugin) tooling for Skyrim SE recipes. Python 3.11+, standard library only.

Usage:
    python tools/esl.py inspect <plugin> [<plugin> ...] [--json]
    python tools/esl.py scaffold <archive> --game <SkyrimSE.exe version> [--write]

inspect   reports each plugin's header, new records and ESL verdict.
scaffold  reads a mod archive (zip natively; 7z and rar through bsdtar, built into Windows 10+),
          inspects every plugin in it and prints a recipe. --write saves it to mods/<slug>/recipe.toml.
          Reads Mod Organizer's <archive>.meta and the FOMOD info.xml when present.
"""

from __future__ import annotations

import argparse
import configparser
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath

REPO_ROOT = Path(__file__).resolve().parent.parent

# --------------------------------------------------------------------------- plugin format

RECORD_HEADER = struct.Struct("<4sIII4xHH")  # type, data size, flags, FormID, version control, form version, unknown
SUBRECORD_HEADER = struct.Struct("<4sH")
HEADER_SIZE = 24

FLAG_MASTER = 0x1
FLAG_LIGHT = 0x200

LEGACY_LIGHT_MIN = 0x800  # header 1.70: object IDs 0x800-0xFFF
EXTENDED_LIGHT_MIN = 0x001  # header 1.71 (1.6.1130+): low bound reported as 0x000 or 0x001, keep the strict one
LIGHT_MAX = 0xFFF
WORLD_RECORDS = {"CELL", "WRLD"}
PLUGIN_SUFFIXES = (".esp", ".esm", ".esl")


class ToolError(Exception):
    pass


@dataclass
class PluginReport:
    file: str
    sha256: str
    header_version: str
    master_flag: bool
    light_flag: bool
    masters: list[str]
    records: int
    new_records: int
    new_min_object_id: str | None
    new_max_object_id: str | None
    new_world_records: dict[str, int] = field(default_factory=dict)
    verdict: str = ""
    reason: str = ""


def _read_header(data: bytes) -> tuple[float, int, list[str]]:
    rtype, size, flags, _, _, _ = RECORD_HEADER.unpack_from(data, 0)
    if rtype != b"TES4":
        raise ToolError("not a plugin: missing TES4 header")
    pos, end = HEADER_SIZE, HEADER_SIZE + size
    version, masters, big_size = None, [], None
    while pos < end:
        stype, ssize = SUBRECORD_HEADER.unpack_from(data, pos)
        pos += SUBRECORD_HEADER.size
        if big_size is not None:
            ssize, big_size = big_size, None
        payload = data[pos : pos + ssize]
        pos += ssize
        if stype == b"XXXX":
            big_size = struct.unpack_from("<I", payload)[0]
        elif stype == b"HEDR":
            version = struct.unpack_from("<f", payload)[0]
        elif stype == b"MAST":
            masters.append(payload.rstrip(b"\0").decode("cp1252"))
    if version is None:
        raise ToolError("TES4 header without HEDR")
    return version, flags, masters


def inspect_bytes(name: str, data: bytes) -> PluginReport:
    try:
        version, flags, masters = _read_header(data)
    except struct.error as exc:
        raise ToolError(f"{name}: truncated header") from exc
    own_index = len(masters)

    records = 0
    new_ids: list[int] = []
    world: dict[str, int] = {}
    pos = HEADER_SIZE + RECORD_HEADER.unpack_from(data, 0)[1]
    while pos < len(data):
        if pos + HEADER_SIZE > len(data):
            raise ToolError(f"{name}: truncated header at offset {pos:#x}")
        rtype = data[pos : pos + 4]
        if rtype == b"GRUP":
            pos += HEADER_SIZE  # groups only nest records: walk into them
            continue
        _, size, _, form_id, _, _ = RECORD_HEADER.unpack_from(data, pos)
        if pos + HEADER_SIZE + size > len(data):
            raise ToolError(f"{name}: record at offset {pos:#x} overruns the end of the file")
        records += 1
        if form_id >> 24 >= own_index:
            new_ids.append(form_id & 0xFFFFFF)
            rname = rtype.decode("ascii", "replace")
            if rname in WORLD_RECORDS:
                world[rname] = world.get(rname, 0) + 1
        pos += HEADER_SIZE + size

    report = PluginReport(
        file=name,
        sha256=hashlib.sha256(data).hexdigest(),
        header_version=f"{version:.2f}",
        master_flag=bool(flags & FLAG_MASTER),
        light_flag=bool(flags & FLAG_LIGHT),
        masters=masters,
        records=records,
        new_records=len(new_ids),
        new_min_object_id=f"{min(new_ids):06X}" if new_ids else None,
        new_max_object_id=f"{max(new_ids):06X}" if new_ids else None,
        new_world_records=world,
    )
    report.verdict, report.reason = _verdict(report, new_ids)
    return report


def inspect(path: Path) -> PluginReport:
    return inspect_bytes(path.name, path.read_bytes())


def _verdict(report: PluginReport, new_ids: list[int]) -> tuple[str, str]:
    if report.light_flag:
        return "light", "already ESL-flagged"
    if report.new_world_records:
        found = " and ".join(f"{n} new {t} record{'s' if n > 1 else ''}" for t, n in sorted(report.new_world_records.items()))
        return "none", f"adds {found}"
    capacity = LIGHT_MAX - EXTENDED_LIGHT_MIN + 1
    if len(new_ids) > capacity:
        return "none", f"{len(new_ids)} new records, above the light capacity ({capacity})"
    if not new_ids:
        return "flag", "no new records"
    low, high = min(new_ids), max(new_ids)
    if high > LIGHT_MAX or low < EXTENDED_LIGHT_MIN:
        return "compact", f"object IDs {low:06X}-{high:06X} outside the light range"
    if low >= LEGACY_LIGHT_MIN or report.header_version == "1.71":
        return "flag", f"object IDs {low:06X}-{high:06X} already in range for header {report.header_version}"
    return "flag-1.71", f"object IDs from {low:06X}: needs header 1.71 (1.6.1130+) or compaction to 0x800+"


# --------------------------------------------------------------------------- archives


def _bsdtar() -> str:
    system_tar = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "tar.exe"
    if system_tar.is_file():
        return str(system_tar)  # bsdtar: reads 7z and rar, unlike a GNU tar found first on PATH
    found = shutil.which("bsdtar")
    if found:
        return found
    raise ToolError("no bsdtar found to read this archive: extract it and use `inspect` on its plugins")


def read_members(archive: Path, wanted) -> dict[str, bytes]:
    """Return {path inside the archive: bytes} for every member whose path satisfies `wanted`."""
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            return {n: z.read(n) for n in z.namelist() if not n.endswith("/") and wanted(n)}
    tar = _bsdtar()
    listing = subprocess.run([tar, "-tf", str(archive)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if listing.returncode != 0:
        raise ToolError(f"cannot list {archive.name}: {listing.stderr.strip()}")
    names = [n for n in listing.stdout.splitlines() if n and not n.endswith("/") and wanted(n)]
    if not names:
        return {}
    with tempfile.TemporaryDirectory(prefix="esl-") as tmp:
        extract = subprocess.run([tar, "-xf", str(archive), "-C", tmp, *names], capture_output=True, text=True)
        if extract.returncode != 0:
            raise ToolError(f"cannot extract {archive.name}: {extract.stderr.strip()}")
        return {n: (Path(tmp) / n).read_bytes() for n in names}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# --------------------------------------------------------------------------- recipe scaffolding

NEXUS_DOMAINS = {"skyrimse": "skyrimspecialedition", "skyrimspecialedition": "skyrimspecialedition"}


@dataclass
class Source:
    mod_name: str = "TODO"
    author: str = "TODO"
    mod_url: str = "TODO"
    file_url: str = "TODO"
    version: str = "TODO"


def _mo2_meta(archive: Path) -> dict[str, str]:
    meta = archive.with_name(archive.name + ".meta")
    if not meta.is_file():
        return {}
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    parser.read(meta, encoding="utf-8")
    if not parser.has_section("General"):
        return {}
    return {k: v.strip('"') for k, v in parser["General"].items()}


def _fomod_info(archive: Path) -> dict[str, str]:
    members = read_members(archive, lambda n: n.lower().replace("\\", "/").endswith("fomod/info.xml"))
    if not members:
        return {}
    raw = next(iter(members.values()))
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig", "replace")
    return {k.lower(): v.strip() for k, v in re.findall(r"<(Name|Author|Website)[^>]*>([^<]*)<", text)}


def _version_from_name(file_name: str, mod_id: str) -> str | None:
    if not mod_id:
        return None
    legacy = re.search(rf"-{mod_id}-(.+?)-\d{{9,11}}\.[^.]+$", file_name)  # Name-123-1-2-0-1661635617.zip
    if legacy:
        return legacy.group(1).replace("-", ".")
    current = re.search(rf" {mod_id} (\S+) \d{{4}}-\d{{2}}-\d{{2}}T", file_name)  # Name 123 1.2.0 2026-06-23T03-21Z x.7z
    return current.group(1) if current else None


def describe_source(archive: Path) -> Source:
    meta, fomod = _mo2_meta(archive), _fomod_info(archive)
    src = Source()
    src.mod_name = meta.get("modName") or fomod.get("name") or src.mod_name
    src.author = fomod.get("author") or src.author
    mod_id, file_id = meta.get("modID", ""), meta.get("fileID", "")
    domain = NEXUS_DOMAINS.get(meta.get("gameName", "").lower())
    if domain and mod_id and mod_id != "0":
        src.mod_url = f"https://www.nexusmods.com/{domain}/mods/{mod_id}"
        if file_id and file_id != "0":
            src.file_url = f"{src.mod_url}?tab=files&file_id={file_id}"
    elif fomod.get("website"):
        src.mod_url = fomod["website"]
    src.version = _version_from_name(archive.name, mod_id) or meta.get("version") or src.version
    return src


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "mod"


def _toml(value) -> str:
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)  # a JSON string is a valid TOML basic string
    if isinstance(value, list):
        return "[" + ", ".join(_toml(v) for v in value) + "]"
    return str(value)


def _plugin_fields(path: str, report: PluginReport) -> list[tuple[str, object]]:
    fields: list[tuple[str, object]] = [
        ("file", report.file),
        ("path", path),
        ("sha256", report.sha256),
        ("new_records", report.new_records),
    ]
    if report.verdict == "light":
        return fields + [("conversion", "native"), ("header", report.header_version)]
    if report.verdict == "none":
        return fields + [("conversion", "none"), ("reason", report.reason)]
    conversion = "compact" if report.verdict == "compact" else "flag"
    return fields + [("conversion", conversion), ("status", "pending"), ("reason", report.reason)]


def _notes(reports: list[PluginReport]) -> str | None:
    extended = sorted(
        r.file for r in reports if (r.verdict == "light" and r.header_version == "1.71") or r.verdict == "flag-1.71"
    )
    if not extended:
        return None
    return "Header 1.71 (extended light range): needs Skyrim SE 1.6.1130+, or BEES on 1.5.97-1.6.659: " + ", ".join(extended) + "."


def scaffold(archive: Path, game: str) -> tuple[str, str]:
    """Return (slug, recipe TOML) for an archive."""
    plugins = read_members(archive, lambda n: n.lower().endswith(PLUGIN_SUFFIXES))
    if not plugins:
        raise ToolError(f"{archive.name}: no plugin inside")
    reports = [(p.replace("\\", "/"), inspect_bytes(PurePosixPath(p.replace("\\", "/")).name, d)) for p, d in plugins.items()]
    reports.sort(key=lambda item: item[0].lower())
    src = describe_source(archive)

    lines = ["#:schema ../../schema/recipe.schema.json", "schema = 1"]
    notes = _notes([r for _, r in reports])
    if notes:
        lines.append(f"notes = {_toml(notes)}")
    lines += ["", "[mod]", f"name = {_toml(src.mod_name)}", f"author = {_toml(src.author)}", f"url = {_toml(src.mod_url)}"]
    lines += [
        "",
        "[source]",
        f"file = {_toml(archive.name)}",
        f"url = {_toml(src.file_url)}",
        f"version = {_toml(src.version)}",
        f"sha256 = {_toml(_sha256_file(archive))}",
    ]
    lines += ["", "[environment]", f"game = {_toml(game)}", f"tools = {_toml(['tools/esl.py'])}"]
    for path, report in reports:
        lines += ["", "[[plugins]]"] + [f"{k} = {_toml(v)}" for k, v in _plugin_fields(path, report)]
    return slugify(src.mod_name), "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- CLI


def _print_reports(reports: list[PluginReport]) -> None:
    for r in reports:
        flags = "+".join(f for f, on in (("ESM", r.master_flag), ("ESL", r.light_flag)) if on) or "-"
        ids = f"{r.new_min_object_id}-{r.new_max_object_id}" if r.new_records else "-"
        print(r.file)
        print(f"  sha256   {r.sha256}")
        print(f"  header   {r.header_version}  flags {flags}  masters {len(r.masters)}")
        print(f"  records  {r.records} ({r.new_records} new, object IDs {ids})")
        print(f"  verdict  {r.verdict}: {r.reason}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    p_inspect = sub.add_parser("inspect", help="report ESL eligibility of plugins")
    p_inspect.add_argument("plugins", nargs="+", type=Path)
    p_inspect.add_argument("--json", action="store_true", help="machine-readable output")

    p_scaffold = sub.add_parser("scaffold", help="draft a recipe from a mod archive")
    p_scaffold.add_argument("archive", type=Path)
    p_scaffold.add_argument("--game", required=True, help="SkyrimSE.exe version, e.g. 1.6.1170")
    p_scaffold.add_argument("--write", action="store_true", help="save to mods/<slug>/recipe.toml (never overwrites)")

    args = parser.parse_args(argv)
    try:
        if args.command == "inspect":
            reports = [inspect(p) for p in args.plugins]
            if args.json:
                print(json.dumps([asdict(r) for r in reports], indent=2))
            else:
                _print_reports(reports)
        else:
            slug, recipe = scaffold(args.archive, args.game)
            if not args.write:
                sys.stdout.write(recipe)
                return 0
            target = REPO_ROOT / "mods" / slug / "recipe.toml"
            if target.exists():
                raise ToolError(f"{target.relative_to(REPO_ROOT)} already exists")
            target.parent.mkdir(parents=True)
            target.write_text(recipe, encoding="utf-8", newline="\n")
            print(target.relative_to(REPO_ROOT).as_posix())
    except (OSError, ToolError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
