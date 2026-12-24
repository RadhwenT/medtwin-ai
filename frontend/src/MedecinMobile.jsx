import { useEffect, useState } from 'react'
import { api, useDonnees, useLien, useTempsReel, useVisible } from './api'
import { Garde } from './Cloche'
import CoeurJumeau from './CoeurJumeau'
import Icone from './Icones'
import Logo from './Logo'
import { Decision, Messages } from './Medecin'
import MiniCourbe from './MiniCourbe'
import { ReprendrePatient } from './Transfert'
import { depuis, duree, heureOuJour, MEDECIN, trouve } from './textes'

/** Le médecin loin de son poste : ce qui l'attend, l'essentiel du dossier, et sa décision. */
export default function MedecinMobile({ moi, quitter }) {
  const [id, setId] = useState(null),
    [cherche, setCherche] = useState('')
  const liste = useDonnees('/patients'),
    notifs = useDonnees('/notifications'),
    dossier = useDonnees(id ? `/patients/${id}` : null)
  useTempsReel(e => {
    if (e.evenement === 'depart' && e.patient_id === id) setId(null) // ce patient a changé de médecin
    liste.recharger()
    notifs.recharger()
    dossier.recharger()
  })
  useLien(l => l.has('patient') && setId(Number(l.get('patient'))))
  const d = dossier.donnees,
    visible = useVisible()
  useEffect(() => {
    // ouvrir le dossier, c'est avoir vu : le téléphone et le patient le savent
    if (d && visible)
      api('/notifications/vues', { patient_id: d.id }).then(
        r => r.vues && notifs.recharger(),
        () => {},
      )
  }, [d, visible])
  if (id) {
    const coeur = d?.parametres.find(p => p.type === 'frequence_cardiaque'),
      ecart = d?.alerte?.statut === 'ouverte'
    return (
      <div className="mobile patientApp medecinApp">
        <div className="defile" key={id}>
          <header className="heros">
            <button className="retour" onClick={() => setId(null)}>
              <Icone nom="retour" taille={20} />
              Mes patients
            </button>
            {d ? (
              <div className="etatDuJour">
                <div>
                  <h1>
                    {d.prenom} {d.nom}
                  </h1>
                  <p>
                    {d.age} ans. {d.antecedents}
                  </p>
                </div>
                <CoeurJumeau bpm={coeur?.valeur} ecart={ecart} />
              </div>
            ) : (
              <h1>Chargement…</h1>
            )}
          </header>
          <main className="fiche">
            {dossier.erreur && (
              <p className="erreur" role="alert">
                {dossier.erreur}
              </p>
            )}
            {d && (
              <Fiche
                d={d}
                recharger={() => {
                  dossier.recharger()
                  liste.recharger()
                }}
              />
            )}
          </main>
        </div>
      </div>
    )
  }
  const nouvelle = p => notifs.donnees?.liste.find(n => n.patient_id === p.id && !n.vue && !n.prevue)
  // Un patient qui vous écrit attend aussi, même sans alerte.
  const rang = p =>
    p.niveau === 'urgent' || nouvelle(p)?.priorite === 'urgent' ? 3 : p.niveau ? 2 : nouvelle(p) || p.attend ? 1 : 0
  const tous = [...(liste.donnees ?? [])].sort((a, b) => rang(b) - rang(a)),
    urgents = tous.filter(rang),
    autres = tous.filter(p => !rang(p))
  const resultats = cherche.trim() ? tous.filter(p => trouve(p, cherche)) : null
  const bouton = p => {
    const n = nouvelle(p)
    return (
      <button
        key={p.id}
        className={'dossierMobile ' + ['', 'ecrit', 'alerte', 'urgent'][rang(p)]}
        onClick={() => setId(p.id)}
      >
        <b aria-hidden="true">
          {p.prenom[0]}
          {p.nom[0]}
        </b>
        <div>
          <strong>
            {p.prenom} {p.nom}
            {n && <i aria-label="nouveau" />}
          </strong>
          <span>
            {n
              ? `${n.titre.startsWith('Urgent') ? 'Urgent. ' : ''}${n.corps}`
              : p.niveau === 'urgent'
                ? 'Alerte urgente'
                : !p.niveau && p.attend
                  ? 'Attend votre réponse'
                  : p.statut[0].toUpperCase() + p.statut.slice(1)}
          </span>
        </div>
        {n && <small>{heureOuJour(n.du)}</small>}
      </button>
    )
  }
  return (
    <div className="mobile patientApp medecinApp">
      <div className="defile">
        <header className="heros">
          <div className="ligne">
            <strong className="marque">
              <Logo taille={26} />
              {moi.nom}
            </strong>
            <button className="sortir" onClick={quitter}>
              Se déconnecter
            </button>
          </div>
          <div className="aVoir">
            <strong className={urgents.length ? 'plein' : ''}>
              {urgents.length || <Icone nom="accords" taille={34} />}
            </strong>
            <div>
              <h1>
                {urgents.length
                  ? urgents.length > 1
                    ? 'patients vous attendent'
                    : 'patient vous attend'
                  : 'Tout va bien'}
              </h1>
              <p>{urgents.length ? 'Le plus urgent est en premier.' : 'Votre téléphone vous préviendra.'}</p>
            </div>
          </div>
        </header>
        <main>
          {liste.erreur && (
            <p className="erreur" role="alert">
              {liste.erreur}
            </p>
          )}
          <input
            type="search"
            className="chercher"
            aria-label="Chercher un patient par son nom"
            placeholder="Chercher un patient"
            autoComplete="off"
            value={cherche}
            onChange={e => setCherche(e.target.value)}
          />
          {resultats && (
            <section className="pile">
              <h2>{resultats.length ? 'Résultats' : 'Aucun patient à ce nom'}</h2>
              {resultats.map(bouton)}
            </section>
          )}
          {!resultats && urgents.length > 0 && (
            <section className="pile">
              <h2>À voir maintenant</h2>
              {urgents.map(bouton)}
            </section>
          )}
          {!resultats && autres.length > 0 && (
            <section className="pile">
              <h2>{urgents.length ? 'Mes autres patients' : 'Mes patients'}</h2>
              {autres.map(bouton)}
            </section>
          )}
          <ReprendrePatient
            surReprise={p => {
              liste.recharger()
              setId(p)
            }}
          />
          {notifs.donnees && (
            <section className="carte">
              <Garde active={notifs.donnees.garde} recharger={notifs.recharger} />
            </section>
          )}
        </main>
      </div>
    </div>
  )
}

// Le constat du jour en une phrase.
function titre(d) {
  const p = d.alerte && ['ouverte', 'validee'].includes(d.alerte.statut) && d.alerte.details.parametres[0]
  return p
    ? `${MEDECIN[p.type]} s'éloigne de sa normale ${depuis(duree(p.depuis, p.jour))}`
    : d.parametres.length
      ? 'Ses mesures sont conformes à sa normale'
      : 'En attente des premières mesures'
}

/** Le dossier sur téléphone : seulement ce qui aide à décider. */
function Fiche({ d, recharger }) {
  const a = d.alerte,
    enAlerte = a && ['ouverte', 'validee'].includes(a.statut) ? a.details.parametres.map(x => x.type) : []
  const vus = enAlerte.length ? d.parametres.filter(p => enAlerte.includes(p.type)) : d.parametres
  return (
    <>
      <h2 className="constat">{titre(d)}</h2>
      {a?.statut === 'ouverte' && a.reponse && (
        <section className="message">
          <h2>{d.prenom} répond</h2>
          <p>« {a.reponse} »</p>
        </section>
      )}
      <Messages d={d} recharger={recharger} />
      <section className="carte courbes">
        {vus.map((p, i) => (
          <MiniCourbe key={p.type} p={p} sienne="Sa normale" petite={i > 0} />
        ))}
      </section>
      <Decision d={d} recharger={recharger} />
    </>
  )
}
