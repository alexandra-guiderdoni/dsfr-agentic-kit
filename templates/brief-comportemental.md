# Brief comportemental facultatif

À joindre au [mini-brief](../documentation/MODE-OPERATOIRE.md) si une action peut modifier la page, échouer ou prendre du temps. Garder les questions utiles au parcours. Pour une page de lecture simple, passer cette étape.

## Sept questions avant de générer

Questions adaptées de [Jeana Clark](https://www.24a11y.com/2026/upstream-accessibility-designing-influence-into-workflows/).

1. **États.** Que voit la personne au départ, pendant l’attente, sans résultat, en cas d’erreur et après réussite ?
2. **Transitions.** Quel geste déclenche réellement l’action ? Que peut-on explorer sans s’engager ?
3. **Focus.** Où doit arriver le clavier après chaque action ? Si la personne a poursuivi sa navigation pendant l’attente, faut-il encore déplacer le focus ?
4. **Annonces.** Quel message doit être visible, que doit entendre la personne et à quel moment ?
5. **Changements dynamiques.** Qu’est-ce qui apparaît, disparaît ou reste disponible sans recharger la page ?
6. **Reprise.** Que conserve-t-on après un refus ? Comment corriger, réessayer et éviter un double envoi ?
7. **Hypothèses.** Qu’attend-on de la personne en matière de vision, de mémoire, de compréhension ou de dextérité ? Comment vérifier cette hypothèse ?

Pour un formulaire, préciser quels champs sont obligatoires et ce qui doit se produire quand **un seul** manque. Décrire le résultat avec un exemple fictif complet, soit la destination et les données de l’envoi unique, soit le texte de confirmation locale sans envoi. [Rejouer le parcours au clavier](../documentation/PARCOURS-COMPORTEMENTAUX.md#vérifier-une-page-complète-avec-une-destination-ou-une-confirmation-connue).

## Fiche à remplir par transition importante

- Tâche et état initial —
- Geste, données attendues et effet à vérifier —
- Pendant l’attente, puis après la réponse (contenu, focus, message) —
- En cas d’échec, données conservées et moyen de reprise —
- Preuve à recueillir et cas où le test doit échouer —
- Hypothèse à vérifier ou décision encore inconnue —

## Exemple de dépôt de justificatif

La référence est renseignée. Choisir un PDF prépare le dépôt. Seul « Transmettre » envoie la référence et le fichier, une seule fois. Pendant l’attente, afficher « Envoi en cours ». Si le fichier est refusé et que la personne attend toujours sur la commande, conserver la référence, ramener le focus au fichier et lui associer le motif et la consigne de remplacement. Au remplacement, retirer le motif périmé. Confirmer après acceptation du nouveau fichier.

Au clavier, provoquer un refus, remplacer le fichier et réessayer. Vérifier les deux fichiers reçus par le service de test et l’ordre des réponses. Une confirmation sans dépôt doit faire échouer le contrôle. Vérifier séparément avec un lecteur d’écran que la consigne est entendue au bon moment. Reste à décider où afficher le refus si la personne a déjà quitté le formulaire.

[Rejouer les trois parcours au clavier](../documentation/PARCOURS-COMPORTEMENTAUX.md)
