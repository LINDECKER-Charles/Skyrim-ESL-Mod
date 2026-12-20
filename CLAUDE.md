# Skyrim ESL Mod

Recettes de conversion ESL (light plugins) de mods Skyrim SE, rejouables par n'importe qui depuis son propre
téléchargement. Voir `README.md` et `docs/conversion-method.md`.

- Jamais de fichier de mod ni du jeu dans git (plugins, archives, BSA, assets, plugins convertis) : tout vit dans
  `local/` (gitignoré). Le `.gitignore` bloque aussi leurs extensions partout dans le dépôt.
- Une recette = `mods/<slug>/recipe.yaml`, conforme à `schema/recipe.schema.json`. Partir de `mods/_template/`.
  `<slug>` : nom du mod en kebab-case. Hashes SHA-256 entre guillemets (YAML lit un hash tout en chiffres comme
  un entier).
- Docs et recettes publiques en anglais.
- Aucun chemin machine, profil MO2 ni ordre de chargement personnel dans les fichiers versionnés.
- Toute règle d'éligibilité ESL (plage d'object IDs, version d'en-tête, CELL) se vérifie contre une source (xEdit,
  UESP, page du mod) avant d'être écrite.

## commit

Carte `chemin → scope` (Conventional Commits en français).

| Chemin | Scope |
|---|---|
| `mods/<slug>/**` | `recettes` — nommer le mod dans la description |
| `mods/_template/**`, `schema/**` | `schema` |
| `README.md`, `local/README.md` | `readme` |
| `docs/**` | `methode` |
| `CLAUDE.md` | `projet` |
| `.gitignore`, `.gitattributes`, `LICENSE` | `chore` (sans scope) |
