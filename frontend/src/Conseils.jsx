/** Les conseils adaptés au patient : quoi faire, et pourquoi on le lui dit à lui. */
export default function Conseils({ titre, liste }) {
  if (!liste?.length) return null
  return (
    <section className="carte conseils">
      {titre && <h2>{titre}</h2>}
      <ul>
        {liste.map(c => (
          <li key={c.texte}>
            <span>{c.texte}</span>
            <small>{c.raison}</small>
          </li>
        ))}
      </ul>
    </section>
  )
}
