# Skyrim ESL Mod

Recettes de flag ESL (ESPFE) de mods Skyrim SE, rejouables par n'importe qui depuis son propre
téléchargement. Voir `README.md` et `docs/conversion-method.md`.

- Flag ESL seul : le plugin garde son nom `.esp` et tous ses FormIDs. Jamais de renommage en `.esl` ni de
  compactage (il casserait patchs, FaceGen, voix, configs et sauvegardes) : un plugin hors plage reste complet
  (`conversion = "none"`).

- Jamais de fichier de mod ni du jeu dans git (plugins, archives, BSA, assets, plugins convertis) : tout vit dans
  `local/` (gitignoré). Le `.gitignore` bloque aussi leurs extensions partout dans le dépôt.
- Une recette = `mods/<slug>/recipe.toml`, conforme à `schema/recipe.schema.json`, générée par
  `python tools/esl.py scaffold <archive> --game <version> --write` puis relue. En TOML, les clés de premier
  niveau (`notes`) précèdent la première `[table]`.
- Les `.meta` de MO2 contiennent des URLs CDN signées et l'identifiant Nexus de l'utilisateur : n'en reprendre
  que l'ID du mod et du fichier (`?tab=files&file_id=`).
- Docs et recettes publiques en anglais.
- Aucun chemin machine, profil MO2 ni ordre de chargement personnel dans les fichiers versionnés.
- Tri ESL d'une liste de mods MO2 : skill `tri-esl` (`.claude/skills/tri-esl/`), outil `tools/triage.py` ; le rapport
  va dans `local/`.
- Toute règle d'éligibilité ESL (plage d'object IDs, version d'en-tête, CELL) se vérifie contre une source (xEdit,
  UESP, page du mod) avant d'être écrite.

## commit

Carte `chemin → scope` (Conventional Commits en français).

| Chemin | Scope |
|---|---|
| `mods/<slug>/**` | `recettes` — nommer le mod dans la description |
| `mods/_template/**`, `schema/**` | `schema` |
| `tools/**` | `outils` |
| `README.md`, `local/README.md` | `readme` |
| `docs/**` | `methode` |
| `CLAUDE.md` | `projet` |
| `.claude/skills/**` | `skills` |
| `.gitignore`, `.gitattributes`, `LICENSE` | `chore` (sans scope) |
