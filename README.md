# Tiny World releases

Ce dépôt public sert uniquement à publier les builds, packs de contenu et manifestes de mise à jour de Tiny World. Le code source du jeu est conservé dans un dépôt privé.

Les releases sont produites par le workflow du projet Godot. Le launcher consulte ce dépôt pour les mises à jour.

Le [catalogue des builds](catalog.json) regroupe `main` et les versions de test des branches de travail. [GitHub Pages](https://sinikebe.github.io/tiny-world-releases/) sert le dernier jeu Web de `main`. La [liste des versions Web](https://sinikebe.github.io/tiny-world-releases/builds.html) permet d'ouvrir toutes les versions Web encore présentes dans le catalogue, y compris les anciennes versions de `main` et des branches actives. Le bouton **Versions Web**, ajouté à chaque page de jeu publiée, ramène à cette liste et indique la version en cours. Les anciennes versions ont chacune leur propre URL ; la dernière version de `main` garde l'URL racine. Une ancienne version peut ne pas lire les sauvegardes créées avec une version plus récente.

Un merge supprime la branche source, ses releases de test et ses pages Web au prochain déploiement. Les versions Web partagent les fichiers identiques du moteur Godot ; chacune garde son propre pack de jeu et son URL. La publication Pages échoue si le site assemblé dépasse 900 Mio, au lieu d'omettre des versions du catalogue. Ce seuil laisse une marge sous la limite de GitHub Pages ; il faudra réduire la taille des exports ou adapter l'hébergement si le catalogue l'atteint.
