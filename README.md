# Skyrim ESL Mod

ESL conversion recipes for Skyrim Special Edition mods: everything needed to turn a mod's plugins into light
plugins, and to check the result, **without a single file of the mod itself**.

A load order caps at 254 full plugins. Light plugins share one slot, so converting the eligible ones frees room
for a large modlist. Each conversion is recorded here so anyone can reproduce it from their own download.

## What is here, what is not

| In the repository | Never in the repository |
|---|---|
| One recipe per mod: exact download, every plugin's hash and conversion, FormID maps | Plugins, archives, BSA, meshes, textures, sounds, scripts of any mod |
| The conversion method and the tools | Converted plugins: they are derived from the mod |
| | Anything from the game |

Mods belong to their authors. Download them from their page, under their terms.

## Use a recipe

1. Clone the repository.
2. Open `mods/<slug>/recipe.toml`, download the exact `source.file` from `source.url` into `local/downloads/`.
3. Extract the plugins (`path` in the recipe) into `local/original/<slug>/` and check their SHA-256.
4. Apply the conversion the recipe describes (see [the method](docs/conversion-method.md)), output to
   `local/converted/<slug>/`, and compare it with `output_sha256`. A mismatch with matching inputs points to a
   different tool version: note it in an issue.
5. Install the converted folder in MO2 after the original mod ([how](local/README.md#installing-a-conversion-in-mo2)).

A recipe whose hashes do not match was built from another version of the mod: do not apply it.

## Layout

```
mods/<slug>/              one folder per mod
  recipe.toml             the recipe (format: schema/recipe.schema.json)
  <plugin>.csv            old→new FormID map, for a compacted plugin
mods/_template/           starting point for a new recipe
schema/                   JSON Schema of recipe.toml
tools/esl.py              plugin inspection and recipe drafting
docs/                     conversion method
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
2. Review the verdicts, fill any `TODO`, then convert.
3. Set a plugin's `status = "tested"` only after the checks in
   [the method](docs/conversion-method.md#checks-before-tested).

To check single plugins: `python tools/esl.py inspect <plugin> ...`. Editors with TOML schema support
(e.g. Even Better TOML) validate a recipe as you type.

## License

Recipes, schema and docs: [MIT](LICENSE). The mods they describe keep their own licenses.
