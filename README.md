# Skyrim ESL Mod

ESL-flagging recipes for Skyrim Special Edition mods: which plugins can become ESPFE (ESL-flagged `.esp`) and
how to check the result, **without a single file of the mod itself**.

A load order caps at 254 full plugins. Light plugins share one slot, so flagging the eligible ones frees room
for a large modlist. Only the ESL flag changes: names and FormIDs stay as the author made them, so patches and
saves keep working. Each decision is recorded here so anyone can reproduce it from their own download.

## What is here, what is not

| In the repository | Never in the repository |
|---|---|
| One recipe per mod: exact download, every plugin's hash and verdict | Plugins, archives, BSA, meshes, textures, sounds, scripts of any mod |
| The method and the tools | Flagged plugins: they are derived from the mod |
| | Anything from the game |

Mods belong to their authors. Download them from their page, under their terms.

## Use a recipe

1. Clone the repository.
2. Open `mods/<slug>/recipe.toml`, download the exact `source.file` from `source.url` into `local/downloads/`.
3. Apply it:
   ```
   python tools/esl.py flag mods/<slug>/recipe.toml --archive "local/downloads/<source.file>"
   ```
   It reads the plugins from the archive and refuses any whose SHA-256 differs from the recipe. It sets the ESL
   flag on the `flag` plugins and checks that only that bit changed. Results go to `local/converted/<slug>/<path>`.
   It stops if a result differs from `output_sha256`; with matching inputs, that points to a tool bug, worth an issue.
4. Install the converted plugin in MO2 after the original mod ([how](local/README.md#installing-a-conversion-in-mo2)).

A recipe whose hashes do not match was built from another version of the mod: do not apply it.

## Layout

```
mods/<slug>/              one folder per mod
  recipe.toml             the recipe (format: schema/recipe.schema.json)
mods/_template/           starting point for a new recipe
schema/                   JSON Schema of recipe.toml
tools/esl.py              plugin inspection and recipe drafting
tools/triage.py           ESL triage of a Mod Organizer 2 instance
.claude/skills/tri-esl/   agent skill running the same triage, with its report template
docs/                     flagging method
local/                    your mods and conversions, ignored by git
```

## Add a recipe

The tools need Python 3.11+, nothing else.

1. Draft the recipe from the mod archive:
   ```
   python tools/esl.py scaffold "local/downloads/<archive>" --game <SkyrimSE.exe version> --write
   ```
   It lists every plugin of the archive, installer options included, with its hash and verdict, and writes
   `mods/<slug>/recipe.toml`. With Mod Organizer's `<archive>.meta` next to the archive, the Nexus links and
   version are filled in too. `mods/_template/recipe.toml` shows every field.
2. Review the verdicts, fill any `TODO`, then convert with `flag … --record`: it marks each flagged plugin
   `converted` in the recipe, with its header and `output_sha256`.
3. Set a plugin's `status = "tested"` only after the checks in
   [the method](docs/conversion-method.md#checks-before-tested).

To check single plugins: `python tools/esl.py inspect <plugin> ...`. Editors with TOML schema support
(e.g. Even Better TOML) validate a recipe as you type.

## Triage a Mod Organizer 2 modlist

To find which mods of an existing modlist are worth a recipe:

```
python tools/triage.py --instance "<MO2 instance>" --separator "<separator>" --out triage.json
```

For every plugin of those mods, it reports:
- the verdict;
- whether the installed copy matches the archive it came from;
- the ESL-flagged variants that archive ships, such as FOMOD options;
- the plugins that use it as a master;
- the other mods that ship a plugin of the same name, and which one Mod Organizer serves;
- for a plugin whose FormIDs could change, the files of the modlist that name it: configs (SPID, KID, BOS, JSON),
  Papyrus sources, FaceGen, voice, SEQ.

Unless you pass `--no-nexus`, it also lists the Nexus files and pages that mention an ESL version. Those are leads
to read, not answers. `--mods-file` or plain folder names replace `--separator`.

## License

Recipes, schema and docs: [MIT](LICENSE). The mods they describe keep their own licenses.
