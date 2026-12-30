# Essais du 30 décembre 2026 sur les parcours DSFR

Les données de ces exemples sont fictives. Les fichiers HTML sont conservés comme texte. Les trois scripts ouvrent Chromium hors ligne, sans serveur. Ils ne modifient ni les composants ni les règles du Kit. Les essais ne permettent pas de conclure à la conformité RGAA ou au rendu vocal.

Base du Kit `e0bb396dd75efb54b25f33b57ca52892ae0ca312`. L’archive du 26 décembre utilise `46d7c85377860b7e15795b41f33dfb59798a4805`. Les rejeux du 30 utilisent le DSFR 1.15.4.

## Rejouer les trois témoins

Depuis cette branche, utiliser Python 3 avec Playwright 1.62.0 et son Chromium (151.0.7922.34 lors de la mesure). La variable d’environnement désigne le répertoire local du paquet officiel `@gouvfr/dsfr@1.15.4` contenant `dist/`. Les ressources et le navigateur doivent être disponibles avant le test.

```sh
cd tickets/preuves-41-43
export DSFR_OFFICIAL_PACKAGE_DIR="/chemin/absolu/vers/le/paquet"
export CAPTURES="$(mktemp -d)"
python3 -B menu.py
python3 -B rappel.py avant
python3 -B rappel.py apres
python3 -B destination.py
```

Exécuter séparément les quatre commandes Python. **La deuxième doit échouer avec le code 1** pour les deux omissions. Les trois autres doivent sortir avec le code 0. Le répertoire facultatif `CAPTURES` reçoit les images du menu et du rappel. Les captures peuvent varier selon les polices et le navigateur.

## [Nº 41 · HTML et ARIA](https://github.com/alexandra-guiderdoni/dsfr-agentic-kit/issues/41)

[Classement](classement.csv) des 100 cas T de SKILLZ et des 60 témoins H, avec trois permutations identiques dans les quatre conditions et les deux clients. Pour chaque lot de 160 extraits, le temps et les jetons ne figurent que sur la ligne T. Les lignes en échec de format comptent les réponses récupérables après retrait des balises Markdown. Les catégories par ligne se somment à la taille du corpus. Les contenus de SKILLZ et les conversations ne sont pas redistribués.

Les [150 retouches](retouches.csv) sont vérifiées par fragment. La réussite exige de corriger les défauts, de préserver les éléments valides et le périmètre, de passer le contrôle clavier et de ne laisser aucun constat axe ARIA du test. La condition `kit+dsfr` ajoute à la fiche W3C une précision sur les composants dynamiques, après analyse des premiers résultats. Les [coûts](couts.csv) couvrent cinq fragments par ligne de retouche ou une page par ligne de génération. Les séries Qwen4 en accès direct et Claude emploient des méthodes de retouche différentes.

Le script du [menu](menu.png) reproduit les trois états à partir du même fragment. Le premier et le troisième sont identiques. Dans le deuxième, seule la référence au bouton est supprimée. Le JavaScript DSFR la rétablit. Le test ouvre le menu au clavier, contrôle son nom et vérifie le retour du focus après Échap. Les captures doivent être identiques entre les trois états du même rejeu.

## [Nº 42 · Formulaires](https://github.com/alexandra-guiderdoni/dsfr-agentic-kit/issues/42)

[Résultats par paire](formulaires.csv) avec documentation et ressources officielles seules (A) ou avec le Kit en plus (B). Les quatre premières paires de chaque demande et la cinquième relèvent de deux configurations distinctes de Pi et Qwen4. Les durées plafonnées et les jetons des tours terminés ne donnent pas un coût complet. La grille initiale et le [contrôle complémentaire des omissions](omissions.csv) sont distincts.

Le rappel reproduit le cas `j3vr3` avec le créneau du matin. Comparer les captures [avant](avant.png) et [après](apres.png) pour le téléphone vide. Le test vérifie aussi le nom vide, la correction puis une nouvelle omission. La copie corrigée est un témoin expérimental limité à ces champs. Elle conserve notamment le lien « Menu » sans cible. Les captures et la retouche concernent une seule page sur les vingt.

## [Nº 43 · Destination](https://github.com/alexandra-guiderdoni/dsfr-agentic-kit/issues/43)

La [matrice](parcours.csv) compare les contrôles du Kit aux actions observées. P1 vérifie le refus de l’envoi vide. P2 et P3 vérifient le dépôt attendu à la souris puis au clavier. P4 vérifie la recherche et le retour du focus. P5 vérifie le nom et le rôle du bouton. Une valeur de 1 signifie que le point est satisfait. Les deux exemples d’images sont hors parcours. Les témoins 00 et 19 ne comptent pas parmi les 22 retouches.

Le script séparé vérifie douze variantes du formulaire fourni par le Kit. La page est servie à la racine de l’origine fictive. Le contrat exige un seul POST, une URL exacte, un encodage de formulaire et six paires clé-valeur dans un ordre libre. Trois variantes valides sont acceptées et neuf sont refusées pour le motif attendu. La fenêtre d’observation après validation est de 700 ms. Le cas 32 reproduit l’effet HTML de la configuration modifiée. La [capture avant envoi](envoi.png) est identique pour la cible correcte, la cible erronée et la cible rétablie. Seule la trace distingue les destinations.
