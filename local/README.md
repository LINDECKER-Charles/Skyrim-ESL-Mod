# local/

Your working copy of the mods. Git ignores everything here except this file: mod files are never committed.

```
local/
├── downloads/          archives exactly as downloaded (source.file in each recipe)
├── original/<slug>/    plugins extracted from the archive, never modified
└── converted/<slug>/   converted plugins (and renamed assets), ready to install in MO2
```

`<slug>` is the recipe folder name in `mods/`.

Check that an original matches the recipe before converting:

```powershell
Get-FileHash local/original/<slug>/<plugin>.esp -Algorithm SHA256
```

## Installing a conversion in MO2

1. Keep the original mod installed and enabled.
2. Add `local/converted/<slug>/` as a new mod (copy it into MO2's `mods/` folder) named `<Mod> - ESL`.
3. Place it right after the original in the left pane: its plugin overrides the original one.
