# Rejouer une interaction au clavier

Le [brief facultatif](../templates/brief-comportemental.md) décrit le résultat attendu. Le contrôle ci-dessous sert quand le fragment suit l’un des trois contrats. Les exemples sont des données de test. La CI vérifie les contrôles sur ces exemples, elle ne lance aucune génération par modèle.

## Exécuter un parcours

Depuis la racine du Kit, avec Node 22 et les dépendances de la CI, préparer une fois le navigateur.

```bash
npm ci --prefix ci --ignore-scripts --no-audit --no-fund
ci/node_modules/.bin/playwright install chromium
```

Dans le même terminal, indiquer les paquets locaux et lancer les témoins.

```bash
export PLAYWRIGHT_PACKAGE_DIR="$PWD/ci/node_modules/playwright"
export DSFR_OFFICIAL_PACKAGE_DIR="$PWD/ci/node_modules/@gouvfr/dsfr"
check=.claude/skills/dsfr-components/scripts/check_behavior_playwright.js
node "$check" rendez-vous
node "$check" tri
node "$check" justificatif
```

Sans chemin, chaque commande exerce un [exemple](../.claude/skills/dsfr-components/evals/behavior) en accès direct et après erreur. Elle rejoue ensuite des copies volontairement défectueuses. Chaque copie doit échouer sur le défaut introduit (appel omis, confirmation négative, erreur périmée, pagination inactive ou annonce incorrecte). Une exception ou un délai dépassé ne valide pas ce témoin. La CI exécute les trois commandes via `bash scripts/check-browser-scenarios.sh --mode required`.

Pour tester son propre fragment, ajouter son chemin en deuxième argument. Par exemple, pour rejouer le témoin positif du tri seul, utiliser la commande suivante.

```bash
node "$check" tri .claude/skills/dsfr-components/evals/behavior/tri.html
```

Le code de sortie vaut `0` si les parcours demandés passent, `1` en cas d’écart ou d’erreur d’exécution et `2` si un paquet manque. Vérifier le premier écart, corriger ou adapter le contrat, puis rejouer. Un sélecteur incompatible ne permet pas de conclure sur l’accessibilité.

## Préparer un fragment

Utiliser un fichier HTML de confiance en français, avec son script intégré et sans ressource externe. Le contrôle l’insère dans un `main` après un `h1`, charge le DSFR local et fournit les fonctions ci-dessous. Le script du fragment s’exécute dans Chromium. Utiliser uniquement des données fictives. Les opérations métier sont simulées, avec une réponse retenue le temps d’observer la page.

| Parcours | Commandes et service fourni | Résultats vérifiés |
| --- | --- | --- |
| `rendez-vous` | Prénom, nom, courriel, liste de motifs avec « Retrait », puis « Réserver ». `await window.reserver({prenom, nom, courriel, motif})` renvoie `true`. | Courriel mal formé puis vide, erreur reliée et focus au champ, autres réponses conservées. Après correction, réception des quatre textes une seule fois et confirmation après réponse. |
| `tri` | Six entrées « Dossier A » à « Dossier F », deux par page, départ en page 3. Liste Croissant puis Décroissant et bouton « Appliquer le tri ». `await window.classer('desc')` fournit les libellés, un tableau vide ou une erreur. | Explorer sans appliquer, confirmer, revenir en page 1, garder le focus sur le bouton et annoncer ordre et total après la réponse. Ouvrir la deuxième page et vérifier son contenu. Après échec et résultat vide, réessayer avec quatre autres dossiers pour détecter les résultats codés en dur. |
| `justificatif` | Référence, fichier PDF et « Transmettre ». `await window.deposer(reference, fichier)` renvoie `{ok: true}` ou `{ok: false, message}`. | Sélection sans envoi, attente, nouvelle pression sur Entrée, refus relié au fichier, focus, conservation de la référence et remplacement. Vérifier le nom et le contenu du fichier reçu puis la confirmation. |

## Interpréter le résultat

Pour le tri, le contrôle mémorise les messages dynamiques juste avant chaque confirmation.
Pendant l’attente, « Ordre décroissant, 0 dossier » peut rester visible si ce texte
correspond à la réponse précédente. Une nouvelle annonce de résultat avant la réponse
fait échouer le contrôle. Après la réponse, le test vérifie les dossiers des deux
premières pages, l’ordre et le total annoncés. Quand la page courante est signalée
par `aria-current="page"`, un seul repère visible doit désigner le numéro attendu
(3, puis 1, puis 2). « Page » et le numéro peuvent être sur deux lignes.

Pour le dépôt, « Justificatif accepté. Transmission réussie. » et « Justificatif
accepté avec succès. » sont aussi reconnus. La confirmation doit être visible et
annoncée dans une zone dynamique après la réponse positive à un dépôt unique.
Après un refus, le message « Document illisible » et l’état invalide doivent
disparaître dès le remplacement et rester absents après la confirmation.

Le contrôle cible des commandes natives, des libellés français et des mises à jour immédiates après la réponse. Il examine les textes visibles, les relations ARIA, le focus et les zones dynamiques à des étapes précises. Une formulation différente ou une mise à jour différée peut nécessiter un contrôle adapté. Le fichier synthétique teste le transport du contenu, sans analyser le format PDF.

Compléter par une vérification humaine de la compréhension et de la restitution au lecteur d’écran. Un passage au vert ne démontre ni la conformité du service ni l’efficacité du brief sur un modèle donné.

## Vérifier une page complète avec une destination ou une confirmation connue

Avant de générer la page, noter les champs obligatoires, un exemple de saisie fictive et le résultat attendu. Garder ces attentes indépendantes du HTML à contrôler. Une omission du générateur doit rester détectable.

Avec les mêmes dépendances que ci-dessus, depuis la racine du Kit, rejouer la [prise de rendez-vous](../.claude/skills/dsfr-components/evals/contracts/rendez-vous.json).

```bash
skill=.claude/skills/dsfr-components
controle="$skill/scripts/check_deferred_validation_playwright.js"
node "$controle" "$skill/examples/assembled/demarche-rendez-vous/page.html" \
  --contract "$skill/evals/contracts/rendez-vous.json"
```

- Sans option, `completion.status = SENT` signale une navigation. Sa destination et ses données restent à vérifier.
- `--contract` ajoute le parcours au clavier aux contrôles de validation différée. Lire le verdict global et le détail `contract.checks`. Si le contrat échoue, un résultat générique `SENT` ne suffit plus.
- `--contract-only` exerce uniquement le parcours défini. Ce mode convient notamment à un formulaire qui affiche une confirmation locale ou utilise des contraintes natives au repos. Exemple pour une copie de travail dont les identifiants et le texte correspondent au [contrat de rappel](../.claude/skills/dsfr-components/evals/contracts/rappel.json).

```bash
node "$controle" ./rappel.html --contract-only "$skill/evals/contracts/rappel.json"
```

### Rédiger le contrat JSON

- `baseURL` donne l’adresse fictive complète de la page. Le chemin compte pour résoudre une action relative. Le navigateur intercepte les requêtes hors ligne. Utiliser uniquement des valeurs fictives.
- `fill` associe les identifiants HTML aux saisies, dans l’ordre souhaité. Fournir une chaîne pour un texte, un numéro, un téléphone, un courriel, une adresse ou une zone de recherche. Pour une liste simple, fournir le libellé complet accessible par frappe. Pour une case ou un groupe radio, mettre `true` sur l’identifiant du choix à cocher.
- `required` énumère les identifiants à omettre un par un, même si le HTML ne les déclare pas obligatoires. Pour les radios, indiquer uniquement le choix prévu. Une liste vide limite le contrôle au parcours complet.
- Choisir une seule issue. Avec `post`, indiquer `url` et les paires `fields` attendues, y compris les valeurs vides. Les clés sont ici les noms envoyés, qui peuvent différer des identifiants. Le contrôle attend un seul POST à cette URL, encodé en `application/x-www-form-urlencoded`. Chaque clé doit apparaître une fois, dans un ordre libre. Avec `confirmation`, donner le texte visible exact du succès attendu sans envoi.

### Interpréter le résultat

La ligne `missing: null` correspond à la demande complète. Chaque autre essai repart d’une page neuve, omet uniquement le champ indiqué, vérifie le refus, la conservation des autres valeurs et la réussite après correction dans le même onglet. Une confirmation indue, une requête imprévue ou un refus sans signal observable font échouer le contrôle. Une contrainte native avec focus, un nouvel état invalide ou un nouveau message d’erreur dans le groupe peuvent témoigner du refus.

Le contrôle cible le premier formulaire de `main`, des commandes natives et une page autonome avec les ressources DSFR locales ou leur équivalent sur jsDelivr. Les requêtes étrangères au scénario, y compris les mesures d’audience, peuvent faire échouer le test. La fenêtre d’observation est de 700 ms par validation. Les fichiers, dates et heures, les listes multiples et les mises à jour plus tardives nécessitent un parcours adapté. Une commande inaccessible ou une saisie non reproduite fait échouer le test sans prouver un défaut de la page. L’interception ne prouve ni la réception par le serveur ni la restitution vocale.
