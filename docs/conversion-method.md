# ESL flagging method

## Why light plugins

A full plugin (`.esm`, `.esp`) takes one load-order slot, `00` to `FD`: 254 at most, base game included.
Light plugins all share slot `FE`, which holds up to 4096 of them. A plugin is light when its file header
carries the ESL flag. An `.esp` with that flag (an "ESPFE") keeps its name, so plugins mastering it still find it.

**This repository only sets the ESL flag.** The plugin keeps its `.esp` name and every FormID: patches, files
named after FormIDs and saves keep working. It never renames to `.esl` (dependents reference masters by file
name) and never renumbers FormIDs (see [why](#why-no-compaction)).

## Eligibility

A light plugin addresses its new records with a 12-bit object ID, so the records it **adds** must already be
numbered inside the light range. Records that only override another plugin's records do not count.

| Header (HEDR) | Object IDs | New records | Runtime |
|---|---|---|---|
| 1.70 | `0x800`–`0xFFF` | up to 2048 | every SE runtime |
| 1.71 | extended below `0x800` | about 4096 | 1.6.1130 and later, or [BEES](https://github.com/Nukem9/skyrimse-backported-esl-support) on 1.5.97–1.6.659 |

Sources disagree on the low bound of the extended range (`0x000` or `0x001`): trust what xEdit enforces.

A plugin stays a full plugin (`conversion = "none"`, with a `reason`) when:

- its new records are **numbered outside the range**, even if there are few of them: flagging it as is would
  truncate their FormIDs to 12 bits, so distinct records would collide;
- it has **more new records than the range holds**;
- it adds **new CELL or WRLD records**: a known engine bug crashes the game when such a cell, in a light
  plugin, is overridden by another mod.

## Conversion types

`python tools/esl.py inspect <plugin>` gives each plugin's verdict.

### `native`

The author already ships the plugin ESL-flagged. Nothing to do; the recipe records it so nobody checks again.

A flagged plugin can still hold new records outside the range for its header: the tool reports it as
`light-out-of-range`, and the recipe keeps a `reason`. Look for a fixed release of the mod before using it.

### `flag`

The new records already sit in the light range. Only the header flag changes: FormIDs, dependents and assets
are untouched. The result is expected to be identical from one machine to another: `output_sha256` checks it.

`python tools/esl.py flag <recipe> --archive <download>` applies it. It sets bit `0x200` of the TES4 record
flags, and refuses unless the input hash matches and the output differs from the input by that bit alone.

A plugin whose records sit below `0x800` also needs header 1.71, so the result needs Skyrim SE 1.6.1130+.
The recipe's `notes` say so. The tool does not change headers yet: it refuses such a plugin.

### `none`

Kept as a full plugin. The `reason` lists every blocker.

## Why no compaction

xEdit can renumber a plugin's records into the light range (*Compact FormIDs for ESL*). This repository does
not, because everything outside the plugin that names those FormIDs would stop matching:

| What | Where |
|---|---|
| Plugins mastering it (patches) | other mods |
| FaceGen | `meshes/actors/character/facegendata/facegeom/<plugin>/<FormID>.nif`, `textures/actors/character/facegendata/facetint/<plugin>/<FormID>.dds` |
| Voice | `sound/voice/<plugin>/<voice type>/*_<INFO FormID>_<n>.fuz` |
| SEQ | `seq/<plugin>.seq` |
| Configs | SPID `_DISTR.ini`, KID `_KID.ini`, Base Object Swapper `_SWAP.ini`, MCM and JSON settings |
| Code | Papyrus `Game.GetFormFromFile(0x…)`, SKSE DLLs |
| Saves | any existing playthrough |

## Scope

Recipes target a **new game**. Flagging a plugin under an existing save is not covered.

## Checks before `tested`

1. xEdit loads the flagged plugin with its masters, without errors.
2. The game reaches the main menu, then a new game, with the plugin active.
3. What the mod adds is there in game.
