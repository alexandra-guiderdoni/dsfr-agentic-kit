# Feuille de route produit du DSFR Agentic Kit

État au 15 décembre 2026. Document de cadrage : **ni spécification exécutable ni autorisation de mettre en œuvre les pistes**. Le Kit garde `page.json`, les générateurs Python, les skills et le HTML DSFR. Les preuves techniques, les observations VoiceOver et les décisions humaines restent distinctes.

## Premier lot : sécuriser une retouche et faire essayer le prototype

### 1. Bloquer les retouches hors périmètre

**Préjudice :** une page peut être techniquement valide alors qu’une information a changé sans avoir été demandée. Sur l’exemple « Demande de rendez-vous », demander un nouveau libellé de soumission. La recette accepte ce seul changement et refuse une modification supplémentaire de la légende du groupe ou de la destination. Comparer les changements réels du JSON et du HTML avant livraison.

**État :** écart reproduit ; patch d’essai testé en copie isolée, pas intégré. [Contre-revue et cas discriminant #22](https://github.com/alexandra-guiderdoni/dsfr-agentic-kit/issues/22#issuecomment-7721248785).

### 2. Donner un reçu de retouche lisible

Afficher une courte comparaison avant/après, fondée sur le diff réel : « Envoyer la demande → Vérifier ma demande ; destination inchangée ». Nommer la cause d’un refus et identifier le HTML accepté. Commencer en texte ; ne pas construire d’interface si la restitution existante suffit.

### 3. Faire rejouer la retouche avec VoiceOver

Sans capture ni aide visuelle, une personne doit retrouver ce qui a changé, comprendre le refus de la variante hors périmètre et retrouver le dernier HTML accepté. Séparer la preuve du diff de l’information effectivement retrouvée avec VoiceOver. Si un geste échoue, corriger d’abord l’erreur, le lien ou le reçu précis qui fait obstacle.

**État :** [protocole #22](https://github.com/alexandra-guiderdoni/dsfr-agentic-kit/issues/22#issuecomment-7721587750) publié ; aucune séance native exécutée.

### 4. Rendre le premier essai évident

Proposer une seule entrée « Essayer le suivi de dossier » : où ouvrir l’artefact, quoi essayer et comment reprendre le projet. Donner la fiche à une autre personne sans explication orale ; noter le premier obstacle plutôt que créer un nouvel installateur.

**État :** [fiche de remise #21](https://github.com/alexandra-guiderdoni/dsfr-agentic-kit/issues/21#issuecomment-7721673498) publiée. L’exemple actuel affiche un statut fixe et des liens d’illustration.

## Pistes suivantes : intervenir quand le besoin est observé

### 5. Livrer un parcours, pas seulement une page

Si la reprise du suivi de dossier le justifie, utiliser des données fictives pour distinguer un dossier reconnu d’un numéro inconnu, puis permettre la correction. L’équipe doit pouvoir réussir le parcours et expliquer ce qui est simulé. Un écran de confirmation ne prouve pas une action métier. Poursuivre dans [#21](https://github.com/alexandra-guiderdoni/dsfr-agentic-kit/issues/21).

### 6. Faciliter le partage hors atelier

Ouvrir le HTML livré sur un autre poste sans compte d’agent ni serveur de conception. Vérifier les ressources et, pour un besoin intranet, rejouer sans accès au CDN. Ne pas annoncer un export autonome tant que ce contrôle n’a pas abouti.

### 7. Faire apparaître les limites au bon endroit

Dans le bilan de remise, séparer « HTML généré », « contrôles DSFR exécutés », « parcours fonctionnel essayé » et « restitution VoiceOver non vérifiée ». Conserver erreurs et contrôles non exécutés. Aucun succès à un niveau ne vaut preuve pour les autres.

### 8. Rendre l’installation Python prévisible

Exercer les mêmes cas valide et invalide avec les versions candidates, puis aligner le minimum dans le prévol, la documentation et la CI. Mesurer l’impact sur les recettes déjà épinglées. Ne pas relever le minimum pour un MCP hypothétique. [#23 : qualification du minimum Python](https://github.com/alexandra-guiderdoni/dsfr-agentic-kit/issues/23).

### 9. Qualifier Pi + Qwen sans créer de variante par défaut

Jouer la même retouche pour Claude Code, Codex et Pi + Qwen local, avec le même oracle. Vérifier séparément le chargement effectif du skill et le résultat. Essayer une fiche courte seulement si Qwen charge le bon skill mais en perd une étape ou une règle ; l’évaluer sur une autre retouche et préserver les garde-fous.

**État :** [protocole sans MCP](https://github.com/alexandra-guiderdoni/dsfr-agentic-kit/issues/22#issuecomment-7721705240) et [condition de distillation](https://github.com/alexandra-guiderdoni/dsfr-agentic-kit/issues/22#issuecomment-7721741315) documentés ; aucun essai lancé.

### 10. Simplifier la recherche d’un composant si elle pose problème

Réutiliser l’index existant : nom et usage d’abord, fiche du composant retenu ensuite. Mesurer les mauvais choix et consultations inutiles avant d’ajouter une règle. Ne pas dupliquer le catalogue et ne pas présumer une économie de tokens.

## Ambitions produit à préserver (WATCH)

Ces orientations prolongent [l’arbitrage complémentaire de #22](https://github.com/alexandra-guiderdoni/dsfr-agentic-kit/issues/22#issuecomment-7721908621). **WATCH** signifie que le besoin mérite d’être suivi ; il ne valide ni une fonctionnalité, ni une architecture, ni un démarrage de travaux. Les pilotes de prise en main et de retouche des dix pistes restent prioritaires.

### Interopérabilité universelle du Kit

**Ambition.** Rendre le Kit facile à distribuer, à découvrir et à consommer depuis Claude Code, Codex, Pi, avec des modèles locaux et d’autres agents. La référence actuelle reste la lecture ciblée des skills et l’appel aux scripts existants par le CLI. L’indépendance du générateur vis-à-vis du modèle ne prouve pas qu’un skill est découvrable ni bien suivi dans chaque client.

**Quand réexaminer.** Un consommateur identifié doit rencontrer un obstacle d’intégration reproductible (installation, découverte du bon composant ou skill, accès au CLI, récupération des résultats), ou présenter un cas où une interface standardisée pourrait réduire un effort mesurable. Commencer par vérifier si un lien, un exemple, le profil existant ou une entrée CLI plus simple suffit. Pas de pilote de serveur pour une gêne seulement supposée.

**Comment décider.** Sur un cas réel mais synthétique, comparer skills + CLI et la plus petite variante utile, à versions, capacités, données, permissions et vérificateur indépendants équivalents. Mesurer le temps jusqu’au premier résultat exploitable, les étapes de configuration et leur reprise, la découverte effective, les dépendances, le contexte réellement chargé, la latence et le coût de maintenance. Vérifier la parité des succès, refus, erreurs, délais et preuves ; une réponse d’outil ou un transport réussi ne vaut pas résultat. Un MCP ne se justifie que si ce bilan démontre un bénéfice net d’intégration, de distribution, de découverte ou de maintenance, sans affaiblir les garanties ni imposer le serveur à tous les consommateurs. Ne choisir ni langage, ni transport, ni dépendance avant cette preuve.

### Atelier de conception accessible

**Ambition.** Permettre avec VoiceOver, sans aide visuelle, d’explorer les pages et composants, de modifier les propriétés, de déplacer les composants, de comparer des variantes, d’approuver ou refuser une proposition et de consulter son historique et ses preuves. Lire ou retoucher du JSON, ou réussir la recette ponctuelle de #22, ne démontre pas à lui seul une expérience de conception complète.

**Quand réexaminer.** Partir d’une tâche de conception réelle où la chaîne actuelle (skills, CLI, texte et HTML) laisse une personne bloquée ou impose des allers-retours coûteux et observables. Vérifier d’abord si un meilleur reçu textuel, un repère de navigation ou la fiche de remise résout l’obstacle. Sans besoin distinct constaté, conserver WATCH.

**Comment décider.** Si l’obstacle persiste, comparer la chaîne actuelle au plus petit prototype HTML DSFR sémantique issu des mêmes données, sur la même tâche. Faire rejouer au clavier seul puis avec VoiceOver natif, sans capture ni aide visuelle. Vérifier que la personne retrouve la bonne cible et son contexte, distingue l’avant de l’après, peut refuser une proposition sans effet et retrouve après acceptation la modification, l’historique et la version livrée. Mesurer la réussite, les demandes d’aide, le temps et les erreurs ; vérifier l’effet indépendamment de l’annonce ou de l’arbre d’accessibilité. N’étendre l’atelier que si le blocage est levé avec un effort moindre et sans perdre l’intégrité du document, les choix humains ni les preuves. Une seule source de données : pas de deuxième éditeur ou moteur imposé, pas de React, A2UI ou MCP par défaut.

## Règle de décision

Pas de série de nouveaux tickets. Réutiliser [#21](https://github.com/alexandra-guiderdoni/dsfr-agentic-kit/issues/21) pour la prise en main et les parcours, [#22](https://github.com/alexandra-guiderdoni/dsfr-agentic-kit/issues/22) pour la retouche et son usage par les agents, [#23](https://github.com/alexandra-guiderdoni/dsfr-agentic-kit/issues/23) pour Python. Le premier résultat attendu est une retouche sans dérive, suivie d’une remise que quelqu’un d’autre peut rejouer. Pas de nouveau MCP, moteur de rendu, éditeur ou installateur sans besoin distinct démontré.
