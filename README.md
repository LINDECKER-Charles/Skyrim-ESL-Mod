# Skyrim ESL Mod

ESL conversion recipes for Skyrim Special Edition mods: everything needed to turn a mod's plugins into light
plugins, and to check the result, **without a single file of the mod itself**.

A load order caps at 254 full plugins. Light plugins share one slot, so converting the eligible ones frees room
for a large modlist. Each conversion is recorded here so anyone can reproduce it from their own download.

## What is here, what is not

| In the repository | Never in the repository |
|---|---|
| One recipe per mod: exact source file, hashes, conversion type, FormID map | Plugins, archives, BSA, meshes, textures, sounds, scripts of any mod |
| The conversion method and its pitfalls | Converted plugins: they are derived from the mod |
| | Anything from the game |

Mods belong to their authors. Download them from their page, under their terms.

## Use a recipe

1. Clone the repository.
2. Open `mods/<slug>/recipe.yaml`, download the exact `source.file` from `mod.url` into `local/downloads/`.
3. Extract its plugins into `local/original/<slug>/` and check their SHA-256 against the recipe.
4. Apply the conversion the recipe describes (see [the method](docs/conversion-method.md)), output to
   `local/converted/<slug>/`, and compare it with `output_sha256`. A mismatch with matching inputs points to a
   different tool version: note it in an issue.
5. Install the converted folder in MO2 after the original mod ([how](local/README.md#installing-a-conversion-in-mo2)).

A recipe whose hashes do not match was built from another version of the mod: do not apply it.

## Layout

```
mods/<slug>/              one folder per mod
  recipe.yaml             the recipe (format: schema/recipe.schema.json)
  <plugin>.csv            old→new FormID map, for a compacted plugin
mods/_template/           starting point for a new recipe
schema/                   JSON Schema of recipe.yaml
docs/                     conversion method
local/                    your mods and conversions, ignored by git
```

## Add a recipe

1. Copy `mods/_template/` to `mods/<slug>/` (`<slug>`: the mod name in kebab-case).
2. Fill `recipe.yaml`. Editors with YAML language support validate it against the schema as you type.
3. Set `status: tested` only after the checks in [the method](docs/conversion-method.md#checks-before-tested).

## License

Recipes, schema and docs: [MIT](LICENSE). The mods they describe keep their own licenses.
