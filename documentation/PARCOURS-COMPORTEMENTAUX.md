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
