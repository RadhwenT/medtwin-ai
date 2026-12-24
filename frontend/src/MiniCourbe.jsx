import { jourCourt, nombre } from './textes'

/** La courbe du téléphone : une ligne, sa zone habituelle, la dernière valeur. */
export default function MiniCourbe({ p, sienne = 'Votre zone habituelle', petite }) {
  const L = 340,
    H = petite ? 72 : 130,
    v = p.points.map(x => x.valeur),
    n = p.normale
  const tous = n ? [...v, n.bas, n.haut] : v,
    bas = Math.min(...tous),
    haut = Math.max(...tous),
    e = haut - bas || 1
  const x = i => (v.length < 2 ? L / 2 : 8 + (i / (v.length - 1)) * (L - 16)),
    y = z => 14 + ((haut - z) / e) * (H - 28)
  const hors = n && (v.at(-1) > n.haut || v.at(-1) < n.bas)
  return (
    <figure className="miniCourbe">
      <figcaption>
        <strong>{p.nom}</strong>
        <b className={hors ? 'hors' : ''}>
          {nombre(v.at(-1), p.type)} {p.unite}
        </b>
      </figcaption>
      <svg
        viewBox={`0 0 ${L} ${H}`}
        role="img"
        aria-label={`${p.nom} : ${nombre(v.at(-1), p.type)} ${p.unite}${n ? `, d'habitude entre ${nombre(n.bas, p.type)} et ${nombre(n.haut, p.type)}` : ''}`}
      >
        {n && <rect x="0" width={L} y={y(n.haut)} height={y(n.bas) - y(n.haut)} rx="6" fill="#CFE7E3" />}
        <polyline
          points={v.map((z, i) => `${x(i)},${y(z)}`).join(' ')}
          fill="none"
          stroke="#0B3B40"
          strokeWidth="3"
          strokeLinejoin="round"
          strokeLinecap="round"
        />
        <circle
          cx={x(v.length - 1)}
          cy={y(v.at(-1))}
          r="7"
          fill={hors ? '#B03A0A' : '#0B5D5E'}
          stroke="#fff"
          strokeWidth="2.5"
        />
      </svg>
      <p className="ligne">
        <span>{jourCourt(p.points[0].jour)}</span>
        {n && (
          <span className="zone">
            {sienne} : {nombre(n.bas, p.type)} à {nombre(n.haut, p.type)}
          </span>
        )}
        <span>{jourCourt(p.points.at(-1).jour)}</span>
      </p>
    </figure>
  )
}
