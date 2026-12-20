# ESL conversion method

## Why light plugins

A full plugin (`.esm`, `.esp`) takes one load-order slot, `00` to `FD`: 254 at most, base game included.
Light plugins all share slot `FE`, which holds up to 4096 of them. A plugin is light when its file header
carries the ESL flag. An `.esp` with that flag (an "ESPFE") keeps its name, so plugins mastering it still find it.

**Never rename `.esp` to `.esl`**: dependents reference masters by file name.

## Eligibility

A light plugin addresses its new records with a 12-bit object ID, so the records it **adds** must fit a range.
Records that only override another plugin's records do not count.

| Header (HEDR) | Object IDs | New records | Runtime |
|---|---|---|---|
| 1.70 | `0x800`–`0xFFF` | up to 2048 | every SE runtime |
| 1.71 | extended below `0x800` | about 4096 | 1.6.1130 and later, or [BEES](https://github.com/Nukem9/skyrimse-backported-esl-support) on 1.5.97–1.6.659 |

Sources disagree on the low bound of the extended range (`0x000` or `0x001`): trust what xEdit enforces.

**This repository produces header 1.70 whenever the records fit**, so a recipe works on every runtime without
extra DLLs. Header 1.71 is used only for 2049+ new records, or when the original already has it.

Keep a plugin as a full plugin (`conversion: none`, with a `reason`) when:

- it adds **new CELL or WRLD records**: a known engine bug crashes the game when such a cell, in a light
  plugin, is overridden by another mod. SSE Engine Fixes is reported to fix it; until a recipe proves it in
  game, do not flag;
- its new records exceed the range, even after compaction;
- it must be compacted but something we cannot edit names its FormIDs (see below).

## Conversion types

`python tools/esl.py inspect <plugin>` gives each plugin's verdict.

### `native`

The author already ships the plugin ESL-flagged. Nothing to do; the recipe records it so nobody checks again.

### `flag`

The new records already sit in the light range. Only the header flag changes: FormIDs, dependents and assets
are untouched. This is the safe case. The result is expected to be identical from one machine to another:
`output_sha256` checks it, until a first recipe has proven it across machines and xEdit versions.

### `compact`

The records fit in number but not in place. xEdit renumbers them into the range (*Compact FormIDs for ESL*),
then the flag is set. Every renumbered record goes into the recipe's CSV map: `old,new` object IDs in hex,
without the load-order index (e.g. `001A3F,000812`).

Renumbering breaks everything that names those FormIDs. Each item below must follow, or the plugin stays `none`:

| What | Where | Fix |
|---|---|---|
| Plugins mastering it (patches) | other mods | load them in xEdit during compaction so their references follow; list them under `affects` |
| FaceGen | `meshes/actors/character/facegendata/facegeom/<plugin>/<FormID>.nif`, `textures/actors/character/facegendata/facetint/<plugin>/<FormID>.dds` | rename, list under `assets` |
| Voice | `sound/voice/<plugin>/<voice type>/*_<INFO FormID>_<n>.fuz` | rename, list under `assets` |
| SEQ | `seq/<plugin>.seq` (start-game-enabled quests) | regenerate in xEdit |
| Configs naming FormIDs | SPID `_DISTR.ini`, KID `_KID.ini`, Base Object Swapper `_SWAP.ini`, MCM and JSON settings | edit, list under `assets` |
| Code naming FormIDs | Papyrus `Game.GetFormFromFile(0x…)`, SKSE DLLs | not fixable without source: keep `none` |

### `remap`

A plugin that is not flagged itself but was rewritten to follow a compacted master. It gets its own hashes.

## Scope

Recipes target a **new game**. Converting plugins under an existing save, especially compacting them, breaks
references stored in the save.

## Checks before `tested`

1. xEdit loads the converted plugin with its masters and dependents, without errors.
2. The game reaches the main menu, then a new game, with the plugin active.
3. What the mod adds is there: NPC faces (no dark face), voiced lines, distributed items, MCM.
