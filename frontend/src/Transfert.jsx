import { useState } from 'react'
import { api, DANS_APP, useDonnees } from './api'
import Icone from './Icones'
import { heure } from './textes'

// L'application Android sait enregistrer un fichier depuis sa version 1.2.
const TELECHARGE = !DANS_APP || Number(navigator.userAgent.match(/MedTwinAndroid\/([\d.]+)/)?.[1]) >= 1.2

/** Le patient emporte ses données : un rapport pour n'importe quel médecin. */
export function MonRapport({ d }) {
  return (
    <section className="carte emporter">
      <h2>Mon rapport de santé</h2>
      <p>Vos mesures, vos courbes et vos alertes en deux pages. Donnez-le au médecin de votre choix.</p>
      {TELECHARGE ? (
        <a className="principal" href={`/api/patients/${d.id}/rapport`} download>
          <Icone nom="rapport" taille={22} />
          Télécharger mon rapport (PDF)
        </a>
      ) : (
        <p className="discret">Mettez l'application à jour pour télécharger le rapport.</p>
      )}
    </section>
  )
}

/** Le patient change de médecin : il crée un code, le nouveau médecin le saisit. */
export function ChangerDeMedecin({ d }) {
  const { donnees: etat, recharger } = useDonnees(`/patients/${d.id}/transfert`)
  const [ouvert, setOuvert] = useState(false)
  const [code, setCode] = useState('')
  const [erreur, setErreur] = useState('')
  const [occupe, setOccupe] = useState(false)
  const agir = async f => {
    setErreur('')
    setOccupe(true)
    try {
      await f()
      recharger()
    } catch (x) {
      setErreur(x.message)
    } finally {
      setOccupe(false)
    }
  }
  if (!etat) return null
  const creer = () => agir(async () => setCode((await api(`/patients/${d.id}/transfert`, {})).code))
  const annuler = () =>
    agir(async () => {
      await api(`/patients/${d.id}/transfert/annuler`, {})
      setCode('')
      setOuvert(false)
    })
  return (
    <section className="carte emporter">
      <h2>Mon médecin</h2>
      <p>
        <strong>{etat.medecin}</strong> suit votre dossier.
      </p>
      {etat.expire ? (
        <>
          {code && <p className="code">{code}</p>}
          <p>
            {code
              ? `Donnez ce code à votre nouveau médecin. Il marche une seule fois, jusqu'à demain ${heure(etat.expire)}.`
              : 'Un code est en attente. Pour en avoir un nouveau, créez-le : l’ancien ne marchera plus.'}
          </p>
          <p>Tant qu'il n'est pas utilisé, rien ne change.</p>
          {!code && (
            <button className="principal" disabled={occupe} onClick={creer}>
              Créer un nouveau code
            </button>
          )}
          <button className="secondaire" disabled={occupe} onClick={annuler}>
            Annuler le changement
          </button>
        </>
      ) : ouvert ? (
        <>
          <ul>
            <li>Votre nouveau médecin verra tout votre dossier, avec l'historique.</li>
            <li>{etat.medecin} n'y aura plus accès.</li>
            <li>Vos mesures et vos alertes continuent sans interruption.</li>
          </ul>
          <button className="principal" disabled={occupe} onClick={creer}>
            J'accepte, créer mon code
          </button>
          <button className="secondaire" onClick={() => setOuvert(false)}>
            Garder mon médecin
          </button>
        </>
      ) : (
        <button className="secondaire" disabled={!d.consentement} onClick={() => setOuvert(true)}>
          Changer de médecin
        </button>
      )}
      {!d.consentement && <p className="discret">Il faut d'abord redonner votre accord.</p>}
      {erreur && (
        <p className="erreur" role="alert">
          {erreur}
        </p>
      )}
    </section>
  )
}

/** Côté médecin : reprendre un patient avec le code qu'il a donné. */
export function ReprendrePatient({ surReprise }) {
  const [ouvert, setOuvert] = useState(false)
  const [code, setCode] = useState('')
  const [erreur, setErreur] = useState('')
  const envoyer = async e => {
    e.preventDefault()
    setErreur('')
    try {
      const p = await api('/transferts', { code })
      setCode('')
      setOuvert(false)
      surReprise(p.id)
    } catch (x) {
      setErreur(x.message)
    }
  }
  return ouvert ? (
    <form className="reprendre" onSubmit={envoyer}>
      <label htmlFor="reprise">Code donné par le patient</label>
      <input
        id="reprise"
        autoFocus
        required
        minLength="6"
        maxLength="6"
        autoComplete="off"
        autoCapitalize="characters"
        value={code}
        onChange={e => setCode(e.target.value.toUpperCase().trim())}
      />
      {erreur && (
        <p className="erreur" role="alert">
          {erreur}
        </p>
      )}
      <div>
        <button className="principal">Reprendre</button>
        <button type="button" className="lien" onClick={() => setOuvert(false)}>
          Fermer
        </button>
      </div>
    </form>
  ) : (
    <button className="reprendreLien" onClick={() => setOuvert(true)}>
      Reprendre un patient avec un code
    </button>
  )
}
