import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { api, useDonnees, useLien, useTempsReel } from './api'
import Courbe from './Courbe'
import NouveauPatient from './NouveauPatient'
import SaisieMesures from './SaisieMesures'
import { ReprendrePatient } from './Transfert'
import { COURTS, depuis, duree, jourCourt, MEDECIN, moment, nombre, PISTES, SEUILS, trouve } from './textes'

const Jumeau3D = lazy(() => import('./Jumeau3D'))
const ETATS = { stable: 'Stable', hausse: '↑ Hausse', baisse: '↓ Baisse', apprentissage: 'En calcul' }
// Une mesure face à la normale de ce patient.
const etatDe = (v, n) => (!n ? 'apprentissage' : v > n.haut ? 'hausse' : v < n.bas ? 'baisse' : 'stable')

/** Espace du médecin sur ordinateur : ses patients, le dossier choisi et la décision. */
export default function Medecin() {
  const liste = useDonnees('/patients')
  const [id, setId] = useState(null)
  const [creation, setCreation] = useState(false)
  const [cherche, setCherche] = useState('')
  const actif = id ?? liste.donnees?.[0]?.id
  const dossier = useDonnees(actif ? `/patients/${actif}` : null)
  useTempsReel(e => {
    if (e.evenement === 'depart' && e.patient_id === actif) setId(null) // ce patient a changé de médecin
    liste.recharger()
    if (e.patient_id === actif || e.evenement === 'reconnexion') dossier.recharger()
  })
  useLien(l => {
    if (l.has('patient')) {
      setId(Number(l.get('patient')))
      setCreation(false)
    }
  })
  // Le dossier n'est « vu » que si quelqu'un bouge la souris ou touche le clavier devant lui.
  const vuDe = creation ? null : dossier.donnees?.id,
    version = JSON.stringify([
      dossier.donnees?.alerte?.id,
      dossier.donnees?.alerte?.niveau,
      dossier.donnees?.alerte?.reponse,
      dossier.donnees?.signalements?.[0]?.quand,
    ])
  useEffect(() => {
    if (!vuDe) return
    const gestes = ['pointermove', 'pointerdown', 'keydown', 'wheel']
    const arreter = () => gestes.forEach(g => removeEventListener(g, vu))
    const vu = () => {
      arreter()
      api('/notifications/vues', { patient_id: vuDe }).catch(() => {})
    }
    const m = setTimeout(() => gestes.forEach(g => addEventListener(g, vu, { passive: true })), 700)
    return () => {
      clearTimeout(m)
      arreter()
    }
  }, [vuDe, version])
  const visibles = liste.donnees?.filter(p => trouve(p, cherche)) ?? []
  const ouvrir = p => {
    setId(p.id)
    setCreation(false)
  }
  const alertes = liste.donnees?.filter(p => p.statut === 'alerte à traiter').length ?? 0
  return (
    <div className="espace">
      <aside className="patients" aria-label="Mes patients">
        <div className="ligne">
          <h2>Mes patients</h2>
          {alertes > 0 && (
            <span className="pastille" aria-label={`${alertes} alerte à traiter`}>
              {alertes}
            </span>
          )}
        </div>
        {liste.erreur && (
          <p className="erreur" role="alert">
            {liste.erreur}
          </p>
        )}
        <input
          type="search"
          className="chercher"
          aria-label="Chercher un patient par son nom"
          placeholder="Chercher un nom"
          autoComplete="off"
          value={cherche}
          onChange={e => setCherche(e.target.value)}
          onKeyDown={e => {
            if (e.key === 'Enter' && cherche.trim() && visibles[0]) ouvrir(visibles[0])
            if (e.key === 'Escape') setCherche('')
          }}
        />
        <div className="listePatients">
          {liste.donnees?.length > 0 && !visibles.length && (
            <p className="discret" role="status">
              Aucun patient à ce nom.
            </p>
          )}
          {visibles.map(p => (
            <button key={p.id} className="patient" aria-pressed={!creation && p.id === actif} onClick={() => ouvrir(p)}>
              <strong>
                {p.prenom} {p.nom}
              </strong>
              <span className={p.niveau ? 'alerteTexte' : ''}>
                {p.niveau === 'urgent'
                  ? 'Alerte urgente'
                  : !p.niveau && p.attend
                    ? 'Attend votre réponse'
                    : p.statut === 'suivi'
                      ? `${p.age} ans`
                      : p.statut[0].toUpperCase() + p.statut.slice(1)}
              </span>
            </button>
          ))}
        </div>
        <div className="ajoutPatient">
          <button className="nouveauPatient" aria-pressed={creation} onClick={() => setCreation(true)}>
            + Nouveau patient
          </button>
          <ReprendrePatient
            surReprise={p => {
              setId(p)
              setCreation(false)
              liste.recharger()
            }}
          />
        </div>
      </aside>
      {creation ? (
        <NouveauPatient
          surFin={() => {
            setCreation(false)
            liste.recharger()
          }}
          surCreation={p => {
            setId(p)
            liste.recharger()
          }}
        />
      ) : dossier.erreur && !dossier.donnees ? (
        <main className="contenu">
          <p className="erreur" role="alert">
            {dossier.erreur}
          </p>
        </main>
      ) : dossier.donnees ? (
        <Dossier
          key={dossier.donnees.id}
          d={dossier.donnees}
          recharger={() => {
            dossier.recharger()
            liste.recharger()
          }}
        />
      ) : (
        <main className="contenu">
          <p>{liste.donnees?.length === 0 ? 'Aucun patient. Ajoutez le premier.' : 'Chargement du dossier…'}</p>
        </main>
      )}
    </div>
  )
}

/** Le dossier : ce qui a changé, le jumeau 3D, la courbe et le tableau des mesures. */
function Dossier({ d, recharger }) {
  const a = d.alerte
  const enAlerte = a && ['ouverte', 'validee'].includes(a.statut) ? a.details.parametres : []
  const [choisi, setChoisi] = useState(null)
  const [jour, setJour] = useState(null)
  const [grand, setGrand] = useState(false)
  const [saisie, setSaisie] = useState(false)
  const type = choisi ?? enAlerte[0]?.type ?? d.parametres[0]?.type
  const p = d.parametres.find(x => x.type === type)
  const jours = [...new Set(d.parametres.flatMap(x => x.points.map(y => y.jour)))].sort()
  const fin = jours.at(-1)
  const vu = jour && jours.includes(jour) ? jour : fin
  // Le jumeau peut être rejoué : chaque organe prend l'état qu'il avait ce jour-là.
  const valeurs = {},
    etats = {}
  for (const x of d.parametres) {
    const pt = x.points.filter(y => y.jour <= vu).at(-1)
    if (pt) {
      valeurs[x.type] = pt.valeur
      etats[x.type] = etatDe(pt.valeur, x.normale)
    }
  }
  const premier = enAlerte[0]
  const titre = !d.consentement
    ? d.consentement_date
      ? 'Le patient a retiré son accord'
      : d.compte_actif
        ? "Le patient n'a pas encore donné son accord"
        : 'Invitation en attente'
    : !d.parametres.length
      ? 'En attente des premières mesures'
      : premier
        ? `${MEDECIN[premier.type]} s'éloigne de sa normale ${depuis(duree(premier.depuis, premier.jour))}`
        : d.parametres.every(x => !x.normale)
          ? 'Le jumeau apprend sa normale'
          : 'Ses mesures sont conformes à sa normale'
  const sous = !d.consentement
    ? d.parametres.length
      ? "La collecte est arrêtée. L'historique reste en lecture seule."
      : "Aucune mesure n'est collectée sans son accord."
    : premier?.normale
      ? `Le jumeau attendait entre ${nombre(premier.normale.bas, premier.type)} et ${nombre(premier.normale.haut, premier.type)} ${premier.unite}. Il mesure ${nombre(premier.valeur, premier.type)}.`
      : d.antecedents && `Antécédents : ${d.antecedents}`
  // Relecture automatique : un jour toutes les 0,75 seconde, puis retour au dernier jour.
  const [lecture, setLecture] = useState(false)
  useEffect(() => {
    if (!lecture) return
    const id = setTimeout(() => {
      const i = jours.indexOf(vu)
      if (i >= jours.length - 1) {
        setJour(null)
        setLecture(false)
      } else setJour(jours[i + 1])
    }, 750)
    return () => clearTimeout(id)
  })
  const jourAlerte = premier ? a.jour : null
  const enCours = premier && vu >= jourAlerte
  const titreDuJour = !premier
    ? titre
    : enCours
      ? `${MEDECIN[premier.type]} s'éloigne de sa normale ${vu >= premier.depuis ? depuis(duree(premier.depuis, vu < premier.jour ? vu : premier.jour)) : ''}`
      : 'Rien à signaler ce jour-là'
  const iJour = Math.max(0, p?.points.findLastIndex(x => x.jour <= vu) ?? 0)
  const ajouter = d.consentement && (
    <button className="ajouterMesure" onClick={() => setSaisie(true)}>
      Ajouter une mesure
    </button>
  )
  const vue = plein => (
    <div className="vue3d">
      <Suspense fallback={<p className="secours3d">Chargement du jumeau…</p>}>
        <Jumeau3D
          grand={plein}
          jour={vu}
          parametres={d.parametres}
          valeurs={valeurs}
          etats={etats}
          bpm={valeurs.frequence_cardiaque}
          choix={type}
          surChoix={t => etats[t] && setChoisi(t)}
        />
      </Suspense>
    </div>
  )
  const curseur = (
    <div className="rejouer">
      <button
        onClick={() => {
          if (lecture) setLecture(false)
          else {
            if (vu === fin) setJour(jours[0])
            setLecture(true)
          }
        }}
        aria-label={lecture ? 'Mettre la relecture en pause' : 'Rejouer les jours'}
      >
        <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
          <path fill="currentColor" d={lecture ? 'M4 3h4v14H4zM12 3h4v14h-4z' : 'M5 2.5v15L17.5 10z'} />
        </svg>
      </button>
      <label>
        <span>
          <strong>{jourCourt(vu)}</strong>
          {vu === fin ? ', dernier jour' : ''}
          {enCours && vu !== fin ? ', alerte en cours' : ''}
        </span>
        <input
          type="range"
          min="0"
          max={jours.length - 1}
          value={jours.indexOf(vu)}
          onChange={e => {
            const j = jours[e.target.value]
            setLecture(false)
            setJour(j === fin ? null : j)
          }}
          aria-valuetext={jourCourt(vu)}
        />
      </label>
    </div>
  )
  return (
    <>
      {grand && (
        <PleinEcran surFermer={() => setGrand(false)}>
          <div className="enteteJumeau">
            <div>
              <strong>
                Jumeau numérique de {d.prenom} {d.nom}
              </strong>
              <span>{titreDuJour}</span>
            </div>
            <div className={enCours ? 'dateJumeau active' : 'dateJumeau'}>
              <strong>{jourCourt(vu)}</strong>
              <span>{enCours ? `Alerte depuis le ${jourCourt(jourAlerte)}` : 'Aucune alerte'}</span>
            </div>
            <button onClick={() => setGrand(false)}>Fermer</button>
          </div>
          {vue(true)}
          {curseur}
          <p className="noteJumeau">
            Données simulées. Corps schématique : seules les zones mesurées réagissent. Pas un diagnostic.
          </p>
        </PleinEcran>
      )}
      {saisie && (
        <Fenetre titre="Mesures en consultation" surFermer={() => setSaisie(false)}>
          <p>
            {d.prenom} {d.nom}, mesures du jour prises avec vos appareils.
          </p>
          <SaisieMesures
            id={d.id}
            parametres={d.parametres}
            surEnvoi={() => {
              setSaisie(false)
              setJour(null)
              recharger()
            }}
          />
        </Fenetre>
      )}
      <main className="contenu">
        <div className="titre">
          <p className="discret">
            {d.prenom} {d.nom}, {d.age} ans. {d.consentement ? `Accord donné le ${moment(d.consentement_date)}.` : ''}
          </p>
          <h1>{titre}</h1>
          {sous && <p>{sous}</p>}
        </div>
        {a?.statut === 'ouverte' && (
          <section className={a.reponse ? 'reponsePatient recue' : 'reponsePatient'} role="status">
            {a.reponse ? (
              <>
                <p>
                  <span>{d.prenom} répond</span> <strong>« {a.reponse} »</strong>
                </p>
                <span className="discret">{moment(a.reponse_date)}</span>
              </>
            ) : (
              <p>Question envoyée à {d.prenom} sur son téléphone. En attente de sa réponse.</p>
            )}
          </section>
        )}
        <Messages d={d} recharger={recharger} />
        {!p && ajouter}
        {p && (
          <div className="jumeau">
            <section className="scene" aria-label="Jumeau numérique">
              {!grand && vue(false)}
              <button className="agrandir" onClick={() => setGrand(true)}>
                Plein écran
              </button>
              {curseur}
            </section>
            <section className="mesures">
              <div className="ligne">
                <h2>{p.nom}</h2>
                {ajouter}
              </div>
              <Courbe
                points={p.points}
                normale={p.normale}
                unite={p.unite}
                type={type}
                indice={iJour}
                seuil={SEUILS[type]}
                alerte={
                  a && ['ouverte', 'validee'].includes(a.statut) && enAlerte.some(x => x.type === type) ? a.jour : null
                }
                depuis={enAlerte.find(x => x.type === type)?.depuis}
              />
              <table>
                <thead>
                  <tr>
                    <th scope="col">Paramètre</th>
                    <th scope="col">{vu === fin ? 'Mesure' : jourCourt(vu)}</th>
                    <th scope="col">Sa normale</th>
                    <th scope="col">Écart</th>
                    <th scope="col">Source</th>
                  </tr>
                </thead>
                <tbody>
                  {d.parametres.map(x => (
                    <tr key={x.type} className={x.type === type ? 'choisi' : ''}>
                      <th scope="row">
                        <button onClick={() => setChoisi(x.type)} aria-pressed={x.type === type}>
                          {COURTS[x.type]}
                        </button>
                      </th>
                      <td>
                        <strong>
                          {valeurs[x.type] === undefined ? '–' : `${nombre(valeurs[x.type], x.type)} ${x.unite}`}
                        </strong>
                      </td>
                      <td>
                        {x.normale
                          ? `${nombre(x.normale.bas, x.type)} à ${nombre(x.normale.haut, x.type)}`
                          : `${x.points.length} jour${x.points.length > 1 ? 's' : ''} sur 7`}
                      </td>
                      <td className={['hausse', 'baisse'].includes(etats[x.type]) ? 'alerteTexte' : ''}>
                        {ETATS[etats[x.type]] ?? '–'}
                      </td>
                      <td>
                        {x.source.startsWith('saisie')
                          ? x.source.endsWith('médecin')
                            ? 'Médecin'
                            : 'Patient'
                          : x.source[0].toUpperCase() + x.source.slice(1)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          </div>
        )}
      </main>
      <Decision d={d} recharger={recharger} />
    </>
  )
}

/** Ce que le patient a choisi de transmettre depuis son assistant, et la réponse du médecin. */
export function Messages({ d, recharger }) {
  const [texte, setTexte] = useState(''),
    [erreur, setErreur] = useState('')
  const attend = d.signalements?.find(s => !s.reponse)
  if (!d.signalements?.length) return null
  const repondre = async e => {
    e.preventDefault()
    setErreur('')
    try {
      await api(`/signalements/${attend.id}/reponse`, { texte })
      setTexte('')
      recharger()
    } catch (x) {
      setErreur(x.message)
    }
  }
  return (
    <section className="messagesPatient">
      <h2>{d.prenom} vous a écrit</h2>
      <ul>
        {d.signalements.map(s => (
          <li key={s.id}>
            <strong>« {s.texte} »</strong>
            <span>{moment(s.quand)}</span>
            {s.reponse && <span className="reponseDonnee">Vous avez répondu : {s.reponse}</span>}
          </li>
        ))}
      </ul>
      {attend && d.consentement && (
        <form className="repondreMessage" onSubmit={repondre}>
          <textarea
            aria-label={`Réponse à « ${attend.texte} »`}
            placeholder={`Répondre à « ${attend.texte} »`}
            rows="2"
            maxLength="500"
            value={texte}
            onChange={e => setTexte(e.target.value)}
          />
          {erreur && (
            <p className="erreur" role="alert">
              {erreur}
            </p>
          )}
          {texte.trim() && <button className="principal">Envoyer la réponse</button>}
        </form>
      )}
    </section>
  )
}

/** Fenêtre au-dessus de la page. Échap la ferme. */
function Fenetre({ titre, children, surFermer }) {
  const ref = useRef()
  useEffect(() => {
    ref.current.showModal()
  }, [])
  return (
    <dialog ref={ref} className="fenetre" aria-label={titre} onClose={surFermer}>
      <div className="ligne">
        <h2>{titre}</h2>
        <button className="secondaire" onClick={surFermer}>
          Fermer
        </button>
      </div>
      {children}
    </dialog>
  )
}

/** Le jumeau seul, sur tout l'écran. */
function PleinEcran({ children, surFermer }) {
  const ref = useRef()
  useEffect(() => {
    ref.current.showModal()
  }, [])
  return (
    <dialog ref={ref} className="pleinEcran" aria-label="Jumeau numérique en plein écran" onClose={surFermer}>
      {children}
    </dialog>
  )
}

/** Pourquoi cette alerte, quoi vérifier, et la décision du médecin. Rien ne part sans lui. */
export function Decision({ d, recharger }) {
  const a = d.alerte
  const [message, setMessage] = useState(
    `Bonjour ${d.prenom}, venez me voir demain matin. Si cela s'aggrave, appelez le 190.`,
  )
  const [motif, setMotif] = useState('')
  const [rejet, setRejet] = useState(false)
  const [erreur, setErreur] = useState('')
  const [occupe, setOccupe] = useState(false)
  const agir = async f => {
    setOccupe(true)
    setErreur('')
    try {
      await f()
      recharger()
    } catch (e) {
      setErreur(e.message)
    } finally {
      setOccupe(false)
    }
  }
  const decider = decision =>
    agir(async () => {
      await api(`/alertes/${a.id}/decision`, { decision, message: decision === 'validee' ? message : motif })
      setRejet(false)
      setMotif('')
    })
  return (
    <aside className="decision" aria-label="Décision">
      {a?.statut === 'ouverte' ? (
        <>
          {a.niveau === 'urgent' && (
            <p className="urgent" role="alert">
              Seuil de sécurité dépassé. À traiter en priorité.
            </p>
          )}
          <section className="pourquoi">
            <h2>Pourquoi cette alerte</h2>
            <ul>
              <li>
                {a.details.parametres.length > 1
                  ? `${a.details.parametres.length} paramètres hors normale`
                  : 'Un paramètre hors normale'}
              </li>
              {a.details.raisons.includes('écart qui dure') && <li>Même sens, jour après jour</li>}
              {a.details.raisons.includes('confirmé par le modèle') && (
                <li>
                  Confirmé par l'IA : plus rare que {Math.min(99.9, a.details.rarete).toLocaleString('fr-FR')} % des
                  variations simulées
                </li>
              )}
              {a.details.raisons.includes('seuil de sécurité dépassé') && <li>Seuil de sécurité dépassé</li>}
            </ul>
          </section>
          <section>
            <h2>Points à vérifier</h2>
            <ul>
              {a.details.parametres.map(x => (
                <li key={x.type}>{PISTES[x.type]}</li>
              ))}
              <li>Prise régulière du traitement</li>
            </ul>
            <p className="discret">Pistes, sans valeur de diagnostic.</p>
          </section>
          <ConseilsDonnes d={d} />
          <section>
            <h2>Votre décision</h2>
            {rejet ? (
              <>
                <label htmlFor="motif">Motif du rejet, visible par vous seul</label>
                <textarea id="motif" rows="3" value={motif} onChange={e => setMotif(e.target.value)} />
                <button className="principal" disabled={occupe || !motif.trim()} onClick={() => decider('rejetee')}>
                  Confirmer le rejet
                </button>
                <button className="secondaire" onClick={() => setRejet(false)}>
                  Revenir
                </button>
              </>
            ) : (
              <>
                <label htmlFor="message">Message au patient</label>
                <textarea id="message" rows="3" value={message} onChange={e => setMessage(e.target.value)} />
                <button className="principal" disabled={occupe || !message.trim()} onClick={() => decider('validee')}>
                  Valider et envoyer
                </button>
                <button className="secondaire" onClick={() => setRejet(true)}>
                  Rejeter l'alerte
                </button>
              </>
            )}
          </section>
        </>
      ) : (
        <section>
          <h2>
            {!a
              ? 'Aucune alerte'
              : a.statut === 'validee'
                ? 'Alerte validée'
                : a.statut === 'rejetee'
                  ? 'Alerte rejetée'
                  : 'Alerte arrêtée'}
          </h2>
          {a?.reponse && (
            <p>
              {d.prenom} avait répondu : <strong>« {a.reponse} »</strong>
            </p>
          )}
          {a?.message ? (
            <>
              <p>
                {a.statut === 'validee' ? 'Message envoyé : ' : 'Motif : '}
                {a.message}
              </p>
              <p className="discret">Décision du {moment(a.decision_date)}</p>
            </>
          ) : (
            <p className="discret">
              {a ? 'Le patient a retiré son accord.' : 'Le jumeau vous préviendra dès un écart durable.'}
            </p>
          )}
          <ConseilsDonnes d={d} />
        </section>
      )}
      {erreur && (
        <p className="erreur" role="alert">
          {erreur}
        </p>
      )}
      {!d.compte_actif && <Invitation id={d.id} />}
    </aside>
  )
}

/** Le médecin sait ce que MedTwin a conseillé au patient, pour ne pas le contredire sans le savoir. */
function ConseilsDonnes({ d }) {
  if (!d.consentement || !d.conseils?.length) return null
  return (
    <details className="conseilsDonnes">
      <summary>Conseils affichés à {d.prenom}</summary>
      <ul>
        {d.conseils.map(c => (
          <li key={c.texte}>{c.texte}</li>
        ))}
      </ul>
    </details>
  )
}

/** Un nouveau code si le patient n'a pas encore activé son compte. */
function Invitation({ id }) {
  const [code, setCode] = useState('')
  const [erreur, setErreur] = useState('')
  return (
    <section>
      <h2>Invitation</h2>
      {code ? (
        <p className="code">{code}</p>
      ) : (
        <button
          className="secondaire"
          onClick={() =>
            api(`/patients/${id}/invitation`, {}).then(
              r => setCode(r.code),
              e => setErreur(e.message),
            )
          }
        >
          Créer un nouveau code
        </button>
      )}
      {erreur && (
        <p className="erreur" role="alert">
          {erreur}
        </p>
      )}
    </section>
  )
}
