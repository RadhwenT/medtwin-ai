from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import detection, init_demo, simulateur
from app.main import app, essais_code

MDP = init_demo.MOT_DE_PASSE


@pytest.fixture
def ouvre(tmp_path, monkeypatch):
    monkeypatch.setenv("MEDTWIN_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("MEDTWIN_SIMULATEUR", "1")

    async def sans_horloge():  # les tests donnent eux-mêmes l'heure, et remplacent la base en cours de route
        pass

    monkeypatch.setattr("app.main.battre", sans_horloge)
    init_demo.remplir(date(2026, 12, 8), simulateur.JOURS_AVANT_DERIVE)
    essais_code.clear()
    with TestClient(app):

        def client(nom=None):
            c = TestClient(app)
            if nom:
                assert (
                    c.post("/api/connexion", json=dict(email=f"{nom}@medtwin.test", mot_de_passe=MDP)).status_code
                    == 200
                )
            return c

        yield client


def pid(c, prenom):
    return next(p["id"] for p in c.get("/api/patients").json() if p["prenom"] == prenom)


def derive(m, p, jours=1):
    for _ in range(jours):
        r = m.post(f"/api/demo/patients/{p}/jour", json=dict(scenario="degradation"))
        assert r.status_code == 200, r.text
    return r.json()


def test_parcours_complet(ouvre):
    m, s = ouvre("medecin"), ouvre("salah")
    p = pid(m, "Salah")
    assert m.get(f"/api/patients/{p}").json()["alerte"] is None
    r = derive(m, p)
    assert r == dict(jour="2026-12-17", nouvelle_alerte=True)
    derive(m, p, 4)
    d = m.get(f"/api/patients/{p}").json()
    fc = next(x for x in d["parametres"] if x["type"] == "frequence_cardiaque")
    assert (fc["valeur"], fc["normale"]["bas"], fc["normale"]["haut"], fc["etat"]) == (78, 58, 66, "hausse")
    a = d["alerte"]
    assert a["statut"] == "ouverte" and len(a["details"]["parametres"]) == 3
    assert s.post(f"/api/alertes/{a['id']}/reponse", json=dict(texte="Non, rien de particulier")).status_code == 200
    assert m.get(f"/api/patients/{p}").json()["alerte"]["statut"] == "ouverte"  # une réponse ne ferme jamais l'alerte
    assert (
        m.post(f"/api/alertes/{a['id']}/decision", json=dict(decision="validee", message="Venez demain")).status_code
        == 200
    )
    assert s.get(f"/api/patients/{p}").json()["alerte"]["message"] == "Venez demain"
    assert m.post(f"/api/alertes/{a['id']}/decision", json=dict(decision="rejetee", message="x")).status_code == 409


def test_cloisonnement(ouvre):
    m, m2, s, l = ouvre("medecin"), ouvre("medecin2"), ouvre("salah"), ouvre("leila")
    p = pid(m, "Salah")
    derive(m, p)
    aid = m.get(f"/api/patients/{p}").json()["alerte"]["id"]
    for intrus in (m2, l, ouvre("admin"), ouvre("etudiant")):
        assert intrus.get(f"/api/patients/{p}").status_code == 403
        assert intrus.get(f"/api/patients/{p}/journal").status_code == 403
        assert (
            intrus.post(f"/api/alertes/{aid}/decision", json=dict(decision="validee", message="x")).status_code == 403
        )
        assert intrus.post(f"/api/alertes/{aid}/reponse", json=dict(texte="x")).status_code == 403
    assert l.post(f"/api/patients/{p}/consentement", json=dict(accord=False)).status_code == 403
    assert l.post(f"/api/patients/{p}/mesures", json=[dict(type="poids", valeur=80)]).status_code == 403
    assert m2.post(f"/api/demo/patients/{p}/jour", json=dict(scenario="stable")).status_code == 403
    assert s.post(f"/api/alertes/{aid}/decision", json=dict(decision="rejetee", message="x")).status_code == 403
    assert m.get("/api/patients/9999").status_code == 403
    assert ouvre("admin").get("/api/patients").status_code == 403
    assert ouvre().get(f"/api/patients/{p}").status_code == 401
    assert any(not x["autorise"] for x in m.get(f"/api/patients/{p}/journal").json())  # les refus sont tracés


def test_invitation_et_accord(ouvre):
    m = ouvre("medecin")
    r = m.post("/api/patients", json=dict(prenom="Test", nom="X", age=40)).json()
    p, code = r["id"], r["code"]
    compte = dict(email="test@medtwin.test", mot_de_passe="un-long-secret", code=code)
    t = ouvre()
    assert t.post("/api/activation", json={**compte, "mot_de_passe": "court"}).status_code == 422
    # Une adresse déjà prise ne consomme pas l'invitation.
    assert t.post("/api/activation", json={**compte, "email": "salah@medtwin.test"}).status_code == 409
    assert t.post("/api/activation", json=compte).status_code == 201
    assert ouvre().post("/api/activation", json={**compte, "email": "b@medtwin.test"}).status_code == 400
    mesure = [dict(type="poids", valeur=70)]
    assert t.post(f"/api/patients/{p}/mesures", json=mesure).status_code == 409  # pas d'accord, pas de collecte
    assert m.post(f"/api/demo/patients/{p}/jour", json=dict(scenario="stable")).status_code == 409
    t.post(f"/api/patients/{p}/consentement", json=dict(accord=True))
    assert t.post(f"/api/patients/{p}/mesures", json=mesure).status_code == 201
    assert t.post(f"/api/patients/{p}/mesures", json=[dict(type="poids", valeur=7000)]).status_code == 422


def test_retrait_accord(ouvre):
    m, s = ouvre("medecin"), ouvre("salah")
    p = pid(m, "Salah")
    derive(m, p)
    s.post(f"/api/patients/{p}/consentement", json=dict(accord=False))
    assert m.post(f"/api/demo/patients/{p}/jour", json=dict(scenario="stable")).status_code == 409
    d = m.get(f"/api/patients/{p}")
    assert d.status_code == 200 and d.json()["alerte"]["statut"] == "arretee"


def test_codes_devines_bloques(ouvre):
    c = ouvre()
    codes = [
        c.post("/api/activation", json=dict(email="a@b.test", mot_de_passe="un-long-secret", code="AAAAAA")).status_code
        for _ in range(11)
    ]
    assert codes == [400] * 10 + [429]


def test_blocage_et_deconnexion(ouvre):
    c = ouvre()
    faux = dict(email="medecin@medtwin.test", mot_de_passe="faux")
    assert [c.post("/api/connexion", json=faux).status_code for _ in range(6)] == [401] * 5 + [429]
    s = ouvre("salah")
    jeton = s.cookies["medtwin_session"]
    s.post("/api/deconnexion")
    c.cookies.set("medtwin_session", jeton)
    assert c.get("/api/moi").status_code == 401  # un ancien cookie ne marche plus


def test_admin(ouvre):
    a = ouvre("admin")
    n = dict(nom="Dr N", email="n@medtwin.test", role="medecin", reference="X-1")
    assert a.post("/api/comptes", json={**n, "reference": " "}).status_code == 422  # n° de l'Ordre obligatoire
    cree = a.post("/api/comptes", json=n)
    assert cree.status_code == 201
    i, code = cree.json()["id"], cree.json()["code"]
    assert a.post("/api/comptes", json=n).status_code == 409
    assert ouvre("medecin").post("/api/comptes", json={**n, "email": "z@medtwin.test"}).status_code == 403
    assert a.post("/api/comptes", json={**n, "email": "y@medtwin.test", "role": "admin"}).status_code == 422
    liste = a.get("/api/comptes").json()
    assert all(x["role"] != "patient" and "mdp_hash" not in x for x in liste) and code not in str(liste)
    etat = lambda: next(x["etat"] for x in a.get("/api/comptes").json() if x["id"] == i)
    connecter = lambda mdp: (
        ouvre().post("/api/connexion", json=dict(email="n@medtwin.test", mot_de_passe=mdp)).status_code
    )

    # Pas de mot de passe tant que le médecin n'a pas utilisé son code.
    assert etat() == "invite" and connecter("") == 401
    m = ouvre()
    assert m.post("/api/activation/code", json=dict(code=code)).json() == dict(
        role="medecin", nom="Dr N", email="n@medtwin.test"
    )
    assert m.post("/api/activation", json=dict(code=code, mot_de_passe="un-long-secret")).status_code == 201
    assert m.get("/api/moi").json()["role"] == "medecin" and m.get("/api/patients").json() == [] and etat() == "actif"
    assert ouvre().post("/api/activation/code", json=dict(code=code)).status_code == 400  # une seule utilisation

    # Mot de passe oublié : le nouveau code remplace l'ancien, puis ferme les sessions ouvertes.
    premier = a.post(f"/api/comptes/{i}/code").json()["code"]
    second = a.post(f"/api/comptes/{i}/code").json()["code"]
    assert ouvre().post("/api/activation/code", json=dict(code=premier)).status_code == 400
    assert connecter("un-long-secret") == 200
    assert ouvre().post("/api/activation", json=dict(code=second, mot_de_passe="un-autre-secret")).status_code == 201
    assert (
        m.get("/api/moi").status_code == 401
        and connecter("un-long-secret") == 401
        and connecter("un-autre-secret") == 200
    )

    # Désactiver coupe la session en cours, le mot de passe et les codes. Réactiver rend l'accès.
    m.post("/api/connexion", json=dict(email="n@medtwin.test", mot_de_passe="un-autre-secret"))
    dernier = a.post(f"/api/comptes/{i}/code").json()["code"]
    assert a.post(f"/api/comptes/{i}/etat", json=dict(actif=False)).json()["etat"] == "desactive"
    assert (
        m.get("/api/patients").status_code == 401 and connecter("un-autre-secret") == 403 and connecter("faux") == 401
    )
    assert ouvre().post("/api/activation/code", json=dict(code=dernier)).status_code == 400
    assert a.post(f"/api/comptes/{i}/code").status_code == 409
    a.post(f"/api/comptes/{i}/etat", json=dict(actif=True))
    assert connecter("un-autre-secret") == 200

    # L'administrateur ne touche ni à son propre compte ni à ceux des patients.
    for autre in (a.get("/api/moi").json()["id"], ouvre("salah").get("/api/moi").json()["id"]):
        assert a.post(f"/api/comptes/{autre}/etat", json=dict(actif=False)).status_code == 404
        assert a.post(f"/api/comptes/{autre}/code").status_code == 404
    assert ouvre("etudiant").get("/api/comptes").status_code == 403


def test_ancienne_base_mise_a_jour(tmp_path, monkeypatch):
    from app.db import creer_tables, ouvrir

    monkeypatch.setenv("MEDTWIN_DB", str(tmp_path / "vieille.db"))
    db = ouvrir()
    db.execute(
        "CREATE TABLE utilisateurs(id INTEGER PRIMARY KEY, email TEXT, mdp_hash TEXT, role TEXT, nom TEXT, echecs INTEGER, bloque_jusqua REAL)"
    )
    db.execute("INSERT INTO utilisateurs VALUES(1,'a@b.c','h','medecin','Dr A',0,0)")
    creer_tables()
    creer_tables()
    assert db.execute("SELECT etat FROM utilisateurs").fetchone()["etat"] == "actif"


def test_demo_telle_que_presentee(ouvre, monkeypatch):
    monkeypatch.delenv("MEDTWIN_SIMULATEUR")
    init_demo.remplir()
    m, s = ouvre("medecin"), ouvre("salah")
    p = pid(m, "Salah")
    aujourdhui = date.today()
    d = m.get(f"/api/patients/{p}").json()
    assert (
        d["alerte"] is None and d["parametres"][0]["points"][-1]["jour"] == (aujourdhui - timedelta(days=1)).isoformat()
    )
    assert d["consentement_date"][:10] <= d["parametres"][0]["points"][0]["jour"]  # accord avant la première mesure
    saisie = [dict(type=t, valeur=v[-1]) for t, v in simulateur.SALAH.items()]
    assert s.post(f"/api/patients/{p}/mesures", json=saisie).json()["nouvelle_alerte"]  # l'alerte naît en direct
    d = m.get(f"/api/patients/{p}").json()
    fc = next(x for x in d["parametres"] if x["type"] == "frequence_cardiaque")
    assert [x["jour"] for x in fc["points"]] == [(aujourdhui - timedelta(days=13 - i)).isoformat() for i in range(14)]
    assert fc["valeur"] == 78 and fc["source"] == "saisie du patient" and len(d["alerte"]["details"]["parametres"]) == 3
    assert d["alerte"]["niveau"] == "alerte" and "confirmé par le modèle" in d["alerte"]["details"]["raisons"]
    assert m.post(f"/api/demo/patients/{p}/jour", json=dict(scenario="stable")).status_code == 404  # simulateur coupé
    # Une patiente stable saisit une valeur dangereuse : alerte urgente immédiate.
    l = ouvre("leila")
    assert l.post(f"/api/patients/{pid(m, 'Leïla')}/mesures", json=[dict(type="oxygene", valeur=88)]).json()[
        "nouvelle_alerte"
    ]


def test_nouveau_patient_commence_aujourdhui(ouvre):
    m = ouvre("medecin")
    r = m.post("/api/patients", json=dict(prenom="Neuf", nom="N", age=30)).json()
    t = ouvre()
    t.post("/api/activation", json=dict(email="neuf@medtwin.test", mot_de_passe="un-long-secret", code=r["code"]))
    t.post(f"/api/patients/{r['id']}/consentement", json=dict(accord=True))
    assert (
        m.post(f"/api/demo/patients/{r['id']}/jour", json=dict(scenario="stable")).json()["jour"]
        == date.today().isoformat()
    )


def test_patients_stables_sans_alerte(ouvre):
    m = ouvre("medecin")
    for prenom in ("Leïla", "Karim"):
        d = m.get(f"/api/patients/{pid(m, prenom)}").json()
        assert d["alerte"] is None and all(p["etat"] == "stable" for p in d["parametres"]), (
            prenom,
            [(p["nom"], p["valeur"], p["normale"]) for p in d["parametres"]],
        )


def test_mesure_prise_par_le_medecin(ouvre):
    m, m2, s = ouvre("medecin"), ouvre("medecin2"), ouvre("salah")
    p = pid(m, "Salah")
    tension = [dict(type="tension", valeur=136)]
    assert m.post(f"/api/patients/{p}/mesures", json=tension).status_code == 201
    x = next(x for x in s.get(f"/api/patients/{p}").json()["parametres"] if x["type"] == "tension")
    assert (x["valeur"], x["source"]) == (136, "saisie du médecin")
    assert "ajout de mesures" in [j["action"] for j in s.get(f"/api/patients/{p}/journal").json()]  # le patient le voit
    assert m2.post(f"/api/patients/{p}/mesures", json=tension).status_code == 403
    s.post(f"/api/patients/{p}/consentement", json=dict(accord=False))
    assert m.post(f"/api/patients/{p}/mesures", json=tension).status_code == 409


def test_journee_incomplete(ouvre, monkeypatch):
    init_demo.remplir(jours_salah=13)
    m, s = ouvre("medecin"), ouvre("salah")
    p = pid(m, "Salah")
    hier, aujourdhui = (date.today() - timedelta(days=1)).isoformat(), date.today().isoformat()

    def details():
        return {x["type"]: x for x in m.get(f"/api/patients/{p}").json()["alerte"]["details"]["parametres"]}

    m.post(f"/api/patients/{p}/mesures", json=[dict(type="tension", valeur=136)])
    assert details()["frequence_cardiaque"]["jour"] == hier  # le cœur n'a pas été remesuré
    s.post(f"/api/patients/{p}/mesures", json=[dict(type="frequence_cardiaque", valeur=78)])
    d = details()
    assert set(d) == {"frequence_cardiaque", "poids", "oxygene"}  # les autres écarts ne disparaissent pas
    assert (d["frequence_cardiaque"]["jour"], d["poids"]["jour"]) == (aujourdhui, hier)
    assert d["frequence_cardiaque"]["depuis"] == (date.today() - timedelta(days=4)).isoformat()


def test_role_du_modele():
    jours = [f"2026-01-{i:02d}" for i in range(1, 11)]
    base = dict(frequence_cardiaque=62, poids=82.5, oxygene=97, tension=132, temperature=36.6)

    def niveaux(**derniers):  # remplace les dernières valeurs d'un patient parfaitement stable
        series = {t: dict(zip(jours, [v] * 10)) for t, v in base.items()}
        for t, vals in derniers.items():
            series[t].update(zip(jours[-len(vals) :], vals))
        return [j["niveau"] for j in detection.analyser(series)["jours"]]

    assert set(niveaux()) == {"normal"}
    assert niveaux(frequence_cardiaque=[90])[-1] == "normal"  # un seul jour isolé : on attend
    assert niveaux(frequence_cardiaque=[80, 82])[-1] == "alerte"  # très net et durable : sans attendre le modèle
    assert niveaux(frequence_cardiaque=[70], poids=[83.6])[-1] == "alerte"  # ensemble inhabituel, confirmé
    assert niveaux(oxygene=[88])[-1] == "urgent"  # sécurité : jamais de confirmation


def test_formation_et_assistant(ouvre):
    e, s = ouvre("etudiant"), ouvre("salah")
    i = e.post("/api/formation/patients").json()["id"]
    debut = e.post(f"/api/formation/patients/{i}", json=dict(jour=3))
    assert (
        debut.json()["bilan"] is None and "Rétention" not in debut.text and "retention" not in debut.text
    )  # la cause reste cachée
    assert s.post("/api/formation/patients").status_code == 403
    assert s.post("/api/assistant", json=dict(texte="J'ai mal à la poitrine")).json()["urgence"]
    assert "médecin" in s.post("/api/assistant", json=dict(texte="Puis-je arrêter mon médicament ?")).json()["reponse"]


def test_simulation_formation():
    from app.formation import BENINES, CAUSES, DUREE, simuler

    for cause, c in CAUSES.items():
        alertes = 0
        for g in range(25):
            n = 1 + g % 3
            fin = lambda *d: simuler(g, cause, n, DUREE, list(d))
            rien = fin()
            assert rien["bilan"]["reussi"] == (cause in BENINES)
            j = 2 if cause == "urgence" else 3
            bien = fin((j, "examiner"), (j, c["bonne"]))
            assert bien["bilan"]["reussi"] and not bien["grave"], (cause, g)
            assert not fin((3, "traiter" if c["bonne"] != "traiter" else "boire"))["bilan"]["reussi"]
            tout = [
                (2, a) for a in ("alleger", "traiter", "boire", "infection", "secours")
            ]  # tout cocher ne marche pas
            assert not fin(*(tout if c["bonne"] != "alleger" else tout[::-1]))["bilan"]["reussi"]
            alertes += rien["bilan"]["jour_ia"] is not None
            if cause == "urgence":
                assert rien["grave"] and rien["jour"] < DUREE
        assert alertes >= 23, (cause, alertes)  # le moteur de MedTwin repère aussi ces patients


def test_formation_sans_fin(ouvre):
    from app.formation import choisir, maitrise
    from app.db import ouvrir

    db = ouvrir()
    db.execute("DELETE FROM formation")  # aucun entraînement au départ
    db.close()
    assert ouvre("medecin").get("/api/formation/progression").status_code == 403
    m = ouvre("etudiant")
    vus = set()
    for _ in range(12):
        i = m.post("/api/formation/patients").json()["id"]
        assert m.post("/api/formation/patients").json()["id"] == i  # on ne saute pas un patient
        debut = m.post(f"/api/formation/patients/{i}", json=dict(jour=0)).json()
        vus.add((debut["nom"], str(debut["mesures"])))
        assert m.post(f"/api/formation/patients/{i}", json=dict(jour=10)).json()["fini"]
    assert len(vus) == 12  # douze patients différents
    p = m.get("/api/formation/progression").json()
    assert p["suivis"] == 12
    m.post(f"/api/formation/patients/{i}", json=dict(jour=10, decisions=[dict(jour=3, action="traiter")]))
    assert m.get("/api/formation/progression").json() == p  # rejouer ne compte pas

    auj = datetime.now(timezone.utc)
    il_y_a = lambda n: (auj - timedelta(days=n)).isoformat()
    bon, vieux = maitrise([(il_y_a(1), True)] * 3, auj), maitrise([(il_y_a(90), True)] * 3, auj)
    assert bon > 0.8 and vieux < bon - 0.3 and maitrise([(il_y_a(1), False)], auj) < 0.3
    passe = [
        dict(cause=c, fini=il_y_a(1), reussi=c != "infection")
        for c in ("retention", "oubli", "deshydratation", "infection", "surdosage", "stress", "capteur", "urgence")
        for _ in range(3)
    ]
    tires = [choisir(passe, auj)[0] for _ in range(200)]
    assert tires.count("infection") > 80  # le point faible revient le plus souvent


def test_temps_reel(ouvre):
    m, s = ouvre("medecin"), ouvre("salah")
    p = pid(m, "Salah")
    with TestClient(app) as c:
        c.cookies.update(s.cookies)
        with c.websocket_connect(
            "/api/ws", headers={"cookie": f"medtwin_session={s.cookies['medtwin_session']}"}
        ) as ws:
            derive(m, p)
            assert ws.receive_json() == dict(evenement="alerte", patient_id=p)


def test_seuil_de_securite_des_le_premier_jour(ouvre):
    m = ouvre("medecin")
    r = m.post("/api/patients", json=dict(prenom="U", nom="V", age=50)).json()
    t = ouvre()
    t.post("/api/activation", json=dict(email="u@medtwin.test", mot_de_passe="un-long-secret", code=r["code"]))
    t.post(f"/api/patients/{r['id']}/consentement", json=dict(accord=True))
    assert t.post(f"/api/patients/{r['id']}/mesures", json=[dict(type="oxygene", valeur=85)]).json()["nouvelle_alerte"]
    assert m.get(f"/api/patients/{r['id']}").json()["alerte"]["niveau"] == "urgent"


# ---------- Notifications ----------
def heure(h, m=0, jours=0):
    d = date.today() + timedelta(days=jours)
    return datetime(d.year, d.month, d.day, h, m).timestamp()


class Boite:
    """La base de démo, avec un médecin ni de garde, ni devant son ordinateur. Le temps est donné par le test."""

    def __init__(self):
        from app import notifications
        from app.db import ouvrir

        init_demo.remplir()
        notifications.presents.clear()
        self.n, self.db = notifications, ouvrir()
        self.db.execute("UPDATE utilisateurs SET garde=0")

    def patient(self, prenom):
        return self.db.execute("SELECT * FROM patients WHERE prenom=?", (prenom,)).fetchone()

    def alerte(self, prenom, t, niveau="alerte", aid=1):
        x = [dict(type="oxygene", valeur=88.0, unite="%")]
        self.n.alerte(self.db, self.patient(prenom), dict(id=aid, niveau=niveau, reponse=None), dict(parametres=x), t)

    def telephone(self, uid, t, recu=True):
        """Une seconde passe, puis le téléphone demande ce qu'il doit faire sonner."""
        self.n.tourner(self.db, t)
        r = self.n.pour_telephone(self.db, uid, t)
        if recu:
            self.n.confirmer(self.db, uid, [i for x in r["notifications"] for i in x["ids"]], r["retirer"], t)
        return [x["titre"] for x in r["notifications"]]


@pytest.fixture
def boite(ouvre):
    b = Boite()
    yield b
    b.db.close()


def test_notification_importante_attend_le_matin(boite):
    b, p = boite, boite.patient("Leïla")
    m = p["medecin_id"]
    b.alerte("Leïla", heure(23))
    assert b.telephone(m, heure(23)) == [] and b.telephone(m, heure(6, 59, 1)) == []
    assert b.telephone(m, heure(7, 0, 1)) == ["Leïla Mansour s'éloigne de sa normale"]
    assert b.telephone(m, heure(7, 1, 1)) == []  # une seule fois
    b.alerte("Leïla", heure(8, 0, 1))
    assert b.telephone(m, heure(8, 0, 1)) == []  # le même événement ne se répète pas
    assert b.telephone(m, heure(9, 5, 1)) != []  # mais il est relancé s'il n'est pas vu
    # En pleine journée, elle part tout de suite.
    b.alerte("Karim", heure(14, 0, 1), aid=2)
    assert "Karim Tounsi s'éloigne de sa normale" in b.telephone(m, heure(14, 0, 1))


def test_urgence_reveille_insiste_et_protege_le_patient(boite):
    b, p, t = boite, boite.patient("Leïla"), heure(3)
    m, l = p["medecin_id"], p["utilisateur_id"]
    b.alerte("Leïla", t, "urgent")
    assert b.telephone(m, t) == ["Urgent : Leïla Mansour"]
    assert (
        b.telephone(m, t + 60) == []
        and b.telephone(m, t + 121) == ["Urgent : Leïla Mansour"]
        and b.telephone(m, t + 241) == ["Urgent : Leïla Mansour"]
    )
    assert "Votre médecin n'a pas encore vu votre mesure" not in b.telephone(l, t + 290)
    assert "Votre médecin n'a pas encore vu votre mesure" in b.telephone(l, t + 301)
    assert b.telephone(m, t + 700) == ["Urgent : Leïla Mansour"]  # elle continue de sonner
    b.n.vues(b.db, m, p["id"], t=t + 710)
    assert b.telephone(m, t + 2000) == []  # vue : plus de relance
    assert "Votre médecin regarde vos mesures" in b.telephone(l, t + 711)  # et la patiente le sait


def test_delais_reduits_pour_la_demo(boite, monkeypatch):
    b, p, t = boite, boite.patient("Leïla"), heure(12)
    monkeypatch.setenv("MEDTWIN_DEMO", "1")
    b.alerte("Leïla", t, "urgent")
    b.telephone(p["medecin_id"], t)
    assert b.telephone(p["medecin_id"], t + 13) == ["Urgent : Leïla Mansour"]
    assert "Votre médecin n'a pas encore vu votre mesure" in b.telephone(p["utilisateur_id"], t + 31)


def test_devant_l_ordinateur_le_telephone_attend(boite):
    b, p, t = boite, boite.patient("Leïla"), heure(10)
    m = p["medecin_id"]
    b.n.presents[m] = t
    b.alerte("Leïla", t)
    assert b.telephone(m, t + 5) == []
    assert b.telephone(m, t + 21) != []  # il n'a pas regardé : le téléphone sonne
    b.alerte("Karim", t, aid=2)
    b.n.vues(b.db, m, boite.patient("Karim")["id"], t=t + 3)
    assert not any("Karim" in x for x in b.telephone(m, t + 40))  # vu à l'écran : silence
    # Vue sur l'ordinateur, la notification disparaît du téléphone.
    b.n.vues(b.db, m, p["id"], t=t + 45)
    retirer = b.n.pour_telephone(b.db, m, t + 46)["retirer"]
    assert len(retirer) == 1
    # Une urgence n'attend jamais, même s'il est devant l'écran.
    b.n.presents[m] = t + 50
    b.alerte("Leïla", t + 50, "urgent")
    assert b.telephone(m, t + 50) == ["Urgent : Leïla Mansour"]


def test_matin_un_seul_resume(boite):
    b, m = boite, boite.patient("Leïla")["medecin_id"]
    for i, nom in enumerate(("Salah", "Leïla", "Karim")):
        b.alerte(nom, heure(22, i), aid=i + 1)
    b.alerte("Leïla", heure(22, 30), "urgent", aid=9)
    assert b.telephone(m, heure(22, 30)) == ["Urgent : Leïla Mansour"]
    b.n.vues(b.db, m, boite.patient("Leïla")["id"], t=heure(22, 31))
    b.n.reponse(b.db, b.patient("Salah"), 1, "Je suis essoufflé la nuit", heure(22, 40))
    assert b.telephone(m, heure(7, 0, 1)) == ["3 nouvelles, 2 dossiers"]


def test_rappel_a_l_heure_du_patient(boite):
    b, s = boite, boite.patient("Salah")
    uid = s["utilisateur_id"]
    rappel = lambda t: (b.n.rappels(b.db, t), b.telephone(uid, t))[1]
    assert b.n.heure_habituelle(b.db, s["id"]) == 8 * 60
    assert rappel(heure(8, 30)) == []
    assert rappel(heure(9, 1)) == ["Bonjour Salah, et vos mesures du jour ?"]
    assert rappel(heure(15)) == []  # un seul par jour
    assert not any("Leïla" in x for x in b.telephone(b.patient("Leïla")["utilisateur_id"], heure(15)))  # déjà mesurée
    # Trois jours de silence : le médecin le sait, une seule fois.
    b.n.rappels(b.db, heure(10, 0, 2))
    assert "Salah Bouzid ne se mesure plus" in b.telephone(s["medecin_id"], heure(10, 0, 2))
    b.n.rappels(b.db, heure(10, 0, 3))
    assert "Salah Bouzid ne se mesure plus" not in b.telephone(s["medecin_id"], heure(10, 0, 3))
    # Sans accord, plus aucun message.
    b.db.execute("UPDATE patients SET consentement=0 WHERE id=?", (s["id"],))
    b.n.annuler(b.db, s["id"])
    b.n.rappels(b.db, heure(10, 0, 5))
    assert b.telephone(uid, heure(10, 0, 5)) == []


def test_notifications_de_bout_en_bout(ouvre):
    init_demo.remplir()
    m, s, autre = ouvre("medecin"), ouvre("salah"), ouvre("medecin2")
    p = pid(m, "Salah")
    tel = lambda c, **k: c.post("/api/notifications/telephone", json=k).json()
    s.post(f"/api/patients/{p}/mesures", json=[dict(type=t, valeur=v[-1]) for t, v in simulateur.SALAH.items()])
    recu = tel(m)["notifications"]
    assert [x["titre"] for x in recu] == ["Salah Bouzid s'éloigne de sa normale"] and recu[0]["lien"] == f"patient={p}"
    assert "Salah" not in recu[0]["public"] and "bpm" not in recu[0]["public"]  # écran verrouillé : rien de personnel
    assert [x["titre"] for x in tel(s)["notifications"]] == ["MedTwin a une question pour vous"]
    assert autre.get("/api/notifications").json()["liste"] == []
    a = s.get(f"/api/patients/{p}").json()["alerte"]
    assert a["prevenu"] and not a["vue"]
    assert m.post("/api/notifications/vues", json=dict(patient_id=p)).json()["vues"] == 1
    assert s.get(f"/api/patients/{p}").json()["alerte"]["vue"]  # le patient sait que son médecin a vu
    s.post(f"/api/alertes/{a['id']}/reponse", json=dict(texte="Je suis essoufflé la nuit"))
    assert tel(m)["notifications"][0]["corps"] == "« Je suis essoufflé la nuit »"
    m.post(f"/api/alertes/{a['id']}/decision", json=dict(decision="validee", message="Venez demain"))
    assert all(x["vue"] for x in m.get("/api/notifications").json()["liste"])
    assert "Venez demain" in [x["corps"] for x in tel(s)["notifications"]]
    # Le médecin saisit lui-même une valeur grave : inutile de le faire sonner.
    m.post(f"/api/patients/{pid(m, 'Leïla')}/mesures", json=[dict(type="oxygene", valeur=88)])
    assert all(x["vue"] for x in m.get("/api/notifications").json()["liste"])
    assert ouvre().post("/api/notifications/telephone", json={}).status_code == 401
    assert s.post("/api/notifications/garde", json=dict(active=True)).status_code == 403


def test_assistant(ouvre):
    from evaluation_assistant import GRAVES, INCONNUES, SANS_DANGER
    from app.assistant import comprendre

    init_demo.remplir()
    s, m = ouvre("salah"), ouvre("medecin")
    dire = lambda x: s.post("/api/assistant", json=dict(texte=x)).json()
    assert all(dire(g)["urgence"] and "190" in dire(g)["reponse"] for g in GRAVES)
    assert not any(dire(g)["urgence"] for g in SANS_DANGER)
    assert sum(comprendre(p)[0] == sujet for p, sujet in INCONNUES) / len(INCONNUES) >= 0.85
    # Il répond avec les mesures du patient, avant et après l'alerte.
    assert "65 bpm, dans votre zone" in dire("pourquoi mon cœur bat plus vite")["reponse"]
    p = pid(m, "Salah")
    s.post(f"/api/patients/{p}/mesures", json=[dict(type=t, valeur=v[-1]) for t, v in simulateur.SALAH.items()])
    r = dire("pourquoi mon cœur bat plus vite")
    assert (
        "78 bpm" in r["reponse"]
        and "plus haut" in r["reponse"]
        and "signaler" in r["actions"]
        and r["mesure"] == "frequence_cardiaque"
    )
    assert "3 mesures sont hors" in dire("fais mon bilan du jour")["reponse"]
    assert "pas encore vu" in dire("est-ce que mon médecin a vu ?")["reponse"]
    m.post("/api/notifications/vues", json=dict(patient_id=p))
    assert "a vu vos mesures" in dire("est-ce que mon médecin a vu ?")["reponse"]
    assert dire("zblrk qpfw")["sujet"] == "inconnu"  # il ne devine pas
    # Poser une question ne prévient personne. Transmettre, si.
    titres = lambda: [(x["titre"], x["priorite"]) for x in m.get("/api/notifications").json()["liste"]]
    assert not any("écrit" in t for t, _ in titres())
    assert s.post("/api/signalements", json=dict(texte="Mes jambes sont gonflées")).status_code == 201
    assert ("Salah Bouzid vous écrit", "important") in titres()
    s.post("/api/signalements", json=dict(texte="J'ai mal à la poitrine"))
    assert ("Urgent : Salah Bouzid vous écrit", "urgent") in titres()
    assert [x["texte"] for x in m.get(f"/api/patients/{p}").json()["signalements"]] == [
        "J'ai mal à la poitrine",
        "Mes jambes sont gonflées",
    ]
    assert next(x["attend"] for x in m.get("/api/patients").json() if x["prenom"] == "Salah")  # lu, mais sans réponse
    # Le médecin répond, même sans alerte. Un autre médecin ne peut pas.
    sid = m.get(f"/api/patients/{p}").json()["signalements"][1]["id"]
    assert ouvre("medecin2").post(f"/api/signalements/{sid}/reponse", json=dict(texte="x")).status_code == 403
    assert (
        m.post(f"/api/signalements/{sid}/reponse", json=dict(texte="Surélevez-les, je vous vois demain.")).status_code
        == 200
    )
    assert m.post(f"/api/signalements/{sid}/reponse", json=dict(texte="encore")).status_code == 409
    recu = s.get("/api/notifications").json()["liste"]
    assert any(x["titre"] == "Votre médecin vous répond" and "demain" in x["corps"] and not x["prevue"] for x in recu)
    assert s.get(f"/api/patients/{p}").json()["signalements"][1]["reponse"].startswith("Surélevez")
    a = m.get(f"/api/patients/{p}").json()["alerte"]
    m.post(f"/api/alertes/{a['id']}/decision", json=dict(decision="validee", message="Venez ce matin"))
    assert not next(
        x["attend"] for x in m.get("/api/patients").json() if x["prenom"] == "Salah"
    )  # valider répond aussi aux messages
    assert (
        m.post("/api/assistant", json=dict(texte="x")).status_code == 403
        and m.post("/api/signalements", json=dict(texte="x")).status_code == 403
    )
    s.post(f"/api/patients/{p}/consentement", json=dict(accord=False))
    assert s.post("/api/signalements", json=dict(texte="x")).status_code == 409  # sans accord, rien n'est transmis


def test_conseils_adaptes_au_patient():
    from app.conseils import MEDICAMENTS, conseiller

    def p(type_, etat="stable", points=()):
        n = dict(mediane=82.0, dispersion=0.2, bas=81.5, haut=82.5)
        return dict(
            type=type_, etat=etat, normale=n, points=[dict(jour=str(i), valeur=v) for i, v in enumerate(points)]
        )

    def alerte(reponse=None, **sens):
        return dict(
            statut="ouverte", reponse=reponse, details=dict(parametres=[dict(type=t, sens=s) for t, s in sens.items()])
        )

    textes = lambda *a: " ".join(c["texte"] for c in conseiller(*a))
    tous = [p("poids"), p("frequence_cardiaque")]
    # Le même cœur rapide ne donne pas les mêmes conseils selon ce qui l'accompagne.
    eau = textes(tous, "", alerte(poids="hausse", frequence_cardiaque="hausse"))
    sec = textes(tous, "", alerte(poids="baisse", frequence_cardiaque="hausse"))
    assert "moins salé" in eau and "Ne vous forcez pas à boire" in eau
    assert "Buvez un peu" in sec and "moins salé" not in sec
    # Sa réponse passe en premier, et la règle sur les médicaments est toujours là.
    oubli = conseiller(
        tous, "", alerte("J'ai oublié un médicament", tension="hausse", poids="hausse", oxygene="baisse")
    )
    assert "double dose" in oubli[0]["texte"] and oubli[-1]["texte"] == MEDICAMENTS and len(oubli) == 4
    # Sans alerte : ses antécédents, et une mesure qui approche du bord de sa zone.
    assert "pieds" in textes(tous, "Diabète de type 2.", None) and "pieds" not in textes(tous, "Pas de diabète.", None)
    assert "approche du haut" in textes([p("poids", points=[82.0] * 8 + [82.4, 82.4])], "", None)
    assert "approche" not in textes([p("poids", points=[82.0] * 9 + [82.4])], "", None)  # un seul jour ne suffit pas
    assert conseiller([], "", None) == []


def test_conseils_dans_le_dossier_et_dans_l_assistant(ouvre):
    init_demo.remplir()
    s = ouvre("salah")
    p = s.get("/api/moi").json()["patient_id"]
    assert "salé" in s.get(f"/api/patients/{p}").json()["conseils"][0]["texte"]  # hypertension
    r = s.post("/api/assistant", json=dict(texte="que dois-je faire ?")).json()
    assert r["sujet"] == "conseils" and r["conseils"] == s.get(f"/api/patients/{p}").json()["conseils"]


def test_rapport_pdf_du_patient(ouvre):
    init_demo.remplir()
    s, m = ouvre("salah"), ouvre("medecin")
    p = s.get("/api/moi").json()["patient_id"]
    r = s.get(f"/api/patients/{p}/rapport")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert "attachment" in r.headers["content-disposition"] and r.content.startswith(b"%PDF-1.4")
    assert any(l["action"] == "rapport téléchargé" for l in s.get(f"/api/patients/{p}/journal").json())
    # Ce document appartient au patient : ni son médecin, ni un autre patient ne le téléchargent d'ici.
    assert m.get(f"/api/patients/{p}/rapport").status_code == 403
    assert ouvre("leila").get(f"/api/patients/{p}/rapport").status_code == 403
    # Même s'il retire son accord, ses données restent les siennes.
    s.post(f"/api/patients/{p}/consentement", json=dict(accord=False))
    assert s.get(f"/api/patients/{p}/rapport").status_code == 200


def test_rapport_coupe_les_textes_et_les_pages():
    from app import rapport

    assert all(rapport.largeur(l, 10) <= 100 for l in rapport.couper("un deux " * 30 + "x" * 80, 10, 100))
    d = dict(prenom="Zoé", nom="O(ui)\\", age=50, antecedents="Hypertension. " * 60, parametres=[], signalements=[])
    a = dict(jour="2026-12-01", niveau="urgent", statut="validee", reponse="« œuf »", message="Venez demain. " * 20)
    a["parametres"] = [dict(type="poids", sens="hausse")]
    contenu = rapport.creer(d, "Dr Démo", [a] * 12)
    assert contenu.count(b"/Type /Page ") >= 3


def test_changement_de_medecin(ouvre):
    init_demo.remplir()
    s, m, n = ouvre("salah"), ouvre("medecin"), ouvre("medecin2")
    p = s.get("/api/moi").json()["patient_id"]
    s.post(f"/api/patients/{p}/mesures", json=[dict(type="oxygene", valeur=88)])  # une alerte en cours
    chemin = f"/api/patients/{p}/transfert"
    # Seul le patient peut lancer le changement, et rien ne bouge tant que le code n'est pas utilisé.
    assert m.post(chemin).status_code == 403 and n.post(chemin).status_code == 403
    assert s.get(chemin).json() == dict(medecin="Dr Démo", expire=None)
    vieux, code = s.post(chemin).json()["code"], s.post(chemin).json()["code"]
    assert m.get(f"/api/patients/{p}").status_code == 200 and n.get(f"/api/patients/{p}").status_code == 403
    essai = lambda c, x: c.post("/api/transferts", json=dict(code=x)).status_code
    assert essai(n, vieux) == 400  # un seul code valable à la fois
    assert essai(m, code) == 409 and essai(s, code) == 403
    r = n.post("/api/transferts", json=dict(code=code.lower()))
    assert r.status_code == 200 and r.json()["prenom"] == "Salah"
    # Le nouveau médecin a tout le dossier et l'alerte en cours. L'ancien n'a plus rien.
    assert n.get(f"/api/patients/{p}").json()["alerte"]["statut"] == "ouverte"
    assert any(x["type"] == "alerte" for x in n.get("/api/notifications").json()["liste"])
    assert m.get(f"/api/patients/{p}").status_code == 403
    assert p not in [x["id"] for x in m.get("/api/patients").json()]
    assert [x["type"] for x in m.get("/api/notifications").json()["liste"]] == ["changement"]
    assert s.get(chemin).json() == dict(medecin="Dr Autre", expire=None)
    assert essai(m, code) == 400  # déjà utilisé
    # Annulé par le patient, ou accord retiré : le code ne marche plus.
    code = s.post(chemin).json()["code"]
    s.post(chemin + "/annuler")
    assert essai(m, code) == 400
    code = s.post(chemin).json()["code"]
    s.post(f"/api/patients/{p}/consentement", json=dict(accord=False))
    assert essai(m, code) == 400 and s.post(chemin).status_code == 409


def test_code_de_changement_expire(ouvre):
    from app.db import ouvrir

    init_demo.remplir()
    s, n = ouvre("salah"), ouvre("medecin2")
    p = s.get("/api/moi").json()["patient_id"]
    code = s.post(f"/api/patients/{p}/transfert").json()["code"]
    db = ouvrir()
    db.execute("UPDATE transferts SET expire=0")
    db.close()
    assert n.post("/api/transferts", json=dict(code=code)).status_code == 400
