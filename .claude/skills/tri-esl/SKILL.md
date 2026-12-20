---
name: tri-esl
description: Trie une liste de mods Skyrim SE installés dans Mod Organizer 2 selon leur statut ESL et écrit un rapport dans local/ — déjà ESL/ESPFE, version ESL existante mais pas installée (option FOMOD, fichier optionnel ou correctif Nexus), convertible par le seul flag ESL, ou qui doit rester un plugin complet, avec la raison. À utiliser dès qu'on fournit une liste de mods, un séparateur MO2 ou un fichier local/*.md et qu'on demande lesquels sont en ESL, lesquels on peut flagger ou « convertir », s'il existe déjà une version ESL, ou comment gagner des places de plugins — même sans dire « tri » ni « skill ».
---

# Tri ESL d'une liste de mods

Le tri sert à reconstruire un pack MO2 à partir de téléchargements neufs, en gardant le plus de plugins possible
hors du compteur des plugins complets. Il range chaque plugin dans une catégorie et dit quoi faire :

| Catégorie | Action |
|---|---|
| Déjà ESL | rien |
| Version ESL existante, pas installée | installer l'option FOMOD, le fichier optionnel ou le correctif |
| Convertible (flag seul) | poser le flag ESL, puis écrire la recette dans `mods/<slug>/` |
| Reste complet | rien : on ne compacte pas |
| Anomalie à vérifier | contrôle à la main (xEdit, archive illisible…) |

Règle du dépôt (`CLAUDE.md`, `docs/conversion-method.md`) : flag ESL seul, sans renommer le plugin ni renuméroter
ses FormIDs. Le compactage casserait les patchs, FaceGen, voix, configs et sauvegardes qui pointent ces FormIDs :
un plugin hors plage reste complet. Une version ESL publiée par l'auteur est acceptable. Si elle est renumérotée,
elle a le même coût qu'un compactage, à dire dans le rapport.

## 1. Rassembler les entrées

- **La liste.** Elle peut prendre trois formes :
  - un séparateur MO2 ;
  - un fichier (souvent `local/*.md`) ;
  - des noms collés dans le message.

  Les noms à passer à l'outil sont ceux des **dossiers** MO2 (`<instance>/mods/<nom>`), pas forcément ceux de Nexus.
- **L'instance MO2** (le dossier qui contient `mods/`, `downloads/` et `profiles/`) et **le profil** (`Default` par
  défaut). Prends-les dans la liste ou dans la conversation. Sinon, demande-les. Ne devine pas de chemin.
- **La numérotation.** Si la liste source numérote ses mods, garde ces numéros dans le rapport : l'utilisateur
  s'en sert pour s'y retrouver.

## 2. Lancer le tri

```
python tools/triage.py --instance "<instance>" --profile <profil> --separator "<séparateur MO2>" --out <scratchpad>/triage.json
python tools/triage.py --instance "<instance>" --profile <profil> --mods-file <scratchpad>/mods.txt --out <scratchpad>/triage.json
```

Pour `--mods-file`, écris un nom de dossier par ligne, en UTF-8, dans le scratchpad. Les noms contiennent souvent `'`, `[` ou `&`.

Compte environ 3 minutes pour 50 mods, presque tout dans l'extraction des archives : lance la commande en arrière-plan.

Le JSON ne contient que des faits. Pour chaque mod :

- **`plugins[]`** : un plugin à la racine du dossier, avec :
  - `verdict` et `reason`, qui viennent de `tools/esl.py` ;
  - `active`, qui dit si le profil le coche dans `plugins.txt`, `.esl` compris ;
  - `object_ids` ;
  - `archive_copy` : `identical`, `differs`, `absent`, `no-archive` ou `unreadable` ;
  - `archive_variants` : les copies de même nom qui diffèrent, souvent des options FOMOD ;
  - `dependents` : les plugins de l'instance qui l'ont pour master ;
  - `same_name` : les autres mods qui livrent un plugin du même nom, et `served_by`, celui que MO2 sert
    (activé, priorité la plus haute) ;
  - `named_by` : seulement pour un plugin pas proprement ESL ou qui a des variantes. Ce sont les fichiers du pack
    qui le nomment :
    - configs SPID/KID/BOS et JSON ;
    - sources Papyrus `.psc` ;
    - dossiers FaceGen et voix ;
    - SEQ.
- **`archive`** : tous les plugins de l'archive d'installation, avec leur verdict.
- **`nexus_leads`** : présent seulement pour les mods qui ont un plugin pas proprement ESL. Il contient :
  - `files` : les fichiers Nexus qui mentionnent ESL ou ESPFE ;
  - `description_excerpts` ;
  - `pages` : les autres pages au nom proche ;
  - `search_keys` ;
  - `search_truncated` : les clés dont seuls les 400 premiers résultats ont été lus.

`totals` compte les verdicts bruts. Le bilan par catégorie en part, ajusté des surcharges de l'étape 3. Vérifie
que la somme des catégories égale celle de `totals` : un plugin oublié ou compté deux fois se voit tout de suite.

## 3. Classer chaque plugin

Pars du `verdict`, puis applique les surcharges :

- **`light`** → Déjà ESL. Si `reason` dit « need header 1.71 », note que ce plugin exige Skyrim SE 1.6.1130+.
- **`light-out-of-range`** → Anomalie : le plugin est flaggé mais des IDs sortent de la plage, et le moteur les
  tronque. Cherche un correctif dans `nexus_leads`. S'il existe, classe le plugin en « Version ESL existante ».
- **`flag`, `flag-1.71`** → Convertible. `flag-1.71` exige 1.6.1130+ : dis-le.
- **`none`** → Reste complet. Traduis la raison en clair :
  - « IDs 000D62–0651F5 hors plage » ;
  - « 16 nouvelles CELL » ;
  - « 17 159 records, au-delà des 4 095 d'un ESL ».

Surcharge « Version ESL existante, pas installée », pour un plugin qui n'est pas déjà proprement ESL :

- `archive_variants` contient une copie `light` du même plugin : c'est une option FOMOD de l'archive déjà téléchargée ;
- un fichier de `nexus_leads.files` est une version ESPFE ou un correctif **de ce mod** ;
- une page de `nexus_leads.pages` est une version ESL **de ce mod** ;
- un autre mod déjà installé livre une version `light` du même plugin (`same_name`) et doit passer devant :
  l'action est de réordonner MO2.

Surcharge « Anomalie » :

- **`archive_copy = differs`** : le plugin installé a été modifié, par exemple flaggé à la main dans l'ancien pack.
  Une réinstallation depuis l'archive rendra la version de l'archive. Classe donc le plugin d'après la copie de
  l'archive, et signale l'écart.
- **`unreadable` ou `no-archive`** : le verdict vaut pour le fichier installé seulement. Indique-le.
- **`same_name` présent** : deux mods livrent le même plugin, un seul se charge (`served_by`).
  - Lis la page Nexus des deux mods. Souvent, l'un exige l'autre et doit l'écraser, comme une variante HDT qui
    remplace le plugin d'une version BodySlide.
  - Si le plugin servi n'est pas celui que voulait l'auteur, l'action est de réordonner dans MO2, sans rien télécharger.
  - Le mod au plugin `light` n'a pas de `nexus_leads` : interroge sa page toi-même.

Un mod peut avoir des plugins dans plusieurs catégories (Cloaks.esp reste complet, son patch USSEP est convertible) :
classe par plugin, regroupe par mod dans les tableaux.

## 4. Trier les pistes Nexus

Les pistes viennent d'une recherche par mots : beaucoup sont fausses. Ne retiens que ce qui remplace le plugin
installé par une version ESL du même contenu. Les faux positifs habituels :

- une page qui patche ce mod avec un autre (« X and Y Patch ESPFE ») ;
- une traduction ;
- les fichiers ESPFE optionnels qui ne remplacent pas le plugin principal (les options « Vanilla … » de WACCF).

Lis `description_excerpts` : l'auteur y dit parfois qu'aucune version ESL n'existera. Par exemple, Zim's Immersive
Artifacts installe toujours `ZIA_Complete Pack.esp` en ESP complet.

Si une piste reste ambiguë, ouvre la page. Nexus refuse WebFetch (403) : passe par le navigateur s'il est disponible,
sinon note « à vérifier sur la page ».

## 5. Chiffrer le coût d'une version ESL trouvée

Pour chaque version retenue, le rapport doit dire ce qu'elle coûte :

- **Renumérotée ?** Compare les `object_ids` de la variante à ceux du plugin installé.
  - S'ils diffèrent, l'auteur a compacté : tout ce qui pointe ces FormIDs par nom de plugin casse.
  - Liste les `dependents` actifs et les `named_by` des autres mods. Ceux du mod lui-même suivent l'auteur.
  - S'il n'y a ni l'un ni l'autre, écris « aucune référence trouvée (plugins, configs, scripts, FaceGen, voix,
    SEQ) » : le changement est alors sans risque dans ce pack.
- **Non inspectable** (fichier Nexus séparé, pas dans l'archive) : écris « non inspecté — télécharger puis
  `python tools/esl.py inspect <plugin>` ».
- **Autre nom de plugin** (installation modulaire, par exemple) : tout dépendant du plugin actuel casse.
- **Nouvelle partie.** Changer de version en cours de partie est risqué. La reconstruction suppose une nouvelle
  partie : rappelle-le une fois, pas à chaque ligne.

## 6. Écrire le rapport

Écris-le dans `local/tri-esl-<slug>.md`, gitignoré, en français comme les autres notes locales. Il décrit le pack
personnel : aucun de ses éléments ne va dans un fichier versionné.

Reporte aussi chaque plugin « Reste complet » dans `local/non-flaggables.md`. C'est la trace cumulée, toutes listes
confondues, de ce qui ne passe pas sans compactage : une ligne par plugin avec le mod, le numéro Nexus et la raison.
Ne crée pas de doublon si le plugin y est déjà.

```markdown
# Tri ESL — <séparateur ou nom de la liste>

Note locale (non versionnée), <AAAA-MM-JJ>. Source : <liste>, instance MO2 `<instance>`, profil `<profil>`.
Règle : flag ESL seul (ESPFE), jamais de compactage (`docs/conversion-method.md`).

## Bilan

| Catégorie | Plugins | Mods |
|---|---|---|
| Déjà ESL | | |
| Version ESL existante, pas installée | | |
| Convertible (flag seul) | | |
| Reste complet | | |
| Anomalie à vérifier | | |
| Sans plugin | — | |

## À faire
<actions numérotées, la plus rentable d'abord : réinstaller avec l'option ESL, poser le flag, vérifier une anomalie>

## Version ESL existante, pas installée
| # | Mod | Plugin installé | Version ESL (où la prendre) | Coût |

## Convertibles (flag seul)
| # | Mod | Plugin | Pourquoi ça passe | Dépendants actifs |

## Restent complets
| # | Mod | Plugin | Pourquoi |

## Déjà ESL
| # | Mod | Plugin(s) | Remarque |

## Anomalies à vérifier

## Sans plugin

## Méthode
```

Dans « Méthode », donne les sources et les limites :

- les verdicts viennent de `tools/esl.py` par `tools/triage.py`, sur les plugins installés comparés à leur archive d'origine ;
- Nexus a été interrogé le <date> : fichiers et description de chaque mod, pages dont le nom contient les `search_keys`.

Une absence se dit « aucune version ESL trouvée (Nexus, <date>) », jamais « n'existe pas » : la recherche par nom
manque les pages titrées autrement. Une clé dans `search_truncated` affaiblit encore l'absence : dis-le.

## 7. Répondre

Commence par le bilan chiffré et les actions : ce qu'il faut réinstaller autrement, ce qu'on peut flagger, les
anomalies. Donne le chemin du rapport. Ne lance aucune conversion sans accord.

Une fois l'accord donné, le flag passe par une recette versionnée, sans aucun fichier de mod dans git :

1. `python tools/esl.py scaffold <archive> --game <version> --write` écrit `mods/<slug>/recipe.toml` ; relis-la et
   complète les `TODO`.
2. `python tools/esl.py flag mods/<slug>/recipe.toml --archive <archive> --record` écrit les plugins flaggés dans
   `local/converted/<slug>/` et note leur hash dans la recette.
3. L'installation dans MO2 suit `local/README.md` : un mod `<Mod> - ESL` placé juste au-dessus de l'original dans
   `modlist.txt`, avec MO2 fermé (il réécrit ses fichiers de profil en quittant).
