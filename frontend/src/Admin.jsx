import { useEffect, useRef, useState } from 'react'
import { api, useDonnees } from './api'
import { ROLES, moment } from './textes'

// Filtre envoyé, puis texte du bouton.
const FILTRES = [
  ['', 'Tous'],
  ['medecin', 'Médecins'],
  ['etudiant', 'Étudiants'],
]
const ETATS = { actif: 'Actif', invite: "En attente d'activation", desactive: 'Désactivé' }
// « Dr Amel Ben Salah » donne « AB ».
const initiales = nom =>
  nom
    .replace(/^(Dr|Pr|M\.|Mme)\s+/i, '')
    .split(/\s+/)
    .slice(0, 2)
    .map(x => x[0])
    .join('')
    .toUpperCase()

/** Le code n'est affiché qu'une fois : la base n'en garde que l'empreinte. */
function CarteCode({ compte, terminer }) {
  const [copie, setCopie] = useState('')
  const message = `Bonjour ${compte.nom},\nVotre accès MedTwin est prêt.\n1. Ouvrez ${location.origin}\n2. Choisissez « J'ai un code d'invitation »\n3. Saisissez le code ${compte.code}, puis choisissez votre mot de passe.\nCe code est valable 24 heures et ne sert qu'une fois.`
  const copier = () =>
    navigator.clipboard.writeText(message).then(
      () => setCopie('Message copié'),
      () => setCopie('Copie impossible, notez le code.'),
    )
  return (
    <div className="pile" role="status">
      <h2>{compte.nouveau ? 'Compte créé' : 'Nouveau code'}</h2>
      <p>Remettez ce code à {compte.nom}, qui choisira son propre mot de passe.</p>
      <div className="carteCode">
        <span>{compte.email}</span>
        <strong className="code">{compte.code}</strong>
        <span>Une seule utilisation, valable 24 heures</span>
      </div>
      <button className="principal" onClick={copier}>
        {copie || "Copier le message d'invitation"}
      </button>
      <button className="secondaire" onClick={terminer}>
        Créer un autre compte
      </button>
      <p className="discret">Ce code ne sera plus affiché ensuite.</p>
    </div>
  )
}

/** Formulaire de création : aucun mot de passe ici, l'administrateur ne le connaît jamais. */
function Creation({ surCreation }) {
  const [role, setRole] = useState('medecin'),
    [erreur, setErreur] = useState(''),
    [occupe, setOccupe] = useState(false)
  const creer = async e => {
    e.preventDefault()
    setErreur('')
    setOccupe(true)
    const f = Object.fromEntries(new FormData(e.currentTarget))
    try {
      surCreation({ ...f, ...(await api('/comptes', f)), nouveau: true })
    } catch (x) {
      setErreur(x.message)
      setOccupe(false)
    }
  }
  const medecin = role === 'medecin'
  return (
    <form className="formulaire" onSubmit={creer}>
      <h2>Créer un compte</h2>
      <fieldset className="deuxChoix" aria-label="Rôle">
        {['medecin', 'etudiant'].map(r => (
          <label key={r}>
            <input type="radio" name="role" value={r} checked={role === r} onChange={() => setRole(r)} />
            <span>{ROLES[r]}</span>
          </label>
        ))}
      </fieldset>
      <div className="champ">
        <label htmlFor="nom">Nom complet</label>
        <input id="nom" name="nom" required maxLength="100" autoComplete="off" />
      </div>
      <div className="champ">
        <label htmlFor="email">Adresse e-mail</label>
        <input id="email" name="email" type="email" required autoComplete="off" />
      </div>
      <div className="champ" key={role}>
        <label htmlFor="reference">
          {medecin ? "Numéro d'inscription à l'Ordre" : 'Groupe ou promotion (facultatif)'}
        </label>
        <input id="reference" name="reference" required={medecin} maxLength="80" autoComplete="off" />
      </div>
      {medecin && <p className="discret">Vérifiez ce numéro au tableau de l'Ordre avant de créer le compte.</p>}
      {erreur && (
        <p className="erreur" role="alert">
          {erreur}
        </p>
      )}
      <button className="principal" disabled={occupe}>
        Créer et obtenir le code
      </button>
    </form>
  )
}

/** Avant de couper un accès, on montre la conséquence pour les patients. */
function Confirmer({ compte, valider, fermer }) {
  const ref = useRef()
  useEffect(() => {
    ref.current.showModal()
  }, [])
  return (
    <dialog ref={ref} className="confirmer" onClose={fermer} aria-labelledby="titreConfirmer">
      <h2 id="titreConfirmer">Désactiver le compte de {compte.nom} ?</h2>
      <p>Son accès est coupé tout de suite. Rien n'est effacé, et vous pourrez le réactiver.</p>
      {compte.patients > 0 && (
        <p className="erreur">
          {compte.patients > 1
            ? `Ce médecin suit ${compte.patients} patients : personne ne lira leurs alertes`
            : 'Ce médecin suit 1 patient : personne ne lira ses alertes'}{' '}
          pendant ce temps.
        </p>
      )}
      <div className="actions">
        <button className="principal" onClick={valider}>
          Désactiver
        </button>
        <button className="lien" onClick={fermer}>
          Annuler
        </button>
      </div>
    </dialog>
  )
}

/** Espace administrateur : gérer les accès du personnel, sans voir de donnée de santé. */
export default function Admin() {
  const { donnees, recharger, erreur: panne } = useDonnees('/comptes')
  const [filtre, setFiltre] = useState(''),
    [cherche, setCherche] = useState('')
  const [code, setCode] = useState(null),
    [arret, setArret] = useState(null),
    [erreur, setErreur] = useState('')
  const faire = async action => {
    setErreur('')
    try {
      await action()
    } catch (x) {
      setErreur(x.message)
    }
    recharger()
  }
  const changer = (c, actif) =>
    faire(async () => {
      setArret(null)
      await api(`/comptes/${c.id}/etat`, { actif })
      if (code?.id === c.id) setCode(null)
    })
  const tous = donnees?.filter(c => c.role !== 'admin') ?? []
  const mot = cherche.trim().toLowerCase()
  const vus = tous.filter(
    c => (!filtre || c.role === filtre) && `${c.nom} ${c.email} ${c.reference}`.toLowerCase().includes(mot),
  )
  return (
    <div className="espace admin">
      <main className="contenu">
        <div className="titre">
          <h1>Médecins et étudiants</h1>
          <p className="discret">Vous gérez les accès. Vous ne voyez ni les patients, ni leurs mesures.</p>
        </div>
        <div className="outils">
          <div className="onglets">
            {FILTRES.map(([r, l]) => (
              <button key={r} aria-pressed={filtre === r} onClick={() => setFiltre(r)}>
                {l}
              </button>
            ))}
          </div>
          <input
            type="search"
            aria-label="Chercher un compte"
            placeholder="Chercher un nom"
            value={cherche}
            onChange={e => setCherche(e.target.value)}
          />
        </div>
        {(erreur || panne) && (
          <p className="erreur" role="alert">
            {erreur || panne}
          </p>
        )}
        <ul className="comptes">
          {vus.map(c => (
            <li key={c.id} className={`${c.role} est-${c.etat}`}>
              <span className="initiale" aria-hidden="true">
                {initiales(c.nom)}
              </span>
              <div>
                <strong>{c.nom}</strong>
                <span>{c.email}</span>
              </div>
              <div>
                <strong className="etat">{ETATS[c.etat]}</strong>
                <span>
                  {ROLES[c.role]}
                  {c.reference && `, ${c.reference}`}
                </span>
                {c.etat === 'actif' && <span>{c.vu ? `Vu le ${moment(c.vu)}` : 'Jamais connecté'}</span>}
              </div>
              <div className="gestesCompte">
                {c.etat === 'desactive' ? (
                  <button aria-label={`Réactiver ${c.nom}`} onClick={() => changer(c, true)}>
                    Réactiver
                  </button>
                ) : (
                  <>
                    <button
                      aria-label={`Nouveau code pour ${c.nom}`}
                      onClick={() => faire(async () => setCode({ ...c, ...(await api(`/comptes/${c.id}/code`, {})) }))}
                    >
                      Nouveau code
                    </button>
                    <button aria-label={`Désactiver ${c.nom}`} onClick={() => setArret(c)}>
                      Désactiver
                    </button>
                  </>
                )}
              </div>
            </li>
          ))}
        </ul>
        {donnees && !vus.length && <p>Aucun compte ne correspond.</p>}
      </main>
      <aside className="creation" aria-label="Création de compte">
        {code ? (
          <CarteCode key={code.code} compte={code} terminer={() => setCode(null)} />
        ) : (
          <Creation
            surCreation={c => {
              setCode(c)
              recharger()
            }}
          />
        )}
      </aside>
      {arret && <Confirmer compte={arret} valider={() => changer(arret, false)} fermer={() => setArret(null)} />}
    </div>
  )
}
