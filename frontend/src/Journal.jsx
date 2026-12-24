import { useState } from 'react'
import { useDonnees } from './api'
import { moment, ROLES } from './textes'

/** Le patient voit qui a ouvert son dossier, et qui a essayé sans en avoir le droit. */
export default function Journal({ id }) {
  const [ouvert, setOuvert] = useState(false)
  const { donnees, erreur } = useDonnees(ouvert ? `/patients/${id}/journal` : null)
  return (
    <details className="journal" onToggle={e => setOuvert(e.currentTarget.open)}>
      <summary>Qui a consulté ce dossier</summary>
      {erreur && <p className="erreur">{erreur}</p>}
      <ul>
        {donnees?.map((l, i) => (
          <li key={i} className={l.autorise ? '' : 'alerteTexte'}>
            <strong>{l.autorise ? l.action : `Refusé : ${l.action}`}</strong>
            <span>
              {ROLES[l.role]}, {moment(l.quand)}
            </span>
          </li>
        ))}
      </ul>
    </details>
  )
}
