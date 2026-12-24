import { jourCourt, nombre } from './textes'

/** Une courbe face à la normale du patient. `simules` : valeurs prédites, tracées en pointillés. */
export default function Courbe({
  points,
  normale,
  unite,
  type,
  depuis,
  indice,
  simules = [],
  seuil,
  alerte,
  couleurSimulee = '#0B5D5E',
  etiquettes,
}) {
  const L = 720,
    H = 250,
    G = 14,
    D = 120,
    B = 34,
    T = 22
  const toutes = [...points.map(p => p.valeur), ...simules]
  const reperes = [...(normale ? [normale.bas, normale.haut] : []), ...(seuil ? [seuil] : [])]
  let min = Math.min(...toutes, ...reperes),
    max = Math.max(...toutes, ...reperes)
  const marge = (max - min || 1) * (seuil ? 0.1 : 0.18)
  min -= marge
  max += marge
  const n = points.length + simules.length
  const x = i => G + (n < 2 ? 0 : (i * (L - G - D)) / (n - 1))
  const y = v => T + ((max - v) / (max - min)) * (H - T - B)
  const trace = l => l.map(([i, v]) => `${x(i)},${y(v)}`).join(' ')
  const i = Math.min(indice ?? points.length - 1, points.length - 1)
  const actuel = points[i]
  const hors = normale && (actuel.valeur > normale.haut || actuel.valeur < normale.bas)
  const debut = depuis ? points.findIndex(p => p.jour === depuis) : -1
  const couleur = hors ? '#B03A0A' : '#10292C'
  const dernier = simules.length - 1
  // L'étiquette de la valeur évite celle de la normale.
  let yv = y(simules.length ? simules[dernier] : actuel.valeur) + 6
  const yn = normale ? (y(normale.bas) + y(normale.haut)) / 2 : 0
  if (normale && yv > yn - 26 && yv < yn + 40) yv = yn - 26
  const ys = seuil ? y(seuil) : 0
  if (seuil && Math.abs(yv - 6 - ys) < 22) yv = ys + (ys < H / 2 ? 30 : -18)
  const iAlerte = alerte ? points.findIndex(p => p.jour === alerte) : -1
  const resume =
    `De ${nombre(points[0].valeur, type)} à ${nombre(points.at(-1).valeur, type)} ${unite}` +
    (normale ? `, normale de ${nombre(normale.bas, type)} à ${nombre(normale.haut, type)}` : '')
  return (
    <svg className="courbe" viewBox={`0 0 ${L} ${H}`} role="img" aria-label={resume}>
      {normale && (
        <rect x={G} y={y(normale.haut)} width={L - G - D} height={y(normale.bas) - y(normale.haut)} fill="#BFE0D8" />
      )}
      {seuil && (
        <>
          <line x1={G} x2={L - D} y1={ys} y2={ys} stroke="#5B7375" strokeWidth="2" strokeDasharray="6 6" />
          <text x={L - D + 14} y={ys + 5}>
            Seuil fixe {seuil}
          </text>
        </>
      )}
      {iAlerte >= 0 && (
        <>
          <line x1={x(iAlerte)} x2={x(iAlerte)} y1={T + 8} y2={H - B} stroke="#B03A0A" strokeWidth="1.5" />
          <text
            x={x(iAlerte) - 8}
            y={seuil && ys < H / 2 ? ys + 26 : T + 26}
            textAnchor="end"
            fill="#B03A0A"
            fontWeight="700"
          >
            Alerte MedTwin, {jourCourt(alerte)}
          </text>
        </>
      )}
      <line x1={G} x2={L - D} y1={H - B} y2={H - B} stroke="#A9BDBD" />
      {simules.length > 0 && (
        <rect
          x={x(points.length - 1)}
          y={T - 12}
          width={L - D - x(points.length - 1)}
          height={H - B - T + 12}
          fill="#F7F3EA"
          opacity=".65"
        />
      )}
      <polyline
        points={trace(points.map((p, k) => [k, p.valeur]))}
        className="trait"
        stroke="#10292C"
        strokeWidth="3.5"
      />
      {debut >= 0 && (
        <polyline
          points={trace(points.map((p, k) => [k, p.valeur]).slice(Math.max(0, debut - 1)))}
          className="trait"
          stroke="#C2410C"
          strokeWidth="5"
        />
      )}
      {simules.length > 0 && (
        <polyline
          points={trace([[points.length - 1, points.at(-1).valeur], ...simules.map((v, k) => [points.length + k, v])])}
          className="trait"
          stroke={couleurSimulee}
          strokeWidth="5"
          strokeDasharray="2 11"
        />
      )}
      <circle cx={x(i)} cy={y(actuel.valeur)} r="7.5" fill={couleur} stroke="#fff" strokeWidth="2" />
      <text x={L - D + 14} y={yv} className="valeur" fill={simules.length ? couleurSimulee : couleur}>
        {nombre(simules.length ? simules[dernier] : actuel.valeur, type)} {unite}
      </text>
      {normale && (
        <>
          <text x={L - D + 14} y={yn + 2} fill="#0B5D5E" fontWeight="700">
            Sa normale
          </text>
          <text x={L - D + 14} y={yn + 19} fill="#0B5D5E">
            {nombre(normale.bas, type)} à {nombre(normale.haut, type)}
          </text>
        </>
      )}
      <text x={G} y={H - 10}>
        {etiquettes?.[0] ?? jourCourt(points[0].jour)}
      </text>
      <text x={L - D} y={H - 10} textAnchor="end">
        {etiquettes?.[1] ?? jourCourt(points.at(-1).jour)}
      </text>
    </svg>
  )
}
