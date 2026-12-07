# Pipeline CI/CD Spring Boot, SonarQube et Docker

Travail de Mohamed Reda Boujir. Une API Maven passe par quatre jobs GitHub Actions :

```text
build (compilation + tests + couverture)
  → sonarqube (analyse réelle + attente du Quality Gate)
    → docker-build (image multi-stage + test HTTP + export de l'image)
      → push (publication GHCR + relecture et contrôle d'identité)
```

Le pipeline est dans [.github/workflows/ci-cd.yml](.github/workflows/ci-cd.yml). Les scénarios exécutés et leurs liens sont recensés dans [LAB-RESULTATS.json](LAB-RESULTATS.json). Un échec des tests ou du Quality Gate bloque la construction et la publication.

## Application et tests

Java 17, Spring Boot 4.2.0, Maven, Spring Web, DevTools et JUnit. DevTools reste une dépendance de développement facultative et n'est pas embarqué dans le JAR exécutable de production.

Sous PowerShell :

```powershell
.\mvnw.cmd clean verify
java -jar target/demo-0.0.1-SNAPSHOT.jar
Invoke-RestMethod http://localhost:8080/hello
```

Sous Linux/macOS : `./mvnw clean verify`, puis la même commande `java -jar`.

`GET /hello` renvoie `Hello from Spring Boot!`. Quatre tests vérifient le démarrage du contexte, le message, la route HTTP via MockMvc et le rejet d'une route inconnue. Le pipeline exécute aussi un véritable appel HTTP sur le conteneur construit.

## Les quatre jobs

| Job | Condition de démarrage | Résultat |
| --- | --- | --- |
| `build` | Push sur `main`/`develop`, PR vers `main`, ou lancement manuel | Classes compilées, JAR, rapports Surefire et JaCoCo |
| `sonarqube` | Succès de `build` | Analyse des classes reçues et Quality Gate validé |
| `docker-build` | Succès de `build` et `sonarqube` | Image testée et archive Docker transférable |
| `push` | Succès de `docker-build`, événement `push` sur `main` | Publication `latest` + SHA complet du commit dans GHCR |

Chaque job utilise une machine distincte : `target/` et l'image Docker sont donc transmis explicitement par des artefacts. Le job `push` charge l'image testée sans la reconstruire. Il compare son identifiant, pousse les deux tags, interroge le manifeste distant, supprime sa copie locale puis retélécharge l'image publiée et compare à nouveau l'identifiant.

Les PR, `develop` et le déclenchement manuel ne publient aucune image. Les actions et les images de base sont épinglées par SHA/digest. Les rapports des tests et de SonarQube sont téléversés même en cas d'échec.

## SonarQube et Quality Gate

Pour rendre ce lab exécutable sur un runner hébergé sans exposer le PC sur Internet, le job démarre une **instance SonarQube Community Build temporaire** dans un service Docker. Le scanner Maven officiel analyse réellement les fichiers, les classes et le rapport JaCoCo. Le serveur disparaît avec le job ; les métriques, problèmes et conditions du Quality Gate sont conservés dans l'artefact `sonarqube-evidence-*`.

Le script `scripts/sonar_lab.py` change le mot de passe initial, crée un projet et génère un token limité à ce projet, expirant le lendemain. Les identifiants sont masqués et restent dans `RUNNER_TEMP`, jamais dans un upload. Ils sont injectés via `GITHUB_ENV` pour le scanner. Un token d'une autre instance SonarQube ne fonctionnerait pas ici.

Le gate `CI-CD - Couverture 80` ajoute une condition de **couverture globale ≥ 80 %** aux conditions standard créées par SonarQube. Cela rend le contrôle mesurable même sur ce petit projet et sa première analyse. Le profil Java hérite du profil par défaut et active également la détection des variables inutilisées. Le gate reste identique pendant les scénarios d'échec et de succès.

Seule la classe de lancement `DemoApplication.java` est exclue de la **couverture**, car son rôle se limite à appeler Spring. Elle reste analysée pour les problèmes de qualité. Le contrôleur et tout autre code applicatif restent inclus dans le seuil. Le rapport JaCoCo brut peut donc afficher un pourcentage différent du périmètre de couverture SonarQube.

Le scanner attend réellement le résultat avec `sonar.qualitygate.wait=true`. Une erreur réseau ou d'authentification n'est pas assimilée à un gate rouge. Le script de lancement ne retente que les téléchargements Maven refusés en HTTP 429, au maximum trois fois ; il ne retente pas un Quality Gate en échec.

L'instance Community est utilisée pour analyser un instantané isolé de chaque exécution, sur son unique branche SonarQube. La détection automatique du contexte GitHub est désactivée dans l'étape d'analyse. Ce montage n'offre ni historique SonarQube persistant, ni analyse native de branches ou décoration de PR. Le SHA GitHub et les artefacts permettent de retrouver chaque résultat. Le gate bloque la **publication** par `needs` ; aucune protection de branche GitHub n'est configurée par ce lab.

### Variante : instance SonarQube persistante

Pour remplacer le service temporaire par votre serveur :

1. Créer le projet `spring-boot-cicd-lab` sur cette instance et lui assigner un Quality Gate adapté.
2. Enregistrer `SONAR_TOKEN` et `SONAR_HOST_URL` dans Settings → Secrets and variables → Actions → Secrets.
3. Retirer le service Docker et l'étape d'initialisation ; injecter ces deux secrets dans l'environnement du job `sonarqube`.
4. Conserver le téléchargement de `target/` et l'unique commande d'analyse avec attente du gate. Adapter la collecte pour utiliser le token plutôt que l'état administrateur temporaire.

Un runner cloud ne peut pas joindre le `localhost` de votre PC. Pour une instance locale persistante, utiliser un runner privé ayant accès au serveur. SonarQube Cloud nécessite aussi sa configuration d'organisation/projet ; modifier uniquement l'URL ne suffit pas.

## Registre et secrets

Le registre choisi est **GitHub Container Registry**, l'une des options du lab :

```text
ghcr.io/whosredais/spring-boot-cicd-lab:latest
ghcr.io/whosredais/spring-boot-cicd-lab:<SHA-complet-du-commit>
```

GitHub fournit automatiquement `GITHUB_TOKEN`. Seul le job `push` reçoit `packages: write` et s'authentifie avec `docker/login-action`. Aucun mot de passe Docker Hub ni PAT personnel n'est nécessaire. `DOCKER_USERNAME` et `DOCKER_PASSWORD` ne sont utiles que pour la variante Docker Hub, non utilisée ici.

Le package GHCR peut être privé à sa création : un dépôt public ne garantit pas un package public. Le pipeline effectue sa vérification en étant authentifié. Pour récupérer un package privé depuis votre PC, authentifiez Docker à GHCR avec un compte autorisé, puis :

```powershell
docker pull ghcr.io/whosredais/spring-boot-cicd-lab:latest
docker run --rm -p 127.0.0.1:8080:8080 ghcr.io/whosredais/spring-boot-cicd-lab:latest
```

En production, utiliser le SHA vérifié ou le digest plutôt que dépendre de `latest`.

## Construction locale

```powershell
docker build -t spring-cicd-lab:local .
python scripts/smoke.py spring-cicd-lab:local
```

L'image finale contient le JRE et le JAR, s'exécute avec l'utilisateur non-root 10001 et expose le port 8080. Le script de test utilise un port hôte libre et supprime uniquement son propre conteneur. Le Dockerfile recompile avec Maven, sans réexécuter les tests déjà validés ; le contexte provient du même commit que l'analyse.

## Consulter les preuves

- [Exécutions GitHub Actions](https://github.com/whosredais/spring-boot-cicd-lab/actions).
- [Package GHCR](https://github.com/users/whosredais/packages/container/package/spring-boot-cicd-lab).
- `test-reports-*` : assertions, erreurs et couverture.
- `sonarqube-evidence-*` : métriques JSON, issues, statut et conditions du gate.
- `container-test-*` : réponse HTTP du conteneur.
- `registry-evidence-*` : publication des tags, manifeste, pull et identité de l'image.
- `docker-image-*` : image testée, conservée deux jours pour le transfert entre jobs.

La publication dans un registre produit une image déployable ; ce lab ne déploie pas de serveur de production.

Références : [SonarScanner for Maven](https://docs.sonarsource.com/sonarqube-server/analyzing-source-code/scanners/sonarscanner-for-maven), [partage d'une image entre jobs](https://docs.docker.com/build/ci/github-actions/share-image-jobs/), [publication d'images avec GitHub Actions](https://docs.github.com/en/actions/tutorials/publish-packages/publish-docker-images).

## Résultats vérifiés le 7 décembre 2026

| Scénario | build | sonarqube | docker-build | push |
| --- | --- | --- | --- | --- |
| [Test volontairement faux](https://github.com/whosredais/spring-boot-cicd-lab/actions/runs/47913662129) | failure | skipped | skipped | skipped |
| [Qualité insuffisante](https://github.com/whosredais/spring-boot-cicd-lab/actions/runs/47913846710) | success | failure | skipped | skipped |
| [Code corrigé et publication](https://github.com/whosredais/spring-boot-cicd-lab/actions/runs/47914367923) | success | success | success | success |

Quatre tests réussis dans le scénario final. Couverture SonarQube : **100.0 %**, contre **10.0 %** dans le scénario rouge. Le contrôleur est couvert ; le lanceur Spring est exclu uniquement de la mesure de couverture, comme expliqué ci-dessus.

Image publiée, manifeste distant vérifié et image retéléchargée avec contrôle de son identité :

```text
ghcr.io/whosredais/spring-boot-cicd-lab:2ab48b6f054a204ae2ada4e58b7d63d24196cc96
ghcr.io/whosredais/spring-boot-cicd-lab@sha256:853ef89ab91262b72f1977de65a6892aefc52cd496847c574ced1b2c34731fae
```

Le commit d’application testé est `2ab48b6f054a204ae2ada4e58b7d63d24196cc96`. L’éventuel commit documentaire suivant ne modifie pas l’application ni le workflow. Les exécutions rouges sont les deux exercices volontaires du lab, désormais corrigés sur `main`.
