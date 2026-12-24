import { useState } from 'react'
import { api } from './api'
import Icone from './Icones'
import { nombre } from './textes'

const CHAMPS = [
  ['frequence_cardiaque', 'Fréquence cardiaque, en bpm'],
  ['tension', 'Tension du haut, en mmHg'],
  ['oxygene', 'Oxygène, en %'],
  ['poids', 'Poids, en kg'],
  ['temperature', 'Température, en °C'],
]

// Au-delà de cet écart avec la dernière mesure, on demande de vérifier : c'est souvent une faute de frappe.
const LOIN = { frequence_cardiaque: 40, tension: 45, oxygene: 7, poids: 6, temperature: 2 }

/** Le même formulaire pour le patient et pour le médecin. On ne remplit que ce qu'on a mesuré. */
export default function SaisieMesures({ id, actif = true, succes, surEnvoi, parametres = [], riche }) {
  const [v, setV] = useState({})
  const [etat, setEtat] = useState({})
  const avant = k => {
    const p = parametres.find(x => x.type === k)
    return p && `Dernière fois : ${nombre(p.valeur, k)}`
  }
  const [doutes, setDoutes] = useState(null)
  const envoyer = async (e, sur) => {
    e.preventDefault()
    const mesures = Object.entries(v)
      .filter(([, x]) => x.trim())
      .map(([type, x]) => ({ type, valeur: Number(x.replace(',', '.')) }))
    if (!mesures.length || mesures.some(m => Number.isNaN(m.valeur)))
      return setEtat({ erreur: 'Saisissez au moins une mesure, en chiffres.' })
    const etranges = mesures
      .map(m => ({ ...m, avant: parametres.find(p => p.type === m.type) }))
      .filter(m => m.avant && Math.abs(m.valeur - m.avant.valeur) > LOIN[m.type])
    if (etranges.length && !sur) return setDoutes(etranges)
    setDoutes(null)
    try {
      await api(`/patients/${id}/mesures`, mesures)
      setV({})
      setEtat({ ok: succes })
      surEnvoi()
    } catch (x) {
      setEtat({ erreur: x.message })
    }
  }
  return (
    <form className={riche ? 'formulaire riche' : 'formulaire'} onSubmit={envoyer}>
      {CHAMPS.map(([k, l]) => (
        <div className="champ" key={k}>
          {riche && (
            <span className="pictogramme">
              <Icone nom={k} />
            </span>
          )}
          <label htmlFor={k}>
            {l}
            {riche && avant(k) && <small>{avant(k)}</small>}
          </label>
          <input
            id={k}
            inputMode="decimal"
            autoComplete="off"
            value={v[k] ?? ''}
            onChange={e => {
              setV({ ...v, [k]: e.target.value })
              setEtat({})
              setDoutes(null)
            }}
          />
        </div>
      ))}
      {etat.erreur && (
        <p className="erreur" role="alert">
          {etat.erreur}
        </p>
      )}
      {etat.ok && (
        <p className="succes" role="status">
          {etat.ok}
        </p>
      )}
      {doutes ? (
        <div className="doute" role="alert" ref={e => e?.scrollIntoView({ block: 'end' })}>
          {doutes.map(m => (
            <p key={m.type}>
              <strong>
                {nombre(m.valeur, m.type)} {m.avant.unite}, c'est bien ça ?
              </strong>{' '}
              La dernière mesure était {nombre(m.avant.valeur, m.type)} {m.avant.unite}.
            </p>
          ))}
          <button type="button" className="principal" onClick={e => envoyer(e, true)}>
            Oui, c'est la bonne valeur
          </button>
          <button type="button" className="secondaire" onClick={() => setDoutes(null)}>
            Corriger
          </button>
        </div>
      ) : (
        <button className="principal" disabled={!actif}>
          Enregistrer
        </button>
      )}
    </form>
  )
}
