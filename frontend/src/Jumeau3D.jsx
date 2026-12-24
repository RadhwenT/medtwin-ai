import { Component, useEffect, useMemo, useRef, useState } from 'react'
import { Canvas, useFrame, useLoader, useThree } from '@react-three/fiber'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js'
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js'
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js'
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js'
import { nombre } from './textes'
import arteresUrl from './assets/arteres.bin?url'
import bronchesUrl from './assets/bronches.bin?url'
import cerveauUrl from './assets/cerveau.bin?url'
import coeurUrl from './assets/coeur.bin?url'
import corpsUrl from './assets/corps.bin?url'
import digestifUrl from './assets/digestif.bin?url'
import osUrl from './assets/os.bin?url'
import poumonsUrl from './assets/poumons.bin?url'
import veinesUrl from './assets/veines.bin?url'

const BLEU = '#4FB6EE',
  CYAN = '#7FE3FF',
  ALERTE = '#FF6A1F'
// Le corps vient d'un modèle anatomique allégé, un fichier par organe (voir outils/corps3d.py).
export const URLS = [corpsUrl, coeurUrl, poumonsUrl, bronchesUrl, cerveauUrl, digestifUrl, osUrl, arteresUrl, veinesUrl]
const FOND = '#03111C'

/** Format maison : nombre de points, nombre de triangles, puis les points et les triangles. */
export function lireMaillage(octets) {
  const [n, t] = new Uint32Array(octets, 0, 2)
  const g = new THREE.BufferGeometry()
  g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(octets, 8, n * 3), 3))
  g.setIndex(new THREE.BufferAttribute(new Uint32Array(octets, 8 + n * 12, t * 3), 1))
  g.computeVertexNormals()
  return g
}
/** Charge les fichiers en octets, pas en texte. */
export class Chargeur extends THREE.FileLoader {
  constructor(m) {
    super(m)
    this.setResponseType('arraybuffer')
  }
}

// Partie du calcul faite par la carte graphique pour chaque point.
const SOMMET = `varying vec3 n; varying vec3 v; varying vec3 p;
  void main(){ p = position; vec4 m = modelViewMatrix * vec4(position, 1.); n = normalize(normalMatrix * normal); v = normalize(-m.xyz); gl_Position = projectionMatrix * m; }`

/** Matière hologramme : presque transparente de face, lumineuse sur les contours. */
export function hologramme({ couleur, bord = 1, fond = 0.05, finesse = 2, trame = 0 }) {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: {
      c: { value: new THREE.Color(couleur) },
      chaud: { value: new THREE.Color(ALERTE) },
      alerte: { value: 0 },
      fievre: { value: 0 },
      bord: { value: bord },
      fond: { value: fond },
      finesse: { value: finesse },
      trame: { value: trame },
      t: { value: 0 },
      montee: { value: 9 },
      eclat: { value: 1 },
    },
    vertexShader: SOMMET,
    fragmentShader: `varying vec3 n; varying vec3 v; varying vec3 p;
      uniform vec3 c, chaud; uniform float alerte, fievre, bord, fond, finesse, trame, t, montee, eclat;
      void main(){
        float f = pow(clamp(1. - abs(dot(normalize(n), normalize(v))), 0., 1.), finesse);
        float balayage = trame * (.5 + .5 * sin(p.y * 420.)) * .05 + trame * .22 * exp(-pow((p.y - mod(t * .28, 2.4) + .3) * 22., 2.));
        float z = max(alerte, fievre * smoothstep(1.05, 1.45, p.y));
        gl_FragColor = vec4(mix(c, chaud, z), 1.) * (f * bord + fond + balayage) * (1. + alerte * .5) * eclat * (1. - smoothstep(montee - .02, montee, p.y))
          + vec4(.35, .8, 1., 1.) * .55 * exp(-pow((p.y - montee) * 45., 2.));
      }`,
  })
}

/** Socle : anneaux, graduations et arcs. Il représente la balance, donc le poids. */
export const socle = () =>
  new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    blending: THREE.AdditiveBlending,
    uniforms: { t: { value: 0 }, onde: { value: -1 }, c: { value: new THREE.Color(CYAN) } },
    vertexShader:
      'varying vec2 u; void main(){ u = uv * 2. - 1.; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
    fragmentShader: `varying vec2 u; uniform float t, onde; uniform vec3 c;
    float anneau(float r, float x, float l){ return 1. - smoothstep(0., l, abs(r - x)); }
    void main(){
      float r = length(u), a = atan(u.y, u.x);
      float i = anneau(r, .70, .018) * 1.5 + anneau(r, .70, .09) * .3 + anneau(r, .5, .008) * .5 + anneau(r, .97, .007) * .5;
      i += step(.60, r) * step(r, .645) * step(.72, fract(a * 72. / 6.2832)) * .45;
      i += anneau(r, .85, .026) * step(.55, fract((a + t * .12) * 6. / 6.2832)) * .7;
      i += anneau(r, .40, .006) * step(.4, fract((a - t * .2) * 10. / 6.2832)) * .6;
      i += .16 * exp(-r * r * 9.);
      if (onde >= 0.) i += anneau(r, onde, .05) * (1. - onde) * 1.1;
      gl_FragColor = vec4(c, 1.) * i;
    }`,
  })
/** Lumière qui monte du socle. */
export const rayons = () =>
  new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    blending: THREE.AdditiveBlending,
    uniforms: { t: { value: 0 }, c: { value: new THREE.Color(BLEU) } },
    vertexShader:
      'varying vec2 u; void main(){ u = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
    fragmentShader: `varying vec2 u; uniform float t; uniform vec3 c;
    void main(){ float a = u.x * 6.2832;
      float s = .5 + .5 * sin(a * 9. + t * .2) * sin(a * 23. - t * .13);
      gl_FragColor = vec4(c, 1.) * pow(clamp(1. - u.y, 0., 1.), 2.4) * (.06 + .15 * s * s); }`,
  })
/** Anneaux qui tournent autour du corps. */
export const orbite = () =>
  new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    blending: THREE.AdditiveBlending,
    uniforms: { c: { value: new THREE.Color(BLEU) } },
    vertexShader:
      'varying vec2 u; void main(){ u = uv * 2. - 1.; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
    fragmentShader: `varying vec2 u; uniform vec3 c;
    void main(){ float r = length(u), a = atan(u.y, u.x);
      float i = (1. - smoothstep(0., .012, abs(r - .97))) * (.25 + .75 * step(.35, fract(a * 2. / 6.2832)));
      i += (1. - smoothstep(0., .007, abs(r - .91))) * step(.5, fract(a * 60. / 6.2832)) * .6;
      gl_FragColor = vec4(c, 1.) * i * .75; }`,
  })

// Où chaque ligne touche le corps, et de quel côté se place son panneau.
const ANCRES = {
  oxygene: { point: [-0.085, 1.3, 0.05], cote: 'gauche' },
  tension: { point: [-0.262, 1.15, 0.02], cote: 'gauche' },
  temperature: { point: [0.04, 1.7, 0.06], cote: 'droite' },
  frequence_cardiaque: { point: [0.045, 1.25, 0.08], cote: 'droite' },
  poids: { point: [0.3, 0, 0.25], cote: 'droite' },
}

/* Page de connexion : le jumeau se construit, présente ses mesures, puis se compare à sa normale. */
const VISITE = [
  { nom: 'Rythme cardiaque', organes: ['coeur'], point: [0.045, 1.25, 0.08] },
  { nom: 'Oxygène', organes: ['poumons', 'bronches'], point: [0.1, 1.32, 0.04] },
  { nom: 'Tension', organes: ['arteres'], point: [0.262, 1.15, 0.02] },
  { nom: 'Température', organes: ['cerveau'], point: [0.04, 1.7, 0.06] },
]
// Durées en secondes, puis écart entre les deux corps en mètres.
const CONSTRUCTION = 2.8,
  ETAPE = 2.6,
  COMPARAISON = 7.5,
  ECART = 0.34
// Va de 0 à 1 sans à-coup.
const doux = x => {
  const y = Math.min(1, Math.max(0, x))
  return y * y * (3 - 2 * y)
}

/** Toute la scène : organes, socle, lumière et mouvements. Un organe devient orange hors de sa normale. */
function Scene({ etats, bpm, surChoix, calme, grand, lignes, vitrine, legende }) {
  const fichiers = useLoader(Chargeur, URLS)
  const [gCorps, gCoeur, gPoumons, gBronches, gCerveau, gDigestif, gOs, gArteres, gVeines] = useMemo(
    () => fichiers.map(lireMaillage),
    [fichiers],
  )
  const m = useMemo(
    () => ({
      corps: hologramme({ couleur: BLEU, bord: 1.25, fond: 0.055, finesse: 1.9, trame: 1 }),
      coeur: hologramme({ couleur: '#FF9DB4', bord: 0.9, fond: 0.34, finesse: 1.4 }),
      poumons: hologramme({ couleur: '#8FD8FF', bord: 0.55, fond: 0.07, finesse: 1.7 }),
      bronches: hologramme({ couleur: '#FFB3C4', bord: 0.3, fond: 0.2 }),
      cerveau: hologramme({ couleur: '#9CC8FF', bord: 0.6, fond: 0.09, finesse: 1.3 }),
      digestif: hologramme({ couleur: '#5AA9E6', bord: 0.5, fond: 0.05, finesse: 1.6 }),
      os: hologramme({ couleur: '#A9DCFF', bord: 0.5, fond: 0.13, finesse: 1.3 }),
      arteres: hologramme({ couleur: '#FF5470', bord: 0.2, fond: 0.26 }),
      veines: hologramme({ couleur: '#3D7BFF', bord: 0.2, fond: 0.24 }),
      normale: hologramme({ couleur: CYAN, bord: 1.3, fond: 0.03, finesse: 2.4 }),
      socle: socle(),
      rayons: rayons(),
      orbite: orbite(),
    }),
    [],
  )
  const corps = useRef(),
    coeur = useRef(),
    poumons = useRef(),
    anneaux = useRef(),
    poussiere = useRef(),
    normale = useRef(),
    souris = useRef(0)
  const phase = useRef(0),
    temps = useRef(0),
    lent = useRef({ n: 0, somme: 0, halo: true })
  const { camera, gl, scene, size, invalidate } = useThree()
  const grains = useMemo(() => {
    const p = new Float32Array(270)
    for (let i = 0; i < 90; i++) {
      // répartition régulière, sans hasard
      const a = i * 2.399,
        r = 0.38 + 0.32 * ((i * 0.618) % 1)
      p.set([Math.cos(a) * r, 1.8 * ((i * 0.377) % 1), Math.sin(a) * r], i * 3)
    }
    return p
  }, [])
  const rendu = useMemo(() => {
    const c = new EffectComposer(gl, new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, samples: 4 }))
    c.addPass(new RenderPass(scene, camera))
    const halo = new UnrealBloomPass(new THREE.Vector2(256, 256), 0.5, 0.45, 0.3)
    c.addPass(halo)
    c.addPass(new OutputPass())
    c.halo = halo
    return c
  }, [gl, scene, camera])
  useEffect(() => {
    rendu.setPixelRatio(gl.getPixelRatio())
    rendu.setSize(size.width, size.height)
    invalidate()
  }, [rendu, size, gl, invalidate])
  useEffect(
    () => () => {
      rendu.passes.forEach(p => p.dispose?.())
      rendu.dispose()
    },
    [rendu],
  )

  const alerte = t => +(etats[t] === 'hausse' || etats[t] === 'baisse')
  useEffect(() => {
    m.coeur.uniforms.alerte.value = alerte('frequence_cardiaque')
    m.poumons.uniforms.alerte.value = m.bronches.uniforms.alerte.value = alerte('oxygene')
    m.arteres.uniforms.alerte.value = alerte('tension')
    m.corps.uniforms.fievre.value = alerte('temperature')
    m.socle.uniforms.c.value.set(alerte('poids') ? ALERTE : CYAN)
    m.rayons.uniforms.c.value.set(alerte('poids') ? '#B8430F' : BLEU)
    invalidate()
  })
  useEffect(() => {
    const c = new OrbitControls(camera, gl.domElement)
    c.target.set(0, 0.82, 0)
    Object.assign(c, {
      enablePan: false,
      enableZoom: false,
      enableDamping: false,
      minPolarAngle: 1.05,
      maxPolarAngle: 1.62,
    })
    c.addEventListener('change', invalidate)
    c.update()
    return () => c.dispose()
  }, [camera, gl, invalidate])
  useEffect(() => {
    // le corps et son socle tiennent toujours dans le cadre
    const ratio = size.width / size.height,
      h = vitrine ? 1.13 : 1.0,
      l = grand ? 0.85 : vitrine ? 0.8 : 0.5
    const tan = Math.tan((camera.fov * Math.PI) / 360)
    const d = Math.max(h / tan, l / (tan * ratio)) + 0.06
    const dir = camera.position
      .clone()
      .sub(new THREE.Vector3(0, 0.82, 0))
      .normalize()
    camera.position.copy(dir.multiplyScalar(d)).add(new THREE.Vector3(0, 0.82, 0))
    if (vitrine) camera.setViewOffset(size.width, size.height, -size.width * 0.18, 0, size.width, size.height)
    camera.updateProjectionMatrix()
    invalidate()
  }, [size, camera, grand, vitrine, invalidate])
  useEffect(() => {
    // sur la page de connexion, le jumeau suit la souris
    if (!vitrine) return
    const f = e => {
      souris.current = (e.clientX / innerWidth) * 2 - 1
    }
    addEventListener('pointermove', f)
    return () => removeEventListener('pointermove', f)
  }, [vitrine])

  const point = useMemo(() => new THREE.Vector3(), [])
  const placer = (nom, x, y, z, objet, opacite) => {
    const e = legende.current?.querySelector(`[data-legende="${nom}"]`)
    if (!e) return
    e.style.opacity = opacite
    if (opacite <= 0) return
    point.set(x, y, z).applyMatrix4(objet.matrixWorld).project(camera)
    e.style.transform = `translate(${((point.x + 1) / 2) * size.width}px, ${((1 - point.y) / 2) * size.height}px)`
  }
  const animer = (t, battement, dt) => {
    const montee = t < CONSTRUCTION ? -0.05 + doux(t / CONSTRUCTION) * 1.95 : 9
    const organes = ['corps', 'coeur', 'poumons', 'bronches', 'cerveau', 'digestif', 'os', 'arteres', 'veines']
    for (const x of organes) m[x].uniforms.montee.value = montee
    m.socle.uniforms.onde.value = battement
    const u = Math.max(0, t - CONSTRUCTION) % (VISITE.length * ETAPE + COMPARAISON)
    const i = t < CONSTRUCTION ? -1 : Math.floor(u / ETAPE),
      v = VISITE[i],
      dans = u - i * ETAPE
    const allume = v ? doux(dans / 0.4) * doux((ETAPE - dans) / 0.4) : 0
    for (const x of organes) {
      const cible = !v ? 1 : v.organes.includes(x) ? (x === 'coeur' ? 1.25 : 2.2) : 0.72
      m[x].uniforms.eclat.value += (cible - m[x].uniforms.eclat.value) * Math.min(1, dt * 6)
    }
    const w = u - VISITE.length * ETAPE // la comparaison : les deux corps s'écartent, puis se rejoignent
    const e = w > 0 ? doux(w / 1.4) * doux((COMPARAISON - w) / 1.4) : 0
    m.coeur.uniforms.alerte.value = w > 0 ? doux((w - 1.8) / 0.6) * doux((COMPARAISON - 1.2 - w) / 0.6) : 0
    corps.current.position.x = -ECART * e
    normale.current.position.x = ECART * e
    normale.current.visible = e > 0.01
    m.normale.uniforms.eclat.value = Math.min(1, e * 2)
    const angle = (Math.sin(t * 0.35) * 0.4 + souris.current * 0.5) * (1 - 0.6 * e)
    corps.current.rotation.y += (angle - corps.current.rotation.y) * Math.min(1, dt * 4)
    normale.current.rotation.y = corps.current.rotation.y
    corps.current.updateMatrixWorld()
    normale.current.updateMatrixWorld()
    VISITE.forEach((x, k) => placer(x.nom, ...x.point, corps.current, k === i ? allume : 0))
    placer('jour', 0, 1.84, 0, corps.current, doux((e - 0.7) / 0.3))
    placer('normale', 0, 1.84, 0, normale.current, doux((e - 0.7) / 0.3))
    placer('ecart', 0.045, 1.25, 0.08, corps.current, m.coeur.uniforms.alerte.value * doux((e - 0.7) / 0.3))
  }
  useFrame((_, brut) => {
    const dt = Math.min(brut, 0.1)
    if (!calme) {
      temps.current += dt
      // Un battement dure 60 / bpm secondes : le cœur bat au rythme mesuré.
      phase.current = (phase.current + (dt * (bpm || 60)) / 60) % 1
    }
    const t = temps.current,
      f = phase.current
    const s = calme ? 1 : 1 + 0.15 * Math.exp(-((f - 0.12) ** 2) / 0.004) + 0.08 * Math.exp(-((f - 0.34) ** 2) / 0.005)
    coeur.current.scale.setScalar(s)
    m.coeur.uniforms.fond.value = 0.28 + (s - 1) * 1.6
    const r = Math.sin(t * 1.6)
    poumons.current.scale.set(1 + 0.02 * r, 1, 1 + 0.04 * r)
    if (!vitrine || calme) corps.current.rotation.y = calme ? 0.3 : Math.sin(t * 0.3) * 0.6
    anneaux.current.children.forEach((x, i) => {
      x.rotation.z = t * (i % 2 ? -0.16 : 0.12) + i
    })
    poussiere.current.rotation.y = t * 0.05
    for (const x of [m.corps, m.socle, m.rayons]) x.uniforms.t.value = t
    if (vitrine && !calme) animer(t, f, dt)
    // Le halo se coupe tout seul si l'ordinateur ne suit pas.
    const l = lent.current
    if (!calme && l.halo && ++l.n > 30) {
      l.somme += brut
      if (l.n === 150) {
        if (l.somme / 120 > 1 / 24) {
          l.halo = false
          rendu.halo.enabled = false
        }
        l.n = 0
        l.somme = 0
      }
    }
    rendu.render()
    if (lignes?.current) {
      const cadre = lignes.current.getBoundingClientRect()
      for (const [type, a] of Object.entries(ANCRES)) {
        const trait = lignes.current.querySelector(`[data-ligne="${type}"]`),
          panneau = lignes.current.parentElement.querySelector(`[data-panneau="${type}"]`)
        if (!trait || !panneau) continue
        point.set(...a.point)
        if (type !== 'poids') point.applyMatrix4(corps.current.matrixWorld)
        point.project(camera)
        const x = ((point.x + 1) / 2) * cadre.width,
          y = ((1 - point.y) / 2) * cadre.height
        const b = panneau.getBoundingClientRect(),
          gauche = a.cote === 'gauche'
        const px = (gauche ? b.right : b.left) - cadre.left,
          py = b.top + b.height / 2 - cadre.top
        trait.firstChild.setAttribute('points', `${px},${py} ${px + (gauche ? 36 : -36)},${py} ${x},${y}`)
        trait.lastChild.setAttribute('cx', x)
        trait.lastChild.setAttribute('cy', y)
      }
    }
  }, 1)
  const clic = t =>
    vitrine
      ? { raycast: () => null }
      : {
          onClick: e => {
            e.stopPropagation()
            surChoix(t)
          },
          onPointerOver: () => {
            gl.domElement.style.cursor = 'pointer'
          },
          onPointerOut: () => {
            gl.domElement.style.cursor = 'grab'
          },
        }
  const C = [0.02, 1.268, 0.04],
    inerte = () => null
  return (
    <>
      <color attach="background" args={[FOND]} />
      <group ref={corps}>
        {[
          [gCorps, m.corps],
          [gOs, m.os],
          [gVeines, m.veines],
          [gArteres, m.arteres],
          [gBronches, m.bronches],
          [gCerveau, m.cerveau],
          [gDigestif, m.digestif],
        ].map(([g, x], i) => (
          <mesh key={i} geometry={g} material={x} raycast={inerte} />
        ))}
        <group position={C}>
          <group ref={coeur}>
            <mesh geometry={gCoeur} material={m.coeur} position={C.map(v => -v)} raycast={inerte} />
          </group>
        </group>
        <group position={[0, 1.28, 0]}>
          <group ref={poumons}>
            <mesh geometry={gPoumons} material={m.poumons} position={[0, -1.28, 0]} raycast={inerte} />
          </group>
        </group>
        {/* Zones de clic invisibles */}
        <mesh position={[0.02, 1.27, 0.06]} visible={false} {...clic('frequence_cardiaque')}>
          <sphereGeometry args={[0.062]} />
        </mesh>
        {[-1, 1].map(s => (
          <group key={s}>
            <mesh position={[0.085 * s, 1.28, 0]} visible={false} {...clic('oxygene')}>
              <boxGeometry args={[0.1, 0.24, 0.12]} />
            </mesh>
            <mesh position={[0.27 * s, 1.14, 0]} rotation={[0, 0, 0.3 * s]} visible={false} {...clic('tension')}>
              <boxGeometry args={[0.11, 0.5, 0.14]} />
            </mesh>
          </group>
        ))}
        <mesh position={[0, 1.67, 0]} visible={false} {...clic('temperature')}>
          <sphereGeometry args={[0.13]} />
        </mesh>
      </group>
      {vitrine && (
        <group ref={normale} visible={false}>
          <mesh geometry={gCorps} material={m.normale} raycast={inerte} />
        </group>
      )}
      <mesh position={[0, 0.002, 0]} rotation={[-Math.PI / 2, 0, 0]} material={m.socle} {...clic('poids')}>
        <planeGeometry args={[1.12, 1.12]} />
      </mesh>
      <mesh position={[0, 0.38, 0]} material={m.rayons} raycast={inerte}>
        <cylinderGeometry args={[0.6, 0.38, 0.76, 72, 1, true]} />
      </mesh>
      <group ref={anneaux}>
        {[
          [1.24, 0.42],
          [1.02, 0.47],
          [0.52, 0.41],
        ].map(([y, r]) => (
          <mesh key={y} position={[0, y, 0]} rotation={[-Math.PI / 2, 0, 0]} material={m.orbite} raycast={inerte}>
            <planeGeometry args={[r * 2, r * 2]} />
          </mesh>
        ))}
      </group>
      <points ref={poussiere} raycast={inerte}>
        <bufferGeometry>
          <bufferAttribute attach="attributes-position" args={[grains, 3]} />
        </bufferGeometry>
        <pointsMaterial
          size={0.006}
          color={CYAN}
          transparent
          opacity={0.7}
          depthWrite={false}
          blending={THREE.AdditiveBlending}
        />
      </points>
    </>
  )
}

/** Petite courbe d'un panneau : les vraies mesures du patient. */
function Mini({ points, normale, jour }) {
  const v = points.map(p => p.valeur),
    tous = normale ? [...v, normale.bas, normale.haut] : v
  const bas = Math.min(...tous),
    etendue = Math.max(...tous) - bas || 1
  const y = x => 32 - ((x - bas) / etendue) * 28
  return (
    <svg viewBox="0 0 130 36" preserveAspectRatio="none" aria-hidden="true">
      {normale && (
        <rect width="130" y={y(normale.haut)} height={y(normale.bas) - y(normale.haut)} fill="#7FE3FF" opacity=".18" />
      )}
      <polyline
        points={v.map((x, i) => `${v.length < 2 ? 0 : (i * 130) / (v.length - 1)},${y(x)}`).join(' ')}
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        vectorEffect="non-scaling-stroke"
      />
      <line
        x1={
          (Math.max(
            0,
            points.findLastIndex(p => p.jour <= jour),
          ) *
            130) /
          Math.max(1, v.length - 1)
        }
        x2={
          (Math.max(
            0,
            points.findLastIndex(p => p.jour <= jour),
          ) *
            130) /
          Math.max(1, v.length - 1)
        }
        y1="0"
        y2="36"
        stroke="#fff"
        strokeWidth="1.5"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  )
}

/** Plein écran : un panneau par mesure, relié à l'organe concerné. */
function Panneaux({ parametres, etats, valeurs, choix, surChoix, jour }) {
  return ['gauche', 'droite'].map(cote => (
    <div key={cote} className={'panneaux ' + cote}>
      {Object.entries(ANCRES)
        .filter(([t, a]) => a.cote === cote && valeurs[t] !== undefined)
        .map(([t]) => {
          const p = parametres.find(x => x.type === t),
            hors = ['hausse', 'baisse'].includes(etats[t])
          return (
            <button
              key={t}
              data-panneau={t}
              className={hors ? 'hors' : ''}
              aria-pressed={choix === t}
              onClick={() => surChoix(t)}
            >
              <span>{p.nom}</span>
              <strong>
                {nombre(valeurs[t], t)} {p.unite}
              </strong>
              <Mini points={p.points} normale={p.normale} jour={jour} />
              <small>
                {p.normale
                  ? `Sa normale : ${nombre(p.normale.bas, t)} à ${nombre(p.normale.haut, t)}`
                  : 'Normale en cours de calcul'}
              </small>
            </button>
          )
        })}
    </div>
  ))
}

/** Si la 3D échoue, le reste de la page continue de marcher. */
class Secours extends Component {
  state = { panne: false }
  static getDerivedStateFromError() {
    return { panne: true }
  }
  render() {
    return this.state.panne
      ? !this.props.muet && (
          <p className="secours3d">
            La vue 3D n'est pas disponible sur cet appareil. Les mesures restent lisibles à côté.
          </p>
        )
      : this.props.children
  }
}

/** Le jumeau numérique. `grand` : plein écran avec panneaux. `vitrine` : version animée de la connexion. */
export default function Jumeau3D(props) {
  const lignes = useRef(),
    legende = useRef()
  const [calme, setCalme] = useState(() => matchMedia('(prefers-reduced-motion: reduce)').matches)
  useEffect(() => {
    const q = matchMedia('(prefers-reduced-motion: reduce)'),
      f = () => setCalme(q.matches)
    q.addEventListener('change', f)
    return () => q.removeEventListener('change', f)
  }, [])
  return (
    <>
      <Secours muet={props.vitrine}>
        <Canvas
          aria-hidden="true"
          flat
          dpr={[1, 1.5]}
          frameloop={calme ? 'demand' : 'always'}
          camera={{ position: [0, 1.2, 3.4], fov: 32 }}
          style={{ cursor: 'grab' }}
        >
          <Scene {...props} calme={calme} lignes={props.grand ? lignes : null} legende={legende} />
        </Canvas>
      </Secours>
      {props.vitrine && (
        <div ref={legende} className="legendes" aria-hidden="true">
          {VISITE.map(v => (
            <span key={v.nom} data-legende={v.nom}>
              <b>{v.nom}</b>
            </span>
          ))}
          <span data-legende="ecart" className="hors">
            <b>Écart</b>
          </span>
          <span data-legende="jour" className="tete">
            <b>Aujourd'hui</b>
          </span>
          <span data-legende="normale" className="tete">
            <b>Sa normale</b>
          </span>
        </div>
      )}
      {props.grand && (
        <>
          <svg ref={lignes} className="lignes" aria-hidden="true">
            {Object.keys(ANCRES).map(t => (
              <g key={t} data-ligne={t} className={['hausse', 'baisse'].includes(props.etats[t]) ? 'hors' : ''}>
                <polyline />
                <circle r="4" />
              </g>
            ))}
          </svg>
          <Panneaux {...props} />
        </>
      )}
    </>
  )
}
