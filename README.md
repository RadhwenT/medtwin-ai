# MedTwin AI : jumeau numérique pour le suivi et la prévention en santé

Plateforme qui crée un **jumeau numérique simplifié** de chaque patient. Le jumeau apprend la normale propre au patient et le compare **à lui-même**, plutôt qu'à des seuils fixes valables pour tout le monde. Quand plusieurs mesures s'éloignent de sa normale, il prévient le médecin, pose une question au patient et propose des conseils de prévention. **Le médecin décide.**

> Projet réalisé en équipe de deux, de l'idée à la démonstration, en décembre 2026.

[![CI](https://github.com/RadhwenT/medtwin-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/RadhwenT/medtwin-ai/actions/workflows/ci.yml) ![Python](https://img.shields.io/badge/Python-FastAPI-009688) ![scikit-learn](https://img.shields.io/badge/scikit--learn-Isolation%20Forest-F7931E) ![React](https://img.shields.io/badge/React-19-61DAFB) ![Three.js](https://img.shields.io/badge/Three.js-React%20Three%20Fiber-000000) ![Android](https://img.shields.io/badge/Android-WebView-3DDC84) ![Docker](https://img.shields.io/badge/Docker-Compose-2496ED)

**Prototype : tous les patients et toutes les mesures sont fictifs.** MedTwin signale un écart à vérifier. Il ne pose aucun diagnostic et ne doit pas servir à suivre de vrais patients.

---

## Aperçu

![Connexion, avec le jumeau 3D animé](docs/captures/connexion.jpg)

**Le médecin** voit le patient face à sa propre normale, la réponse du patient et les points à vérifier, puis valide ou rejette l'alerte avec un message.

![Écran du médecin](docs/captures/medecin.jpg)

| Jumeau en plein écran : le curseur rejoue les jours passés | Espace formation : un patient fictif généré, le temps défile |
| --- | --- |
| ![Jumeau 3D en plein écran](docs/captures/jumeau.jpg) | ![Espace formation](docs/captures/formation.jpg) |

| Patient : son état en une phrase | Assistant du patient | Médecin sur téléphone |
| --- | --- | --- |
| ![Accueil du patient](docs/captures/patient-mobile.jpg) | ![Assistant du patient](docs/captures/assistant-mobile.jpg) | ![Médecin sur téléphone](docs/captures/medecin-mobile.jpg) |

*Captures réalisées avec les données de démonstration fictives, après la saisie des mesures du jour de Salah Bouzid, 62 ans.*

## L'idée

Le pouls de Salah passe de 62 à 78 battements par minute en quatre jours. Un seuil classique à 100 ne voit rien. Son jumeau, lui, sait que sa normale est entre 58 et 66 : il voit aussi que son poids monte et que son oxygène baisse. Il prévient le médecin, demande à Salah s'il a remarqué un changement (« Je suis essoufflé la nuit »), et le médecin le convoque.

**Un jumeau, trois regards : le patient comprend, le médecin anticipe, l'étudiant apprend.**

## Fonctionnalités

| Rôle | Ce qu'il peut faire |
| --- | --- |
| **Médecin** (web et téléphone) | Liste des patients triée par urgence, recherche par nom ; courbe et tableau des cinq mesures face à la normale du patient ; réponse du patient et points à vérifier ; valider ou rejeter l'alerte avec un message ; ajouter une mesure prise en consultation ; créer un patient et lui remettre un code d'invitation ; reprendre un patient avec un code de changement de médecin |
| **Patient** (téléphone) | Son état en une phrase, sans score inquiétant ; saisie des mesures du jour ; réponse à la question du jumeau ; conseils de prévention personnalisés ; assistant qui répond à ses questions ; accord donné ou retiré ; journal des accès à son dossier ; rapport PDF pour n'importe quel médecin ; bouton d'appel du 190 (SAMU) |
| **Étudiant** (web) | Patients fictifs illimités : une cause cachée parmi 8, 3 niveaux, 10 jours simulés. Il interroge, examine et décide quand il veut ; l'évolution dépend de sa décision et du jour. Un tuteur adaptatif choisit le patient suivant selon ce qu'il maîtrise |
| **Administrateur** | Crée les comptes des médecins et des étudiants sans connaître leur mot de passe (code à usage unique), les désactive ou les réactive. Il ne voit ni les patients ni leurs mesures |

**Notifications** : la bonne notification, à la bonne personne, au bon moment. Une urgence sonne jour et nuit et elle est relancée tant qu'elle n'est pas vue ; une alerte ordinaire attend 7 h ; un rappel de mesure n'arrive jamais la nuit. Rien ne se répète : vue sur l'ordinateur, la notification disparaît du téléphone. Écran verrouillé sans nom ni mesure.

## Le jumeau : statistiques et machine learning

Code : [`backend/app/detection.py`](backend/app/detection.py).

1. **Normale du patient** : médiane et dispersion de ses 7 premiers jours.
2. **Écart sérieux** : deux mesures au-delà de 3 fois la dispersion le même jour, ou un écart dans le même sens deux jours de suite.
3. **Confirmation par Isolation Forest** (scikit-learn, non supervisé), entraîné sur 3 000 variations normales simulées. Sans sa confirmation, pas d'alerte.
4. Deux sécurités n'attendent pas le modèle : un seuil dangereux dépassé, ou un écart très net.

**Résultats** sur 500 patients stables et 500 patients en dérive, **tous simulés**, sur 28 jours (`python evaluation.py`) :

| | Dérives repérées | Délai médian | Patients stables alertés à tort en 21 jours |
| --- | --- | --- | --- |
| **MedTwin** | 97,6 % | 2 jours | 6,2 % |
| Seuils fixes (100 bpm, 92 %, 160 mmHg, 38 °C) | 59,8 % | 10 jours | 0 % |

Limite : les données viennent de notre propre simulateur. Les seuils sont des valeurs de prototype, à faire valider par des médecins.

**Assistant du patient** ([`backend/app/assistant.py`](backend/app/assistant.py)) : les signes graves (douleur dans la poitrine, gêne pour respirer, paralysie) sont reconnus par des règles, jamais par le modèle. La question est comprise par un modèle TF-IDF sur des morceaux de mots et une régression logistique, entraîné sur nos phrases (fautes et mots tunisiens compris). Les réponses sont écrites à l'avance et complétées par les vraies mesures du patient : rien n'est inventé, aucune connexion Internet. Résultats (`python evaluation_assistant.py`) : signes graves reconnus 20 sur 20, aucune fausse urgence sur 6, **46 questions jamais vues comprises sur 52 (88 %)**.

## Sécurité et cadre légal

- Inscription **sur invitation uniquement** : code à 6 caractères, valable 24 h, utilisable une seule fois.
- À chaque requête, le serveur vérifie le rôle, le lien entre le médecin et le patient, et l'accord du patient.
- Mots de passe hachés avec **Argon2**, session dans un cookie HttpOnly, blocage de 5 minutes après 5 échecs.
- Toutes les consultations du dossier et les tentatives refusées sont inscrites au journal, visible par le patient.
- Si le patient retire son accord, la collecte et les alertes s'arrêtent ; l'historique reste en lecture seule.
- Le temps réel (WebSocket) ne transporte aucune donnée de santé, seulement « tel dossier a changé ».

Conçu pour respecter les textes tunisiens : l'IA signale et le médecin décide (loi 91-21), consentement écrit et retirable avec journal des accès (loi organique 2004-63), télémédecine avec un médecin et preuve du consentement (décret 2022-318). Prototype : un déploiement réel demanderait l'avis de l'INPDP et du ministère de la Santé.

**Pas encore fait** : double authentification, HTTPS, mot de passe oublié, chiffrement de la base.

## Stack technique

- **Serveur** : Python, FastAPI, SQLite, scikit-learn, NumPy, Argon2 ; rapport PDF écrit sans bibliothèque externe
- **Interface** : React 19, Vite ; jumeau 3D avec Three.js et React Three Fiber, corps et organes générés par [`outils/corps3d.py`](outils/corps3d.py) (aucun modèle externe)
- **Application Android** : coque WebView en Java, service au premier plan pour recevoir les alertes
- **Docker Compose**, **GitHub Actions**

```
├── backend/
│   ├── app/main.py            # routes de l'API et WebSocket
│   ├── app/detection.py       # le jumeau : normale, écarts, Isolation Forest, explications
│   ├── app/securite.py        # mots de passe, sessions, invitations, contrôle d'accès
│   ├── app/notifications.py   # qui prévenir, quand, et relances
│   ├── app/conseils.py        # conseils de prévention, chacun avec sa raison
│   ├── app/assistant.py       # assistant du patient
│   ├── app/formation.py       # générateur de patients et tuteur adaptatif
│   ├── app/rapport.py         # rapport PDF du patient
│   ├── app/simulateur.py      # remplace les capteurs
│   ├── app/init_demo.py       # recrée la base de démonstration
│   ├── tests/test_app.py      # 33 tests
│   └── evaluation*.py         # mesures de la détection et de l'assistant
├── frontend/src/              # écrans React et jumeau 3D
├── android/                   # application Android du patient et du médecin
└── outils/corps3d.py          # fabrication du corps en 3D
```

## Lancer le projet

### Avec Docker (recommandé)

```bash
docker compose up -d --build
```

Ouvrir **http://localhost:8000**. La base de démonstration est créée au premier démarrage, avec des dates qui se terminent ce jour-là. Pour repartir de zéro : `docker compose down -v`.

### Sous Windows

Double-cliquer sur `lancer.bat` (Python 3.10 ou plus récent ; Node.js une seule fois, pour compiler l'interface), puis ouvrir http://localhost:8000. Pour remettre la démonstration à zéro : fermer le serveur, puis `reinitialiser_demo.bat`.

### En développement

```bash
cd backend && pip install -r requirements.txt && python -m app.init_demo
uvicorn app.main:app --port 8000          # API : http://localhost:8000/docs
cd frontend && npm install && npm run dev # interface : http://localhost:5173
```

### Application Android

Ouvrir le dossier `android/` dans Android Studio, puis Run ; ou `installer_android.bat` avec un émulateur démarré. Dans l'émulateur, le serveur est à l'adresse `http://10.0.2.2:8000`.

### Comptes de démonstration

Mot de passe commun, pour la démonstration seulement : `MedTwin-demo-2026`.

| Rôle | Email |
| --- | --- |
| Médecin | `medecin@medtwin.test` |
| Patient (Salah Bouzid, 62 ans) | `salah@medtwin.test` |
| Patiente stable (Leïla Mansour) | `leila@medtwin.test` |
| Étudiant | `etudiant@medtwin.test` |
| Administrateur | `admin@medtwin.test` |

**Scénario** : connecté avec `salah@`, onglet « Mesurer », saisir cœur 78, tension 134, oxygène 94, poids 84,6 et température 36,7. L'alerte naît aussitôt chez le médecin. Avec `leila@`, un oxygène à 88 déclenche une alerte urgente.

## Tests

```bash
cd backend
python -m pytest              # 33 tests
python evaluation.py          # détection comparée à des seuils fixes
python evaluation_assistant.py
```

Les tests vérifient le contrôle d'accès (rôles, lien médecin-patient, accord retiré, compte désactivé), les invitations à usage unique, le blocage après plusieurs échecs, la naissance d'une alerte, la décision du médecin, les notifications et leurs relances, le changement de médecin et le rapport PDF.

La CI GitHub Actions lance ces tests et les deux évaluations, compile l'interface, puis démarre l'application avec Docker et y connecte le médecin de démonstration, à chaque push.

## Équipe

- **Radhwen Trabelsi**, étudiant en génie logiciel à l'IIT Sfax · [LinkedIn](https://www.linkedin.com/in/radhwen-trabelsi) · [GitHub](https://github.com/RadhwenT)
- **Anas Zayeni** · [GitHub](https://github.com/anaszayyeni-ops)

Travail fait à deux, sans répartition des parties : chacun a écrit, relu et vérifié l'ensemble.
