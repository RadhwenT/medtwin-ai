import { useState } from 'react'
import { QRCodeSVG } from 'qrcode.react'
import { api } from './api'

// Les antécédents cochés servent aussi à choisir les conseils du patient (conseils.py).
const FREQUENTS = ['Hypertension', 'Diabète', 'Insuffisance cardiaque', 'Asthme ou BPCO', 'Cholestérol', 'Tabac']
// Les trois étapes montrées au médecin.
const ETAPES = [
  ['Vous créez le profil', 'Identité, antécédents et traitement.'],
  ['Le patient active son compte', 'Avec le QR code ou le code à 6 caractères, valable 24 heures.'],
  ['Il donne son accord', "Avant cela, aucune mesure n'est collectée."],
]

/** Le médecin crée le profil, le patient crée son compte lui-même avec le QR code. */
export default function NouveauPatient({ surFin, surCreation }) {
  const [f, setF] = useState({ prenom: '', nom: '', age: '', details: '' })
  const [connus, setConnus] = useState([])
  const [invitation, setInvitation] = useState(null)
  const [erreur, setErreur] = useState('')
  const [occupe, setOccupe] = useState(false)
  const champ = k => ({ id: k, value: f[k], onChange: e => setF({ ...f, [k]: e.target.value }) })
  const basculer = x => setConnus(c => (c.includes(x) ? c.filter(y => y !== x) : [...c, x]))
  const creer = async e => {
    e.preventDefault()
    setErreur('')
    setOccupe(true)
    const antecedents = [connus.join(', '), f.details.trim()].filter(Boolean).join('. ')
    try {
      const r = await api('/patients', { prenom: f.prenom.trim(), nom: f.nom.trim(), age: Number(f.age), antecedents })
      setInvitation(r)
      surCreation(r.id)
    } catch (x) {
      setErreur(x.message)
    } finally {
      setOccupe(false)
    }
  }
  const etape = invitation ? 1 : 0
  return (
    <>
      <main className="contenu nouveau">
        {invitation ? (
          <section className="invite" role="status">
            <h1>Le profil de {f.prenom} est prêt</h1>
            <p>Montrez-lui cet écran pour qu'il active son compte sur son téléphone.</p>
            <div className="carteInvitation">
              <div className="qr">
                <QRCodeSVG
                  value={`${location.origin}/#invitation=${invitation.code}`}
                  size={190}
                  fgColor="#10292C"
                  title="QR code de l'invitation"
                />
              </div>
              <div>
                <p>Code d'invitation</p>
                <p className="code">{invitation.code}</p>
                <p>Une seule utilisation, valable 24 heures.</p>
              </div>
            </div>
            <button className="principal" onClick={surFin}>
              Terminer
            </button>
          </section>
        ) : (
          <form onSubmit={creer}>
            <h1>Nouveau patient</h1>
            <fieldset>
              <legend>Identité</legend>
              <div className="identite">
                <div className="champ">
                  <label htmlFor="prenom">Prénom</label>
                  <input required autoFocus maxLength="60" autoComplete="off" {...champ('prenom')} />
                </div>
                <div className="champ">
                  <label htmlFor="nom">Nom</label>
                  <input required maxLength="60" autoComplete="off" {...champ('nom')} />
                </div>
                <div className="champ">
                  <label htmlFor="age">Âge</label>
                  <input required type="number" min="0" max="120" {...champ('age')} />
                </div>
              </div>
            </fieldset>
            <fieldset>
              <legend>Antécédents connus</legend>
              <div className="pastilles">
                {FREQUENTS.map(x => (
                  <label key={x}>
                    <input type="checkbox" checked={connus.includes(x)} onChange={() => basculer(x)} />
                    <span>{x}</span>
                  </label>
                ))}
              </div>
              <div className="champ">
                <label htmlFor="details">Traitement en cours et précisions</label>
                <textarea rows="2" maxLength="800" {...champ('details')} />
              </div>
            </fieldset>
            {erreur && (
              <p className="erreur" role="alert">
                {erreur}
              </p>
            )}
            <div className="actions">
              <button className="principal" disabled={occupe}>
                Créer le profil
              </button>
              <button type="button" className="lien" onClick={surFin}>
                Annuler
              </button>
            </div>
          </form>
        )}
      </main>
      <aside className="etapes" aria-label="Étapes">
        <h2>Comment ça se passe</h2>
        <ol>
          {ETAPES.map(([t, d], i) => (
            <li
              key={t}
              className={i < etape ? 'faite' : i === etape ? 'active' : ''}
              aria-current={i === etape ? 'step' : undefined}
            >
              <strong>{t}</strong>
              <span>{d}</span>
            </li>
          ))}
        </ol>
      </aside>
    </>
  )
}
