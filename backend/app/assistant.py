"""L'assistant du patient. Il comprend la question, puis répond avec les mesures du patient.

1. Sécurité d'abord : les signes graves sont reconnus par des règles, jamais par le modèle.
2. Compréhension : un classifieur (TF-IDF sur des morceaux de mots, puis régression logistique) reconnaît
   le sujet, même avec des fautes ou des mots tunisiens. S'il hésite, l'assistant le dit au lieu de deviner.
3. Réponse : des phrases écrites par nous, complétées par les vraies mesures. Aucun texte n'est inventé,
   rien ne sort du serveur, et la conversation n'est pas enregistrée.
Les textes sont à faire relire par un médecin, et les mots tunisiens par des patients.
"""

import re
import unicodedata
import warnings
from functools import lru_cache

import numpy as np
from sklearn.linear_model import LogisticRegression

SEUIL = 0.30  # en dessous, on ne devine pas

# Tableaux de textes, gardés en lignes longues : on lit mieux un sujet par ligne.
# fmt: off
GRAVES = ("poitrine", "thorac", "malaise", "evanou", "perdu connaissance", "perds connaissance", "paralys", "etouffe", "peux plus respirer", "mal a respirer",
          "peine a respirer", "arrive pas a respirer", "arrive plus a respirer", "essouffle au repos", "essouffle meme assis", "saigne", "crache du sang",
          "vomis du sang", "bouche deform", "visage deform", "bras engourdi", "arrive plus a parler", "convuls", "levres bleu", "sadri", "netnafes", "صدري", "نتنفس")
GRAVES_REGLES = re.compile(
    r"(bouche|visage|bras|jambe|cote).{0,18}(deform|engourdi|paralys|bouge plus|tombe d'un coup)"
    r"|(plus|pas|mal|peine|difficulte|difficile|du mal).{0,14}(a|de) respirer|respire (tres |vraiment )?mal"
    r"|(essouffl|souffle).{0,22}(assis|repos|allonge|en parlant|quand je parle|sans rien faire)"
    r"|(douleur|mal|serre|brule|pression).{0,18}(au coeur|torse|thorax|machoire)|trouve plus mes mots")
DETRESSE = ("suicid", "mourir", "en finir", "me tuer", "plus envie de vivre", "nheb nmout", "نموت")

EXEMPLES = {
    "bonjour": ["slm", "cc", "bonjour a vous", "salut ca va", "bonjour", "salut", "bonsoir", "coucou", "salem", "aslema", "ahla", "السلام", "hello", "bjr"],
    "merci": ["merci", "merci beaucoup", "ok merci", "d'accord", "super merci", "yaichek", "aichek", "شكرا", "au revoir", "bislema"],
    "bilan": ["je vais bien", "ca va ou pas", "mon corps va bien", "est ce grave mes resultats", "fais le point sur ma sante", "mon bilan", "mes valeurs", "tout est bon", "quoi de neuf dans mes mesures", "comment je vais", "est ce que je vais bien", "resume de ma sante", "mes mesures sont bonnes", "tout va bien pour moi", "donne moi mon bilan", "quel est mon etat",
              "mes resultats du jour", "mes mesures sont normales", "est ce que c'est normal", "analyse mes mesures", "chnowa hali", "kifeh hali lyoum", "resume du jour", "mes chiffres sont bons"],
    "frequence_cardiaque": ["mon coeur s'emballe", "mon coeur fait des bonds", "le coeur", "mon coeur a 90", "tachycardie", "mon coeur cogne", "dagat galbi", "coeur irregulier", "pourquoi mon coeur bat plus vite", "mon coeur s'accelere", "mon pouls est eleve", "palpitations", "battements de coeur rapides", "frequence cardiaque",
                            "mon coeur bat lentement", "combien de battements par minute", "mon coeur bat fort", "galbi ydreb", "galbi yjri", "coeur trop rapide", "rythme cardiaque", "bpm eleve", "قلبي يضرب"],
    "poids": ["me peser tous les jours", "pourquoi la balance", "peser", "je pese plus", "2 kilos de plus", "mon poids", "pourquoi surveiller mon poids", "j'ai pris du poids", "j'ai grossi vite", "je prends des kilos", "mon poids augmente", "j'ai perdu du poids", "la balance monte", "pourquoi me peser", "wazni zed", "kilos en plus", "j'ai maigri"],
    "oxygene": ["oxygene", "mon taux d'oxygene", "saturation", "mon oxygene est bas", "saturation en oxygene", "c'est quoi l'oxymetre", "taux d'oxygene dans le sang", "ma saturation baisse", "spo2", "oxygene a 94", "l'appareil au doigt", "pourquoi mesurer l'oxygene", "saturation faible"],
    "tension": ["hypertendu", "la tension", "mon chiffre de tension", "tension 14 9", "ma pression arterielle", "tension qui descend", "ma tension est haute", "tension arterielle", "hypertension", "tension trop elevee", "ma tension est basse", "que veut dire 14 de tension", "la tansion tal3a", "tansion", "chute de tension", "tension 160"],
    "temperature": ["fiebre", "39 de fievre", "temperature", "thermometre", "j'ai de la fievre", "ma temperature est elevee", "j'ai 38", "temperature du corps", "je suis chaud", "skhana", "3andi skhana", "fievre", "frissons et fievre", "سخانة"],
    "comment_mesurer": ["comment faire la mesure", "le matin ou le soir pour mesurer", "bonne facon de mesurer", "comment mettre le tensiometre", "comment prendre ma tension", "comment bien mesurer", "comment utiliser l'oxymetre", "a quelle heure me mesurer", "quand dois je prendre mes mesures", "comment me peser",
                        "comment prendre ma temperature", "combien de fois par jour mesurer", "bien prendre les mesures", "kifech n9is tansion", "position pour prendre la tension"],
    "oubli": ["oubli de mes comprimes", "j'ai oublie mes cachets", "pas pris mon traitement", "oublie dose", "j'ai oublie mon medicament", "j'ai oublie de prendre mon comprime", "j'ai saute une prise", "j'ai pas pris mes medicaments hier", "oubli de traitement", "nsit dwaya", "j'ai rate ma dose", "je n'ai plus de medicaments", "plus de comprimes a la maison"],
    "traitement": ["arreter les medicaments", "doubler la dose", "prendre de l'ibuprofene", "mes cachets", "puis je arreter un medicament", "puis je arreter mon medicament", "je veux arreter le traitement", "puis je prendre deux comprimes", "changer la dose", "puis je prendre du paracetamol", "ce medicament est dangereux",
                   "effets secondaires", "puis je diminuer mon traitement", "quel medicament prendre", "n9oss eddwe", "je peux prendre un anti inflammatoire", "remplacer mon medicament"],
    "symptome": ["je suis epuise", "aucune energie", "je me sens mal", "j'ai les pieds enfles", "je suis a bout de souffle quand je monte", "je suis fatigue tout le temps", "la tete tourne debout", "j'ai une douleur au dos", "je suis essouffle la nuit", "je suis essouffle dans l'escalier", "mes jambes sont gonflees", "mes chevilles gonflent", "je suis tres fatigue", "j'ai la tete qui tourne", "j'ai des vertiges", "je tousse",
                 "je me sens faible", "j'ai mal a la tete", "je ne me sens pas bien", "ta3ben barcha", "rasi youja3", "saqi metnafkha", "je dors mal a cause de la toux", "j'ai des nausees", "j'ai mal au ventre", "تعبان", "je me sens pas bien aujourd'hui"],
    "conseils": ["que dois je faire", "que puis je faire", "donne moi des conseils", "tes conseils", "comment aller mieux", "comment proteger mon coeur", "quoi faire en attendant", "que faire pour ameliorer mes mesures", "comment prevenir", "des recommandations",
                 "chnowa na3mel", "chneya lazem na3mel", "comment eviter que ca recommence", "un conseil pour aujourd'hui", "que me recommandes tu", "شنوة نعمل"],
    "medecin": ["le docteur a regarde", "mon docteur a lu", "le medecin a repondu", "mon medecin est au courant", "a t il vu mes resultats", "consultation", "message a mon docteur", "qu'a dit le medecin", "est ce que mon medecin a vu", "mon medecin est prevenu", "quand mon medecin va repondre", "je veux parler a mon medecin", "contacter le docteur", "envoyer un message au medecin", "toubib chef", "nheb nahki maa tbib",
                "prendre rendez vous", "pourquoi j'ai une alerte", "que se passe t il avec mon alerte", "prevenir mon medecin"],
    "alimentation": ["manger", "repas", "le sucre", "gras et huile", "que dois je manger", "puis je manger du sale", "le sel est il mauvais", "quel regime suivre", "aliments a eviter", "puis je manger de la harissa", "cafe et coeur", "puis je boire du cafe", "nourriture", "melh", "recettes sans sel"],
    "eau": ["litres d'eau", "combien de verres d'eau", "quelle quantite d'eau", "boire en ete", "boire", "nochreb elma", "combien d'eau boire", "dois je boire plus", "il fait chaud que boire", "je bois peu", "puis je boire beaucoup d'eau", "boire de l'eau", "deshydratation", "je n'ai pas soif"],
    "activite": ["marcher est bon", "la marche", "courir", "le velo", "sport", "faire du foot", "bouger plus", "le menage me fatigue t il", "puis je faire du sport", "puis je marcher", "exercice physique", "quel sport faire", "puis je courir", "puis je monter les escaliers", "nemchi barcha", "reprendre le sport", "natation", "jardinage"],
    "sommeil_stress": ["pas dormi de la nuit", "trop de stress au travail", "mes nuits sont mauvaises", "je suis stresse", "je dors mal", "je n'arrive pas a dormir", "insomnie", "je suis angoisse", "je m'inquiete", "j'ai peur pour ma sante", "comment me detendre", "ma nraqedch", "anxiete"],
    "tabac": ["fumer", "ma cigarette du matin", "je fume", "arreter de fumer", "cigarette et coeur", "tabac", "chicha", "la chicha est dangereuse", "ndakhen", "vapoter"],
    "jumeau": ["es tu une ia", "comment tu calcules", "l'application marche comment", "comment marche le jumeau", "c'est quoi un jumeau numerique", "comment fonctionne medtwin", "est ce que c'est une intelligence artificielle", "comment vous savez que c'est anormal", "c'est quoi ma normale", "qui es tu", "tu es un robot", "zone habituelle"],
    "donnees": ["effacer mon compte", "ma famille peut elle voir mon dossier", "qui lit mes informations", "qui voit mes donnees", "mes donnees sont protegees", "vie privee", "supprimer mes donnees", "retirer mon accord", "qui a acces a mon dossier", "est ce que ma famille voit", "confidentialite", "vendre mes donnees"],
    "autre": ["il va pleuvoir", "la meteo de demain", "qui est le ministre", "resultat du match", "une histoire", "calcule 12 fois 8", "ou acheter un velo", "quelle heure est il", "parle moi de l'histoire de tunis", "quel temps fait il", "raconte une blague", "qui a gagne le match", "quelle est la capitale", "ecris un poeme", "combien coute une voiture", "aide moi pour mes devoirs", "recette de gateau", "programme tele", "prix du billet",
              "traduis cette phrase", "quel film regarder", "comment reparer mon telephone", "les elections", "la bourse"],
}
MESURES = dict(frequence_cardiaque="Votre cœur", poids="Votre poids", oxygene="Votre oxygène", tension="Votre tension", temperature="Votre température")
SAVOIR = dict(
    frequence_cardiaque="Le cœur peut accélérer après un effort, un café, une mauvaise nuit, un stress ou une fièvre. S'il reste rapide au repos, votre médecin doit en chercher la cause.",
    poids="Une prise de poids rapide, en quelques jours, vient souvent de l'eau que le corps garde. Pesez-vous chaque matin, dans les mêmes conditions.",
    oxygene="Des doigts froids ou du vernis peuvent fausser la mesure. Réchauffez vos mains et recommencez. Si la valeur reste basse, votre médecin doit le savoir.",
    tension="La tension change dans la journée. Elle monte avec le stress, le sel ou un médicament oublié. Reposez-vous 5 minutes, puis remesurez.",
    temperature="La température monte souvent quand le corps se défend contre une infection. Reposez-vous et reprenez-la dans quelques heures.")
FIXES = dict(
    bonjour=("Bonjour ! Posez-moi une question sur vos mesures, ou demandez-moi votre bilan du jour.", ["Fais mon bilan du jour", "Comment marche mon jumeau ?"], []),
    merci=("Avec plaisir. Je reste là si vous avez une autre question.", ["Fais mon bilan du jour"], []),
    comment_mesurer=("Mesurez-vous chaque matin, dans les mêmes conditions. Tension : assis, après 5 minutes de repos, le bras posé sur une table. Oxygène : main chaude, sans vernis, doigt immobile. "
                     "Poids : après être allé aux toilettes, avant le petit-déjeuner.", ["Pourquoi surveiller mon poids ?"], ["mesurer"]),
    oubli=("Ne prenez pas de double dose pour rattraper. Regardez la notice ou appelez votre pharmacien, et dites-le à votre médecin : cela l'aide à comprendre vos mesures.", ["Puis-je arrêter un médicament ?"], ["signaler"]),
    traitement=("Ne changez rien à votre traitement sans l'avis de votre médecin, même si vous allez mieux. Avant de prendre un autre médicament, demandez à votre pharmacien ou à votre médecin.", ["J'ai oublié un médicament"], ["signaler"]),
    symptome=("Merci de me le dire. Ce que vous ressentez compte autant que les chiffres. Mesurez-vous maintenant, et prévenez votre médecin. Si cela s'aggrave vite, appelez le 190.", ["Fais mon bilan du jour"], ["signaler", "mesurer"]),
    alimentation=("Mangez moins salé : attention au pain, à l'harissa, aux conserves et aux plats préparés, qui contiennent beaucoup de sel. Pour un régime adapté à votre maladie, demandez à votre médecin.", ["Combien d'eau boire ?"], []),
    eau=("Buvez régulièrement, surtout quand il fait chaud. Mais si votre médecin vous a donné une limite, respectez-la : avec certaines maladies du cœur, trop boire peut être dangereux.", ["Pourquoi surveiller mon poids ?"], ["signaler"]),
    sommeil_stress=("Le stress et le manque de sommeil peuvent accélérer le cœur et faire monter la tension. Essayez de respirer lentement pendant 5 minutes, assis au calme. Si cela dure, parlez-en à votre médecin.", ["Pourquoi mon cœur bat plus vite ?"], ["signaler"]),
    tabac=("Arrêter de fumer est l'une des meilleures choses pour votre cœur, à tout âge. La chicha est aussi nocive. Votre médecin peut vous aider à arrêter.", ["Puis-je faire du sport ?"], ["signaler"]),
    jumeau=("Votre jumeau apprend vos valeurs habituelles pendant 7 jours. Ensuite, il vous compare à vous-même, pas aux autres. Quand plusieurs mesures s'éloignent, il prévient votre médecin, et c'est lui qui décide.", ["Fais mon bilan du jour", "Qui voit mes données ?"], []),
    donnees=("Seul votre médecin voit votre dossier. Chaque consultation est notée dans « Accords », et vous pouvez retirer votre accord à tout moment. Notre conversation n'est pas enregistrée.", ["Comment marche mon jumeau ?"], ["accords"]),
    autre=("Je suis là seulement pour votre santé et vos mesures.", ["Fais mon bilan du jour", "Comment bien me mesurer ?"], []),
)

# fmt: on


def simplifier(texte: str) -> str:
    """Minuscules, sans accents ni espaces en trop."""
    q = unicodedata.normalize("NFD", texte.lower().replace("œ", "oe").replace("’", "'"))
    return " ".join("".join(c for c in q if unicodedata.category(c) != "Mn").split())


def grave(texte: str) -> bool:
    """Vrai si la phrase contient un signe grave. Des règles, jamais le modèle."""
    q = simplifier(texte)
    return any(s in q for s in GRAVES + DETRESSE) or bool(GRAVES_REGLES.search(q))


def morceaux(q: str) -> tuple[list[str], list[str]]:
    """Morceaux de 2 à 5 lettres de chaque mot, puis mots et paires de mots."""
    lettres = []
    for mot in q.split():
        m = f" {mot} "
        for n in range(2, 6):
            lettres += [m[k : k + n] for k in range(max(1, len(m) - n + 1))]
            if len(m) <= n:
                break
    mots = re.findall(r"\w\w+", q)
    return lettres, mots + [f"{a} {b}" for a, b in zip(mots, mots[1:])]


class TfIdf:
    """TF-IDF écrit avec numpy : Windows bloque parfois le fichier de scikit-learn qui fait ce calcul."""

    def __init__(self, textes: list[str]):
        """Apprend le vocabulaire et la rareté de chaque morceau de mot."""
        listes = [morceaux(t) for t in textes]
        self.blocs = []
        for b in (0, 1):
            vocabulaire = {m: k for k, m in enumerate(sorted({m for l in listes for m in l[b]}))}
            presence = np.zeros(len(vocabulaire))
            for l in listes:
                presence[[vocabulaire[m] for m in set(l[b])]] += 1
            self.blocs.append((vocabulaire, np.log((1 + len(textes)) / (1 + presence)) + 1))

    def __call__(self, texte: str) -> np.ndarray:
        """Transforme une phrase en vecteur de nombres."""
        sortie = []
        for liste, (vocabulaire, rarete) in zip(morceaux(texte), self.blocs):
            v = np.zeros(len(vocabulaire))
            for m in liste:
                if m in vocabulaire:
                    v[vocabulaire[m]] += 1
            v[v > 0] = 1 + np.log(v[v > 0])
            v *= rarete
            sortie.append(v / (np.linalg.norm(v) or 1))
        return np.concatenate(sortie)


@lru_cache(maxsize=1)
def modele():
    """Entraîné une seule fois, au démarrage, sur les phrases d'exemple ci-dessus."""
    x = [simplifier(p) for phrases in EXEMPLES.values() for p in phrases]
    y = [sujet for sujet, phrases in EXEMPLES.items() for _ in phrases]
    traits = TfIdf(x)
    with warnings.catch_warnings():  # les versions récentes de scikit-learn annoncent un futur changement de nom
        warnings.simplefilter("ignore", FutureWarning)
        return traits, LogisticRegression(C=30, max_iter=2000, class_weight="balanced").fit(
            np.array([traits(t) for t in x]), y
        )


def comprendre(texte: str) -> tuple[str | None, float]:
    """Le sujet de la question et la confiance du modèle. None s'il hésite."""
    traits, classifieur = modele()
    p = classifieur.predict_proba([traits(simplifier(texte))])[0]
    i = int(np.argmax(p))
    return (str(classifieur.classes_[i]) if p[i] >= SEUIL else None), round(float(p[i]), 2)


def _valeur(x) -> str:
    """82.4 devient « 82,4 » et 78.0 devient « 78 »."""
    return (f"{x:.1f}" if x != int(x) else f"{x:.0f}").replace(".", ",")


def _mesure(p) -> str:
    """Une mesure expliquée au patient, face à sa zone habituelle."""
    n, v = p["normale"], f"{_valeur(p['valeur'])} {p['unite']}"
    if not n:
        return f"{MESURES[p['type']]} est à {v}. Il me faut 7 jours de mesures pour connaître votre zone habituelle."
    zone = f"entre {_valeur(n['bas'])} et {_valeur(n['haut'])}"
    if p["etat"] == "stable":
        return f"{MESURES[p['type']]} est à {v}, dans votre zone habituelle ({zone})."
    return f"{MESURES[p['type']]} est à {v}. D'habitude, c'est {zone} : c'est plus {'haut' if p['etat'] == 'hausse' else 'bas'} que votre normale."


def _alerte(d) -> str | None:
    """Où en est l'alerte en cours, dit au patient. None s'il n'y en a pas."""
    a = d["alerte"]
    if not a or a["statut"] not in ("ouverte", "validee"):
        return None
    if a["statut"] == "validee":
        return f"Votre médecin vous a répondu : « {a['message']} »"
    return (
        "Votre médecin a vu vos mesures. Il va vous répondre."
        if a.get("vue")
        else "Votre médecin est prévenu, mais il n'a pas encore vu vos mesures. Au moindre malaise, appelez le 190 sans attendre."
    )


def repondre(question: str, dossier: dict) -> dict:
    """dossier = ce que le patient voit de lui-même (mesures, normales, alerte)."""

    def r(sujet, texte, suggestions=(), actions=(), confiance=1.0, urgence=False, **plus):
        """Réponse complète envoyée à l'écran."""
        return dict(
            sujet=sujet,
            reponse=texte,
            suggestions=list(suggestions),
            actions=list(actions),
            confiance=confiance,
            urgence=urgence,
            **plus,
        )

    q = simplifier(question)
    if any(s in q for s in DETRESSE):
        return r(
            "detresse",
            "Je suis vraiment désolé que ce soit si dur. Votre vie compte. Appelez le 190 maintenant, ou une personne de confiance, et ne restez pas seul.",
            actions=["appeler"],
            urgence=True,
        )
    if grave(question):
        return r(
            "urgence",
            "Ces signes peuvent être graves. Appelez le 190 maintenant et ne restez pas seul.",
            actions=["appeler", "signaler"],
            urgence=True,
        )

    sujet, confiance = comprendre(question)
    mesures = {p["type"]: p for p in dossier["parametres"]}
    if sujet is None:
        return r(
            "inconnu",
            "Je ne suis pas sûr de comprendre, et je préfère ne pas deviner. Dites-le autrement, ou transmettez votre question à votre médecin.",
            ["Fais mon bilan du jour", "Pourquoi mon cœur bat plus vite ?", "J'ai oublié un médicament"],
            ["signaler"],
            confiance,
        )
    if sujet in MESURES:
        p = mesures.get(sujet)
        texte = (_mesure(p) + " " if p else "Je n'ai pas encore cette mesure. ") + SAVOIR[sujet]
        hors = p and p["etat"] in ("hausse", "baisse")
        suivi = _alerte(dossier) if hors else None
        return r(
            sujet,
            texte + (f" {suivi}" if suivi else ""),
            ["Fais mon bilan du jour", "Comment bien me mesurer ?"],
            ["signaler"] if hors else [] if p else ["mesurer"],
            confiance,
            mesure=sujet if p else None,
        )
    if sujet == "bilan":
        if not mesures:
            return r(
                sujet,
                "Je n'ai encore aucune mesure. Ajoutez la première, et je commencerai à apprendre vos habitudes.",
                actions=["mesurer"],
                confiance=confiance,
            )
        hors = [p for p in mesures.values() if p["etat"] in ("hausse", "baisse")]
        appris = any(p["normale"] for p in mesures.values())
        texte = (
            "Je n'ai pas encore 7 jours de mesures pour connaître vos habitudes. Voici vos dernières valeurs."
            if not appris
            else f"{len(hors)} mesure{'s sont' if len(hors) > 1 else ' est'} hors de votre zone habituelle. {_alerte(dossier) or ''}".strip()
            if hors
            else "Toutes vos mesures sont dans votre zone habituelle. Continuez comme ça."
        )
        return r(
            sujet,
            texte,
            ["Que puis-je faire ?", "Est-ce que mon médecin a vu ?" if hors else "Comment bien me mesurer ?"],
            ["signaler"] if hors else [],
            confiance,
            bilan=True,
        )
    if sujet == "conseils":
        liste = dossier.get("conseils") or []
        if not liste:
            return r(
                sujet,
                "Ajoutez d'abord une mesure : mes conseils partent de vos propres valeurs.",
                actions=["mesurer"],
                confiance=confiance,
            )
        return r(
            sujet,
            "Voici ce que vous pouvez faire, d'après vos mesures et vos antécédents.",
            [
                "Fais mon bilan du jour",
                "Est-ce que mon médecin a vu ?" if _alerte(dossier) else "Comment bien me mesurer ?",
            ],
            ["signaler"] if _alerte(dossier) else [],
            confiance,
            conseils=liste,
        )
    if sujet == "medecin":
        return r(
            sujet,
            _alerte(dossier)
            or "Vous n'avez aucune alerte en cours. Vous pouvez quand même transmettre un message à votre médecin.",
            ["Fais mon bilan du jour"],
            ["signaler"],
            confiance,
        )
    if sujet == "activite":
        if _alerte(dossier):
            return r(
                sujet,
                "Vos mesures ont changé : évitez les efforts intenses en attendant l'avis de votre médecin.",
                ["Est-ce que mon médecin a vu ?"],
                ["signaler"],
                confiance,
            )
        return r(
            sujet,
            "Marcher un peu chaque jour fait du bien au cœur. Commencez doucement, et arrêtez si vous êtes essoufflé ou si vous avez mal. Pour un sport plus intense, demandez d'abord à votre médecin.",
            ["Pourquoi mon cœur bat plus vite ?"],
            [],
            confiance,
        )
    texte, suggestions, actions = FIXES[sujet]
    return r(sujet, texte, suggestions, actions, confiance)
