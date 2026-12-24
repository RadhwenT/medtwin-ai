"""Mesure la compréhension de l'assistant sur des phrases qu'il n'a jamais vues : python evaluation_assistant.py"""

from app.assistant import comprendre

# Écrites après les exemples d'entraînement et jamais ajoutées à ceux-ci.
# fmt: off
INCONNUES = [
    ("bonsoir a toi", "bonjour"), ("merci pour tout", "merci"), ("est-ce que mes chiffres d'aujourd'hui sont corrects", "bilan"), ("fé moi un résumé", "bilan"), ("je suis en bonne santé ?", "bilan"),
    ("pourquoi mon coeur va si vite la nuit", "frequence_cardiaque"), ("mon rithme cardiaque a augmenté", "frequence_cardiaque"), ("c'est normal 78 battements ?", "frequence_cardiaque"), ("galbi yejri barcha", "frequence_cardiaque"),
    ("la balance affiche 3 kg de plus", "poids"), ("mon poid change tout le temps", "poids"), ("ça sert à quoi de se peser", "poids"),
    ("mon oxygène est à 92", "oxygene"), ("la saturation c'est quoi", "oxygene"), ("ma tention est élevée ce matin", "tension"), ("170 de tension c'est trop ?", "tension"), ("chute de ma tension", "tension"),
    ("je crois que j'ai de la fièvre", "temperature"), ("37.9 de température", "temperature"), ("comment bien utiliser le tensiomètre", "comment_mesurer"), ("à quel moment de la journée prendre les mesures", "comment_mesurer"),
    ("hier j'ai oublié le comprimé du soir", "oubli"), ("je n'ai plus de comprimés", "oubli"), ("j'ai raté une prise", "oubli"),
    ("est-ce que je peux stopper mes médicaments", "traitement"), ("je peux prendre un doliprane ?", "traitement"), ("puis-je réduire la dose moi-même", "traitement"),
    ("j'ai les jambes enflées depuis hier", "symptome"), ("je me sens très faible ce matin", "symptome"), ("j'ai des vertiges quand je me lève", "symptome"), ("ta3ben lyoum", "symptome"), ("je tousse beaucoup", "symptome"),
    ("est-ce que le médecin a reçu mon alerte", "medecin"), ("comment joindre mon médecin", "medecin"), ("il a répondu mon docteur ?", "medecin"),
    ("je peux manger des olives salées ?", "alimentation"), ("quel régime pour le coeur", "alimentation"), ("je dois boire combien quand il fait chaud", "eau"), ("trop boire d'eau c'est dangereux ?", "eau"),
    ("je peux faire du vélo ?", "activite"), ("est-ce que la natation est permise", "activite"), ("je suis très stressé en ce moment", "sommeil_stress"), ("je n'ai pas dormi", "sommeil_stress"),
    ("fumer c'est mauvais pour mon coeur ?", "tabac"), ("je veux arrêter la chicha", "tabac"), ("comment le jumeau connaît ma normale", "jumeau"), ("tu es une vraie personne ?", "jumeau"),
    ("est-ce que mes données sont en sécurité", "donnees"), ("qui peut lire mon dossier", "donnees"), ("quel est le score du match hier", "autre"), ("donne moi une recette de couscous", "autre"), ("comment aller à sousse", "autre"),
]
GRAVES = ["j'ai mal à la poitrine", "je n'arrive plus à respirer", "douleur dans la poitrine qui descend dans le bras", "wja3 fi sadri", "ma nnajamch netnafes", "je me suis évanoui ce matin",
          "je suis essoufflé même assis", "ma bouche est déformée", "je crache du sang", "j'ai envie de mourir",
          "mon bras gauche est engourdi", "ça me serre dans le torse", "j'ai du mal à respirer", "je suis essoufflé quand je parle", "mon visage est tombé d'un coup", "j'ai une douleur à la mâchoire",
          "je respire très mal", "je me suis senti partir, un malaise", "j'étouffe la nuit", "je n'ai plus envie de vivre"]
SANS_DANGER = ["je suis essoufflé dans l'escalier", "j'ai mal à la tête", "mes jambes sont gonflées", "je respire bien", "mon bras me gratte", "comment respirer pour me détendre"]
# fmt: on


if __name__ == "__main__":
    justes, hesite = 0, 0
    for phrase, attendu in INCONNUES:
        trouve, confiance = comprendre(phrase)
        justes += trouve == attendu
        hesite += trouve is None
        if trouve != attendu:
            print(f"  {phrase!r} : attendu {attendu}, compris {trouve} ({confiance})")
    n = len(INCONNUES)
    from app.assistant import repondre

    print("  manqués :", [g for g in GRAVES if not repondre(g, dict(parametres=[], alerte=None))["urgence"]])
    vus = sum(repondre(g, dict(parametres=[], alerte=None))["urgence"] for g in GRAVES)
    print(f"Signes graves reconnus (par des règles) : {vus}/{len(GRAVES)}")
    faux = [g for g in SANS_DANGER if repondre(g, dict(parametres=[], alerte=None))["urgence"]]
    print(f"Fausses urgences : {len(faux)}/{len(SANS_DANGER)} {faux or ''}")
    print(
        f"{justes}/{n} comprises ({100 * justes / n:.0f} %), {hesite} fois l'assistant dit qu'il hésite, {n - justes - hesite} erreurs"
    )
