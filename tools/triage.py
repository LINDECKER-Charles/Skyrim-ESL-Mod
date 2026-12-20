"""Sort the mods of a Mod Organizer 2 instance by ESL status, ahead of a rebuild from fresh downloads.

Usage:
    python tools/triage.py --instance <MO2 instance> (--separator <name> | --mods-file <list> | <mod folder> ...)
                           [--profile Default] [--downloads <dir>] [--no-nexus] [--out triage.json]

For each mod folder (its name as Mod Organizer shows it):
  - inspects the plugins at its root (verdicts of tools/esl.py) and whether the profile activates them;
  - compares each one with the copies in the archive Mod Organizer installed it from (installationFile in meta.ini),
    and lists the other variants of that archive, such as an ESL-flagged FOMOD option;
  - lists the plugins of the instance that use it as a master, and the other mods that ship a plugin of the same
    name (with the one Mod Organizer serves);
  - unless --no-nexus, reads the mod's files and description on Nexus Mods (public GraphQL API, no key) and searches
    pages named like it, keeping what mentions ESL / ESPFE. These are leads: read each one before calling it an ESL
    version.
Writes JSON (facts only, no judgement) to --out or stdout. Python 3.11+, standard library only.
"""

from __future__ import annotations

import argparse
import configparser
import json
import re
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path, PurePosixPath

from esl import NEXUS_DOMAINS, PLUGIN_SUFFIXES, PluginReport, ToolError, inspect, inspect_bytes, read_masters, read_members

# --------------------------------------------------------------------------- Mod Organizer instance


@dataclass
class Instance:
    mods: Path
    downloads: Path
    profile: Path

    @classmethod
    def open(cls, base: Path, profile: str, downloads: Path | None) -> Instance:
        inst = cls(base / "mods", downloads or base / "downloads", base / "profiles" / profile)
        for path in (inst.mods, inst.profile):
            if not path.is_dir():
                raise ToolError(f"{path} not found: --instance must be the folder holding mods/ and profiles/")
        return inst

    def active_plugins(self) -> set[str]:
        """Lower-case names ticked in plugins.txt (a leading * marks an active plugin)."""
        path = self.profile / "plugins.txt"
        if not path.is_file():
            return set()
        lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        return {line[1:].strip().lower() for line in lines if line.startswith("*")}

    def modlist(self) -> list[tuple[str, bool]]:
        """(entry, enabled) from modlist.txt, highest priority first; separators end with _separator."""
        path = self.profile / "modlist.txt"
        if not path.is_file():
            return []
        lines = path.read_text(encoding="utf-8-sig").splitlines()
        return [(line[1:], line[0] in "+*") for line in lines if line and line[0] in "+-*"]

    def separator(self, name: str) -> list[str]:
        """Mods under a separator. modlist.txt runs from highest to lowest priority: a separator closes its group."""
        wanted = name.removesuffix("_separator").lower()
        group: list[str] = []
        for entry, _ in self.modlist():
            if entry.endswith("_separator"):
                if entry.removesuffix("_separator").lower() == wanted:
                    return list(reversed(group))  # top to bottom, as Mod Organizer shows them
                group = []
            else:
                group.append(entry)
        raise ToolError(f"separator {name!r} not found in {self.profile / 'modlist.txt'}")


def _ini(path: Path) -> configparser.ConfigParser:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    if path.is_file():
        parser.read(path, encoding="utf-8")
    return parser


def _meta(folder: Path) -> dict:
    ini = _ini(folder / "meta.ini")
    general = ini["General"] if ini.has_section("General") else {}
    installed = ini["installedFiles"] if ini.has_section("installedFiles") else {}
    return {
        "mod_id": max(int(general.get("modid", "0") or 0), 0),  # 0 or -1: not from Nexus
        "game": NEXUS_DOMAINS.get(general.get("gamename", "").lower(), ""),
        "version": general.get("version", ""),
        "newest_version": general.get("newestversion", ""),
        "installation_file": general.get("installationfile", ""),
        "file_ids": sorted({int(v) for k, v in installed.items() if k.endswith("fileid") and v.isdigit()}),
    }


def _root_plugins(folder: Path) -> list[Path]:
    return sorted((p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in PLUGIN_SUFFIXES), key=lambda p: p.name.lower())


def _ids(report: PluginReport) -> str | None:
    return f"{report.new_min_object_id}-{report.new_max_object_id}" if report.new_records else None


def _summary(report: PluginReport) -> dict:
    return {
        "verdict": report.verdict,
        "reason": report.reason,
        "header": report.header_version,
        "new_records": report.new_records,
        "object_ids": _ids(report),
        "sha256": report.sha256,
    }


# --------------------------------------------------------------------------- whole-instance index


@dataclass
class InstanceIndex:
    dependents: dict[str, list[dict]]  # master (lower case) -> plugins of the instance that use it
    providers: dict[str, list[str]]  # plugin (lower case) -> mod folders that ship it at their root
    rank: dict[str, tuple[int, bool]]  # mod folder -> (priority, 0 = highest; enabled)

    @classmethod
    def build(cls, inst: Instance, active: set[str]) -> InstanceIndex:
        index = cls({}, {}, {name: (i, on) for i, (name, on) in enumerate(inst.modlist())})
        for folder in sorted(p for p in inst.mods.iterdir() if p.is_dir()):
            for plugin in _root_plugins(folder):
                index.providers.setdefault(plugin.name.lower(), []).append(folder.name)
                try:
                    masters = read_masters(plugin)
                except (OSError, ToolError, UnicodeDecodeError):
                    continue
                entry = {"mod": folder.name, "plugin": plugin.name, "active": plugin.name.lower() in active}
                for master in masters:
                    index.dependents.setdefault(master.lower(), []).append(entry)
        return index

    def same_name(self, plugin: str, folder: str) -> dict | None:
        """Other mods shipping a plugin of the same name, and the one Mod Organizer serves (enabled, highest priority)."""
        mods = self.providers.get(plugin.lower(), [])
        if len(mods) < 2:
            return None
        enabled = sorted((self.rank[m][0], m) for m in mods if self.rank.get(m, (0, False))[1])
        others = [{"mod": m, "enabled": self.rank.get(m, (0, False))[1]} for m in mods if m != folder]
        return {"others": others, "served_by": enabled[0][1] if enabled else None}


# --------------------------------------------------------------------------- files that name a plugin
# Renumbered FormIDs break every file that points at them by plugin name: list those files.

CONFIG_SUFFIXES = {".ini", ".json", ".toml", ".yaml", ".yml", ".txt", ".psc"}
ASSET_DIRS = {"meshes", "textures", "sound", "music", "interface", "video", "seq"}  # binary assets, walked apart
NAMED_FOLDERS = {  # kind -> folder that holds one subfolder or file per plugin
    "facegen": "meshes/actors/character/facegendata/facegeom/{plugin}",
    "facetint": "textures/actors/character/facegendata/facetint/{plugin}",
    "voice": "sound/voice/{plugin}",
    "seq": "seq/{stem}.seq",
}


def plugin_references(inst: Instance, plugins: list[str]) -> dict[str, list[dict]]:
    """Plugin (lower case) -> files of the instance (mods and overwrite) that name it: configs, FaceGen, voice, SEQ."""
    wanted = {p.lower() for p in plugins}
    refs: dict[str, list[dict]] = {}
    roots = sorted(p for p in inst.mods.iterdir() if p.is_dir()) + [inst.mods.parent / "overwrite"]
    for root in (r for r in roots if r.is_dir()):
        for plugin in wanted:
            for kind, pattern in NAMED_FOLDERS.items():
                if (root / pattern.format(plugin=plugin, stem=Path(plugin).stem)).exists():
                    refs.setdefault(plugin, []).append({"mod": root.name, "kind": kind, "path": pattern.format(plugin=plugin, stem=Path(plugin).stem)})
        for path in _config_files(root):
            try:
                text = path.read_bytes()[:2_000_000].decode("utf-8", "replace").lower()
            except OSError:
                continue
            kind = "script" if path.suffix.lower() == ".psc" else "config"
            for plugin in wanted:
                if plugin in text:
                    refs.setdefault(plugin, []).append({"mod": root.name, "kind": kind, "path": path.relative_to(root).as_posix()})
    return refs


def _config_files(root: Path):
    """Text files that can hold FormIDs: distribution configs (SPID, KID, BOS), JSON, Papyrus sources. Not readmes."""
    for path in root.iterdir():
        if path.is_dir():
            if path.name.lower() not in ASSET_DIRS:
                yield from (f for f in path.rglob("*") if _is_config(f) and f.is_file())
        elif _is_config(path) and path.name.lower() != "meta.ini":
            yield path


def _is_config(path: Path) -> bool:
    return path.suffix.lower() in CONFIG_SUFFIXES and "readme" not in path.name.lower()


# --------------------------------------------------------------------------- archive


def archive_plugins(inst: Instance, meta: dict) -> dict:
    name = meta["installation_file"]
    if not name:
        return {"file": None, "found": False, "plugins": []}
    path = Path(name) if Path(name).is_absolute() else inst.downloads / name
    if not path.is_file():
        return {"file": path.name, "found": False, "plugins": []}
    try:
        members = read_members(path, PLUGIN_SUFFIXES)
    except ToolError as exc:  # e.g. RAR5 options that Windows tar cannot read: open it by hand
        return {"file": path.name, "found": True, "error": str(exc).splitlines()[0], "plugins": []}
    plugins = []
    for member, data in sorted(members.items()):
        member = member.replace("\\", "/")
        try:
            plugins.append({"path": member, **_summary(inspect_bytes(PurePosixPath(member).name, data))})
        except ToolError as exc:
            plugins.append({"path": member, "verdict": "error", "reason": str(exc)})
    return {"file": path.name, "found": True, "plugins": plugins}


def _archive_copy(report: PluginReport, archive: dict) -> tuple[str, list[dict]]:
    """identical | differs | absent | no-archive | unreadable, and the same-named copies that differ (FOMOD options)."""
    if not archive["found"]:
        return "no-archive", []
    if "error" in archive:
        return "unreadable", []
    same = [p for p in archive["plugins"] if PurePosixPath(p["path"]).name.lower() == report.file.lower()]
    others = [p for p in same if p.get("sha256") != report.sha256]
    if not same:
        return "absent", []
    return ("identical" if len(others) < len(same) else "differs"), others


# --------------------------------------------------------------------------- Nexus Mods

NEXUS_API = "https://api.nexusmods.com/v2/graphql"
NEXUS_GAME_IDS = {"skyrimspecialedition": 1704}
ESL_WORDS = re.compile(r"\besl|espfe|light\s+(?:plugin|master|version)", re.IGNORECASE)
MARKUP = re.compile(r"\[/?[^\]]*\]|<[^>]+>|&#?\w+;")
EDITION = re.compile(r"\s*(?:[\[(](?:SSE|SE|AE|LE)[\])]|-?\s*\b(?:SSE|SE|AE|Special Edition)\b)\s*$", re.IGNORECASE)
BRACKETS = re.compile(r"\s*[\[(][^\])]*[\])]")  # RaceMenu High Heels (Height Fixes) -> RaceMenu High Heels
AUTHOR_TAG = re.compile(r"^[A-Z]{2,3}\s+(?!-)")  # DX Faction Crossbows -> Faction Crossbows
VARIANT_WORDS = {"sse", "se", "ae", "le", "cbbe", "unp", "uunp", "bhunp", "3ba", "3bbb", "tbd", "hdt", "smp", "bodyslide", "physics", "and"}

SEARCH_LIMIT = 400  # pages read per search key; the API serves them 80 at a time

Q_MODS = "query($ids: [CompositeIdInput!]!) { legacyMods(ids: $ids) { nodes { modId name author version description } } }"
Q_FILES = "query($m: ID!, $g: ID!) { modFiles(modId: $m, gameId: $g) { fileId name version category description } }"
Q_SEARCH = (
    "query($f: ModsFilter, $n: Int, $o: Int) { mods(filter: $f, count: $n, offset: $o) "
    "{ totalCount nodes { modId name author summary } } }"
)


class Nexus:
    def __init__(self, game_id: int):
        self.game_id = game_id

    def _query(self, query: str, variables: dict) -> dict:
        body = json.dumps({"query": query, "variables": variables}).encode()
        request = urllib.request.Request(NEXUS_API, data=body, headers={"Content-Type": "application/json", "User-Agent": "esl-triage/1.0"})
        for attempt in range(3):
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    payload = json.load(response)
                break
            except urllib.error.HTTPError as exc:
                if exc.code != 429 or attempt == 2:
                    raise
                time.sleep(5 * (attempt + 1))
        if payload.get("errors"):
            raise ToolError(f"Nexus API: {payload['errors'][0].get('message')}")
        return payload["data"]

    def mods(self, mod_ids: list[int]) -> dict[int, dict]:
        ids = [{"gameId": self.game_id, "modId": m} for m in mod_ids]
        return {n["modId"]: n for n in self._query(Q_MODS, {"ids": ids})["legacyMods"]["nodes"]}

    def files(self, mod_id: int) -> list[dict]:
        return self._query(Q_FILES, {"m": mod_id, "g": self.game_id})["modFiles"]

    def search(self, words: str) -> tuple[int, list[dict]]:
        """(total matches, first SEARCH_LIMIT pages)."""
        name_filter = {"gameId": [{"value": str(self.game_id), "op": "EQUALS"}], "name": [{"value": words, "op": "WILDCARD"}]}
        nodes: list[dict] = []
        while True:
            found = self._query(Q_SEARCH, {"f": name_filter, "n": SEARCH_LIMIT - len(nodes), "o": len(nodes)})["mods"]
            nodes += found["nodes"]
            if not found["nodes"] or len(nodes) >= min(found["totalCount"], SEARCH_LIMIT):
                return found["totalCount"], nodes


def _plain(text: str | None) -> str:
    return " ".join(MARKUP.sub(" ", text or "").split())


def search_keys(name: str) -> list[str]:
    """Name without edition tag or author prefix (DX, DCR), its parts of two words or more around ' - ', and the
    acronym of a long name (Weapons Armor Clothing and Clutter Fixes: WACCF), since pages often use one of those."""
    core = EDITION.sub("", name).strip()
    keys = [core]
    if " - " in core:
        parts = (part.split() for part in core.split(" - "))
        keys += [" ".join(w) for w in parts if len(w) >= 2 and any(x.lower() not in VARIANT_WORDS for x in w)]
    elif len(acronym := "".join(w[0] for w in re.findall(r"[A-Z][\w']*", core))) >= 4:
        keys.append(acronym)  # shorter ones (ACE) match too many unrelated names
    keys += [AUTHOR_TAG.sub("", k) for k in keys]
    keys += [BRACKETS.sub("", k).strip() for k in keys]
    return list(dict.fromkeys(k for k in keys if k))


def nexus_leads(nexus: Nexus, mod: dict) -> dict:
    files = [
        {"file_id": f["fileId"], "name": _plain(f["name"]), "version": f["version"], "category": f["category"], "description": _plain(f["description"])[:400]}
        for f in nexus.files(mod["modId"])
        if ESL_WORDS.search(f["name"] or "") or ESL_WORDS.search(_plain(f["description"]))
    ]
    text = _plain(mod.get("description"))
    excerpts = [text[max(0, m.start() - 160) : m.end() + 160] for m in ESL_WORDS.finditer(text)]
    keys = search_keys(mod["name"])
    pages: dict[int, dict] = {}
    truncated = {}
    for key in keys:
        total, nodes = nexus.search(key)
        if total > len(nodes):
            truncated[key] = total
        for node in nodes:
            if node["modId"] != mod["modId"] and (ESL_WORDS.search(node["name"]) or ESL_WORDS.search(node["summary"] or "")):
                pages[node["modId"]] = {"mod_id": node["modId"], "name": node["name"], "author": node["author"], "summary": _plain(node["summary"])[:300]}
    return {
        "name": mod["name"],
        "author": mod["author"],
        "latest_version": mod["version"],
        "files": files,
        "description_excerpts": excerpts[:6],
        "search_keys": keys,
        "search_truncated": truncated,  # key -> total matches, when only the first SEARCH_LIMIT were read
        "pages": list(pages.values()),
    }


# --------------------------------------------------------------------------- triage


def triage(inst: Instance, names: list[str], use_nexus: bool) -> dict:
    active = inst.active_plugins()
    index = InstanceIndex.build(inst, active)
    mods = []
    for name in names:
        folder = inst.mods / name
        if not folder.is_dir():
            mods.append({"folder": name, "error": "folder not found"})
            continue
        meta = _meta(folder)
        archive = archive_plugins(inst, meta)
        plugins = []
        for path in _root_plugins(folder):
            entry = {"file": path.name, "active": path.name.lower() in active}
            try:
                report = inspect(path)
            except (OSError, ToolError) as exc:
                plugins.append({**entry, "verdict": "error", "reason": str(exc)})
                continue
            copy, variants = _archive_copy(report, archive)
            plugins.append({
                **entry,
                **_summary(report),
                "archive_copy": copy,
                "archive_variants": variants,
                "dependents": [d for d in index.dependents.get(path.name.lower(), []) if d["mod"] != name],
                "same_name": index.same_name(path.name, name),
            })
        mods.append({"folder": name, "nexus": meta, "archive": archive, "plugins": plugins})

    # Files that name a plugin matter only where its FormIDs could change: not cleanly light, or a variant exists.
    watched = [p for m in mods for p in m.get("plugins", []) if p["verdict"] != "light" or p.get("archive_variants")]
    references = plugin_references(inst, [p["file"] for p in watched])
    for p in watched:
        p["named_by"] = [r for r in references.get(p["file"].lower(), [])]

    checked = None
    if use_nexus:
        checked = date.today().isoformat()
        _add_nexus_leads(mods)
    totals = Counter(p["verdict"] for m in mods for p in m.get("plugins", []))
    return {"profile": inst.profile.name, "nexus_checked": checked, "totals": dict(totals), "mods": mods}


def _add_nexus_leads(mods: list[dict]) -> None:
    """Only mods with a plugin that is not cleanly ESL-flagged need a lead."""
    todo = [m for m in mods if m.get("plugins") and any(p["verdict"] != "light" for p in m["plugins"]) and m["nexus"]["mod_id"]]
    for game in {m["nexus"]["game"] for m in todo}:
        if game not in NEXUS_GAME_IDS:
            continue
        nexus = Nexus(NEXUS_GAME_IDS[game])
        batch = [m for m in todo if m["nexus"]["game"] == game]
        try:
            pages = nexus.mods([m["nexus"]["mod_id"] for m in batch])
        except (OSError, ToolError) as exc:
            for m in batch:
                m["nexus_leads"] = {"error": str(exc)}
            continue
        for m in batch:
            page = pages.get(m["nexus"]["mod_id"])
            try:
                m["nexus_leads"] = nexus_leads(nexus, page) if page else {"error": "mod not found on Nexus (hidden or removed)"}
            except (OSError, ToolError) as exc:
                m["nexus_leads"] = {"error": str(exc)}


# --------------------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--instance", required=True, type=Path, help="Mod Organizer instance folder (holds mods/ and profiles/)")
    parser.add_argument("--profile", default="Default")
    parser.add_argument("--downloads", type=Path, help="downloads folder, if not <instance>/downloads")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--separator", help="every mod under this Mod Organizer separator")
    source.add_argument("--mods-file", type=Path, help="UTF-8 file, one mod folder name per line")
    parser.add_argument("mods", nargs="*", help="mod folder names")
    parser.add_argument("--no-nexus", action="store_true", help="skip the Nexus Mods lookups")
    parser.add_argument("--out", type=Path, help="write the JSON here instead of stdout")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")

    try:
        inst = Instance.open(args.instance, args.profile, args.downloads)
        if args.separator:
            names = inst.separator(args.separator)
        elif args.mods_file:
            names = [l.strip() for l in args.mods_file.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
        else:
            names = args.mods
        if not names:
            raise ToolError("no mod given: pass --separator, --mods-file or mod folder names")
        result = triage(inst, names, use_nexus=not args.no_nexus)
    except (OSError, ToolError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    text = json.dumps(result, indent=1, ensure_ascii=False)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8", newline="\n")
        print(f"{args.out}: {len(result['mods'])} mods, plugins {result['totals']}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
