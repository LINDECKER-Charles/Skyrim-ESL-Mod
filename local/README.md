# local/

Your working copy of the mods. Git ignores everything here except this file: mod files are never committed.

```
local/
├── downloads/          archives exactly as downloaded (source.file in each recipe)
└── converted/<slug>/   ESL-flagged plugins, under their path in the archive, ready to install in MO2
```

`<slug>` is the recipe folder name in `mods/`. `python tools/esl.py flag` reads the plugins straight from the
archive and checks their hashes, so nothing needs extracting by hand.

## Installing a conversion in MO2

1. Keep the original mod installed and enabled.
2. Create a new mod named `<Mod> - ESL` (a folder in MO2's `mods/`) holding only the flagged plugin of the
   install option you use: the copy whose original hash matches your installed plugin.
3. Place it right after the original in the left pane: its plugin overrides the original one. The plugin name
   does not change, so the load order and the plugin list stay as they are.
