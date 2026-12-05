/*
 * frontend/src/game/GameScene.tsx - the full-scale 3D island for the strategy game (#/game).
 *
 * 1 world unit = 1 tile; the 50x50 grid is centred on the origin (tile (x, y) spans [x-25, x-24] in world X/Z).
 * Buildings are clones of the PS_ASSET_* prototypes in proofstrike_battlefield.glb (our own Blender models), scaled to
 * their footprint, with a coloured pad and small procedural accents so every kind reads differently.
 * Draws what src/game/store.ts holds: the shown base, the placement ghost (green = valid, red = blocked), the selected
 * building's range, construction progress, and during a battle the troops (flyers in the air), heroes, guards, the
 * Siege Ram, shots, beams, spell rings, HP bars and rubble. Traps and Storm Coils stay hidden from attackers.
 * The scene drives the game clock: every frame it calls useGame.getState().tick(dt).
 */
import { Line, OrbitControls, useGLTF } from "@react-three/drei";
import { Canvas, useFrame, useThree, type ThreeEvent } from "@react-three/fiber";
import gsap from "gsap";
import { useEffect, useLayoutEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { BUILD_MAX, BUILD_MIN, DEF, GRID, HEROES, SIEGES, SPELL, TROOPS } from "./catalog";
import { canPlace, type Battle, type BTarget, type Building } from "./sim";
import { useGame } from "./store";

const BF = "/glb/proofstrike_battlefield.glb";
const H = GRID / 2;
const tileCentre = (x: number, y: number, size: number): [number, number] => [x - H + size / 2, y - H + size / 2];
// id -> battle target, rebuilt once per battle (buildings look themselves up every frame)
const targetIndex = new WeakMap<Battle, Map<string, BTarget>>();
const targetOf = (bt: Battle, id: string) => {
  let m = targetIndex.get(bt);
  if (!m) { m = new Map(bt.targets.map((t) => [t.id, t])); targetIndex.set(bt, m); }
  return m.get(id);
};

export default function GameScene({ onContextLost }: { onContextLost?: () => void }) {
  return (
    <Canvas
      dpr={1}
      gl={{ antialias: true, powerPreference: "high-performance" }}
      camera={{ fov: 42, near: 0.5, far: 800, position: [0, 190, 150] }}
      onCreated={({ gl }) => {
        gl.domElement.setAttribute("role", "img");
        gl.domElement.setAttribute("aria-label", "3D view of the strategy game island. Building, training and attacking are done with the buttons and panels on screen.");
        gl.toneMapping = THREE.ACESFilmicToneMapping;
        gl.outputColorSpace = THREE.SRGBColorSpace;
        gl.domElement.addEventListener("webglcontextlost", (e) => { e.preventDefault(); onContextLost?.(); });
      }}
    >
      <color attach="background" args={["#7FB8E8"]} />
      <fog attach="fog" args={["#7FB8E8", 160, 340]} />
      <hemisphereLight args={[0xdcefff, 0x4a5a3a, 1.4]} />
      {/* no real-time shadows: the GPU may be shared with a local AI model; buildings get a soft blob shadow instead */}
      <directionalLight position={[-28, 46, 22]} intensity={2.4} color={0xfff1dc} />
      <World />
    </Canvas>
  );
}

/* ------------------------------------------------------------------ world */

function World() {
  const bf = useGLTF(BF);
  const { camera } = useThree();
  const controls = useRef<any>(null);
  const viewing = useGame((s) => s.viewing);
  const battle = useGame((s) => s.battle);
  const player = useGame((s) => s.player.buildings);
  const rival = useGame((s) => s.rival?.buildings ?? null);
  const shown: Building[] = battle ? (battle.attacker === "player" ? rival ?? [] : player) : viewing === "player" ? player : rival ?? [];
  const showOwner = battle ? (battle.attacker === "player" ? "rival" : "player") : viewing;

  // prototypes: one per asset name, scaled so the footprint fits the building's tiles
  const protos = useMemo(() => {
    const out: Record<string, { obj: THREE.Object3D; ext: number }> = {};
    bf.scene.traverse((o) => {
      const m = /^PS_ASSET_(.+)$/.exec(o.name);
      if (!m || out[m[1]]) return;
      const c = o.clone(true);
      c.position.set(0, 0, 0);
      c.rotation.set(0, 0, 0);
      c.scale.set(1, 1, 1);
      c.visible = true;
      c.traverse((k: any) => {
        k.visible = true;
        if (k.isMesh) { k.castShadow = false; k.receiveShadow = false; }
      });
      c.updateMatrixWorld(true);
      const box = new THREE.Box3().setFromObject(c);
      const size = box.getSize(new THREE.Vector3());
      c.position.y = -box.min.y;
      c.position.x = -(box.min.x + box.max.x) / 2;
      c.position.z = -(box.min.z + box.max.z) / 2;
      const g = new THREE.Group();
      g.add(c);
      out[m[1]] = { obj: g, ext: Math.max(size.x, size.z, 1e-3) };
    });
    return out;
  }, [bf.scene]);

  // cinematic arrival: drop from high above onto the island, then hand the camera to the orbit controls
  useEffect(() => {
    const c = controls.current;
    camera.position.set(0, 190, 150);
    if (c) { c.target.set(0, 0, 0); c.update(); }
    const tw = gsap.to(camera.position, { x: 0, y: 56, z: 50, duration: matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 2.4, ease: "power3.out", onUpdate: () => c?.update() });
    return () => { tw.kill(); };
  }, [camera]);

  // game clock
  useFrame((_, dt) => useGame.getState().tick(Math.min(dt, 0.1)));

  return (
    <>
      <Island />
      <Ground />
      {shown.filter((b) => b.kind !== "wall").map((b) => (
        <BuildingView key={`${showOwner}-${b.id}`} b={b} proto={protos[DEF[b.kind].asset]} owner={showOwner} />
      ))}
      <Walls walls={shown} owner={showOwner} />
      <CamQuat />
      <Ghost protos={protos} />
      <SelectionRange />
      <DeployZone />
      <Troops />
      <Shots />
      <SpellRings />
      <OrbitControls ref={controls} makeDefault enableDamping maxPolarAngle={Math.PI * 0.42} minDistance={12} maxDistance={120}
        screenSpacePanning={false} />
    </>
  );
}

/** Island body, water, beach and a ring of trees outside the playable grid (decoration only). */
function Island() {
  const trees = useMemo(() => {
    const out: [number, number, number][] = [];
    let s = 7;
    const rnd = () => ((s = (s * 16807) % 2147483647) / 2147483647);
    for (let i = 0; i < 120; i++) {
      const a = rnd() * Math.PI * 2;
      const r = 36.5 + rnd() * 4;
      out.push([Math.cos(a) * r, Math.sin(a) * r, 0.7 + rnd() * 0.8]);
    }
    return out;
  }, []);
  return (
    <group>
      <mesh position={[0, -40, 0]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <planeGeometry args={[800, 800]} />
        <meshStandardMaterial color="#2E7FB8" roughness={0.35} metalness={0.1} />
      </mesh>
      <mesh position={[0, -3.2, 0]}>
        <cylinderGeometry args={[41.5, 46, 6, 64]} />
        <meshStandardMaterial color="#8A6B48" roughness={1} />
      </mesh>
      <mesh position={[0, -0.25, 0]} receiveShadow>
        <cylinderGeometry args={[42, 42, 0.5, 72]} />
        <meshStandardMaterial color="#5E9A3A" roughness={1} />
      </mesh>
      <mesh position={[0, -6.4, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[45, 54, 72]} />
        <meshStandardMaterial color="#E6D29A" roughness={1} />
      </mesh>
      <Trees trees={trees} />
    </group>
  );
}

function Trees({ trees }: { trees: [number, number, number][] }) {
  const trunk = useRef<THREE.InstancedMesh>(null);
  const crown = useRef<THREE.InstancedMesh>(null);
  useLayoutEffect(() => {
    const c = new THREE.Color();
    trees.forEach(([x, z, k], i) => {
      dummy.position.set(x, 0.6 * k, z); dummy.scale.setScalar(k); dummy.quaternion.identity(); dummy.updateMatrix();
      trunk.current!.setMatrixAt(i, dummy.matrix);
      dummy.position.set(x, 2 * k, z); dummy.updateMatrix();
      crown.current!.setMatrixAt(i, dummy.matrix);
      crown.current!.setColorAt(i, c.set(i % 3 ? "#2F7A3A" : "#3D8F45"));
    });
    trunk.current!.instanceMatrix.needsUpdate = true;
    crown.current!.instanceMatrix.needsUpdate = true;
  }, [trees]);
  return (
    <>
      <instancedMesh ref={trunk} args={[undefined, undefined, trees.length]}>
        <cylinderGeometry args={[0.18, 0.24, 1.2, 6]} />
        <meshStandardMaterial color="#6B4A2E" />
      </instancedMesh>
      <instancedMesh ref={crown} args={[undefined, undefined, trees.length]}>
        <coneGeometry args={[1, 2.4, 7]} />
        <meshStandardMaterial />
      </instancedMesh>
    </>
  );
}

/** Walls as two instanced meshes (block + merlon): one draw call each however many walls there are. Adjacent
 * blocks fill whole tiles, so neighbouring walls join into a continuous wall. Broken walls vanish in battle. */
function Walls({ walls: all, owner }: { walls: Building[]; owner: "player" | "rival" }) {
  const walls = useMemo(() => all.filter((b) => b.kind === "wall"), [all]);
  const block = useRef<THREE.InstancedMesh>(null);
  const cap = useRef<THREE.InstancedMesh>(null);
  const selected = useGame((s) => s.selected);
  const n = Math.max(walls.length, 1);
  useFrame(() => {
    const bt = useGame.getState().battle;
    walls.forEach((w, i) => {
      const gone = !!(bt && targetOf(bt, w.id)?.dead);
      const [x, z] = tileCentre(w.x, w.y, 1);
      const lv = 1 + (w.level - 1) * 0.18;
      dummy.quaternion.identity();
      dummy.position.set(x, gone ? -5 : 0.55 * lv, z);
      dummy.scale.set(1, lv, 1);
      dummy.updateMatrix();
      block.current?.setMatrixAt(i, dummy.matrix);
      dummy.position.set(x, gone ? -5 : 1.1 * lv + 0.2, z);
      dummy.scale.setScalar(1);
      dummy.updateMatrix();
      cap.current?.setMatrixAt(i, dummy.matrix);
    });
    for (const m of [block.current, cap.current]) {
      if (!m) continue;
      m.count = walls.length;
      m.instanceMatrix.needsUpdate = true;
    }
  });
  const sel = walls.find((w) => w.id === selected);
  const pick = (e: ThreeEvent<MouseEvent>) => {
    const s = useGame.getState();
    if (s.battle || s.placing || owner !== "player" || e.delta > 6 || e.instanceId === undefined) return;
    e.stopPropagation();
    s.select(walls[e.instanceId].id);
  };
  const col = (lv: number) => ["#8E8A82", "#B8A27A", "#C9CED8", "#8FA3BF", "#E8B23A"][lv - 1] ?? "#FFFFFF";
  return (
    <>
      <instancedMesh key={`b${n}`} ref={block} args={[undefined, undefined, n]} onClick={pick} frustumCulled={false}>
        <boxGeometry args={[1, 1.1, 1]} />
        <meshStandardMaterial color="#8E8A82" roughness={0.9} />
      </instancedMesh>
      <instancedMesh key={`c${n}`} ref={cap} args={[undefined, undefined, n]} onClick={pick} frustumCulled={false}>
        <boxGeometry args={[0.5, 0.4, 0.5]} />
        <meshStandardMaterial color="#6F6B64" roughness={0.9} />
      </instancedMesh>
      {sel && (
        <mesh position={[sel.x - H + 0.5, 0.06, sel.y - H + 0.5]} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[0.7, 0.85, 32]} />
          <meshBasicMaterial color={col(3)} toneMapped={false} />
        </mesh>
      )}
    </>
  );
}

/** The 40x40 playfield: checkered grass with a lighter deployment ring. Pointer events here drive placement and
 * troop deployment. */
function Ground() {
  const tex = useMemo(() => {
    const c = document.createElement("canvas");
    c.width = c.height = GRID * 8;
    const g = c.getContext("2d")!;
    for (let y = 0; y < GRID; y++)
      for (let x = 0; x < GRID; x++) {
        const ring = x < BUILD_MIN || y < BUILD_MIN || x >= BUILD_MAX || y >= BUILD_MAX;
        const odd = (x + y) % 2;
        g.fillStyle = ring ? (odd ? "#8CB860" : "#86B05A") : odd ? "#6FAE44" : "#69A640";
        g.fillRect(x * 8, y * 8, 8, 8);
      }
    const t = new THREE.CanvasTexture(c);
    t.magFilter = THREE.NearestFilter;
    t.colorSpace = THREE.SRGBColorSpace;
    return t;
  }, []);
  const down = useRef<{ x: number; y: number; t: number; streaming: boolean } | null>(null);
  const hoverPt = useRef<[number, number] | null>(null);
  const acc = useRef(0);

  // clicks on the island rim just outside the grid count as the nearest edge tile, so the deploy ring is easy to hit
  const toTile = (e: ThreeEvent<PointerEvent | MouseEvent>): [number, number] => [
    Math.min(GRID - 0.3, Math.max(0.3, e.point.x + H)), Math.min(GRID - 0.3, Math.max(0.3, e.point.z + H)),
  ];

  // holding the pointer still during your attack keeps deploying the picked troop
  useFrame((_, dt) => {
    const d = down.current;
    const s = useGame.getState();
    if (!d || !s.battle || s.battle.attacker !== "player" || !hoverPt.current || SPELL[s.pick]) return;
    if (!d.streaming && performance.now() - d.t > 350) d.streaming = true;
    if (!d.streaming) return;
    acc.current += dt;
    while (acc.current > 0.14) {
      acc.current -= 0.14;
      s.deployAt(hoverPt.current[0], hoverPt.current[1]);
    }
  });

  return (
    <mesh
      rotation={[-Math.PI / 2, 0, 0]}
      position={[0, 0.01, 0]}
      onPointerMove={(e) => {
        const [fx, fy] = toTile(e);
        hoverPt.current = [fx, fy];
        if (down.current && Math.hypot(e.clientX - down.current.x, e.clientY - down.current.y) > 6) down.current = null;
        const s = useGame.getState();
        if (s.placing) {
          const size = DEF[s.placing.kind].size;
          const t: [number, number] = [Math.round(fx - size / 2), Math.round(fy - size / 2)];
          const h = s.hover;
          if (!h || h[0] !== t[0] || h[1] !== t[1]) s.setHover(t);
        }
      }}
      onPointerDown={(e) => { down.current = { x: e.clientX, y: e.clientY, t: performance.now(), streaming: false }; acc.current = 0; }}
      onPointerUp={() => { down.current = null; }}
      onPointerLeave={() => { down.current = null; hoverPt.current = null; }}
      onClick={(e) => {
        if (e.delta > 6) return;
        const s = useGame.getState();
        const [fx, fy] = toTile(e);
        if (s.battle) {
          if (s.battle.attacker === "player") s.deployAt(fx, fy);
          return;
        }
        if (s.placing) {
          const size = DEF[s.placing.kind].size;
          s.confirmPlace(Math.round(fx - size / 2), Math.round(fy - size / 2));
          return;
        }
        s.select(null);
      }}
    >
      <planeGeometry args={[GRID + 12, GRID + 12]} />
      <meshBasicMaterial transparent opacity={0} depthWrite={false} />
      <mesh position={[0, 0, 0.005]} receiveShadow raycast={() => null}>
        <planeGeometry args={[GRID, GRID]} />
        <meshStandardMaterial map={tex} roughness={1} />
      </mesh>
    </mesh>
  );
}

/* ------------------------------------------------------------------ buildings */

/** Procedural accents that tell the generic prototypes apart (and mark level with small pips). */
function Accent({ kind, size, level }: { kind: string; size: number; level: number }) {
  const d = DEF[kind];
  const col = d.color;
  const top = size * 0.55;
  const mat = <meshStandardMaterial color={col} emissive={col} emissiveIntensity={0.25} roughness={0.5} />;
  let deco: React.ReactNode = null;
  if (kind === "mine") deco = <mesh position={[0, top, 0]} castShadow><coneGeometry args={[size * 0.22, size * 0.3, 8]} />{mat}</mesh>;
  else if (kind === "well") deco = <mesh position={[0, top, 0]} castShadow><cylinderGeometry args={[size * 0.18, size * 0.18, size * 0.3, 16]} />{mat}</mesh>;
  else if (kind === "vault") deco = <mesh position={[0, top, 0]} castShadow><boxGeometry args={[size * 0.4, size * 0.22, size * 0.4]} />{mat}</mesh>;
  else if (kind === "tank") deco = <mesh position={[0, top, 0]} castShadow><sphereGeometry args={[size * 0.2, 16, 12]} />{mat}</mesh>;
  else if (kind === "barracks")
    deco = (
      <group position={[size * 0.3, 0, size * 0.3]}>
        <mesh position={[0, size * 0.5, 0]}><cylinderGeometry args={[0.04, 0.04, size, 6]} /><meshStandardMaterial color="#ddd" /></mesh>
        <mesh position={[0.3, size * 0.85, 0]}><boxGeometry args={[0.6, 0.35, 0.03]} />{mat}</mesh>
      </group>
    );
  else if (kind === "camp")
    deco = <mesh position={[0, 0.15, 0]} rotation={[-Math.PI / 2, 0, 0]}><torusGeometry args={[size * 0.18, 0.08, 6, 20]} />{mat}</mesh>;
  else if (kind === "mortar") deco = <mesh position={[0, top, 0]} rotation={[0.5, 0, 0]} castShadow><cylinderGeometry args={[0.3, 0.42, 0.9, 12]} />{mat}</mesh>;
  else if (kind === "spire") deco = <mesh position={[0, size * 0.95, 0]}><octahedronGeometry args={[size * 0.18]} />{mat}</mesh>;
  else if (kind === "coil")
    deco = (
      <group>
        <mesh position={[0, size * 0.55, 0]}><torusGeometry args={[size * 0.18, 0.07, 8, 20]} />{mat}</mesh>
        <mesh position={[0, size * 0.85, 0]}><sphereGeometry args={[size * 0.12, 12, 10]} /><meshBasicMaterial color={col} toneMapped={false} /></mesh>
      </group>
    );
  else if (kind === "ballista") deco = <mesh position={[0, top + 0.2, 0]} rotation={[0, 0, Math.PI / 2]}><cylinderGeometry args={[0.08, 0.08, size * 0.8, 6]} />{mat}</mesh>;
  else if (kind === "artillery")
    deco = (
      <group position={[0, size * 0.45, 0]}>
        <mesh rotation={[0.7, 0, 0]}><cylinderGeometry args={[0.35, 0.5, size * 0.6, 12]} />{mat}</mesh>
        <mesh position={[0, -0.2, 0]}><cylinderGeometry args={[size * 0.32, size * 0.36, 0.4, 16]} /><meshStandardMaterial color="#4A4F5A" /></mesh>
      </group>
    );
  else if (kind === "drill") deco = <mesh position={[0, top, 0]}><coneGeometry args={[size * 0.16, size * 0.5, 6]} />{mat}</mesh>;
  else if (kind === "duskvault") deco = <mesh position={[0, top, 0]}><dodecahedronGeometry args={[size * 0.2]} />{mat}</mesh>;
  else if (kind === "hut") deco = <mesh position={[0, top, 0]} rotation={[0, Math.PI / 4, 0]}><coneGeometry args={[size * 0.4, size * 0.35, 4]} />{mat}</mesh>;
  else if (kind === "forge") deco = <mesh position={[0, top, 0]}><icosahedronGeometry args={[size * 0.16]} />{mat}</mesh>;
  else if (kind === "lab") deco = <mesh position={[0, top, 0]}><cylinderGeometry args={[size * 0.06, size * 0.2, size * 0.35, 10]} />{mat}</mesh>;
  else if (kind === "keep") deco = <mesh position={[0, top, 0]}><boxGeometry args={[size * 0.5, size * 0.3, size * 0.5]} />{mat}</mesh>;
  else if (kind === "altar" || kind === "altar2")
    deco = <mesh position={[0, top + 0.1, 0]}><torusKnotGeometry args={[size * 0.12, 0.05, 40, 6]} />{mat}</mesh>;
  else if (kind === "yard") deco = <mesh position={[0, top, 0]}><boxGeometry args={[size * 0.6, size * 0.18, size * 0.3]} />{mat}</mesh>;
  return (
    <>
      {deco}
      {d.cat !== "wall" && d.cat !== "trap" && Array.from({ length: level }, (_, i) => (
        <mesh key={i} position={[-size / 2 + 0.35 + i * 0.32, 0.08, size / 2 - 0.3]}>
          <boxGeometry args={[0.22, 0.12, 0.22]} />
          <meshBasicMaterial color="#FFD25A" toneMapped={false} />
        </mesh>
      ))}
    </>
  );
}

function BuildingView({ b, proto, owner }: { b: Building; proto?: { obj: THREE.Object3D; ext: number }; owner: "player" | "rival" }) {
  const d = DEF[b.kind];
  const [cx, cz] = tileCentre(b.x, b.y, d.size);
  const selected = useGame((s) => s.selected === b.id);
  const isTrap = d.cat === "trap";
  const hides = isTrap || !!d.hidden;
  const model = useMemo(() => {
    if (!proto) return null;
    const c = proto.obj.clone(true);
    const k = (d.size * (b.kind === "wall" ? 1.0 : 0.86)) / proto.ext;
    c.scale.setScalar(k * (1 + (b.level - 1) * 0.06));
    return c;
  }, [proto, d.size, b.kind, b.level]);

  const root = useRef<THREE.Group>(null);
  const modelRef = useRef<THREE.Group>(null);
  const scaffold = useRef<THREE.Mesh>(null);
  const bar = useRef<THREE.Group>(null);
  const barFill = useRef<THREE.Mesh>(null);
  const rubble = useRef<THREE.Mesh>(null);

  // construction progress, battle HP / destruction, trap visibility - read straight from the store every frame
  useFrame(() => {
    const s = useGame.getState();
    const bt = s.battle;
    const tgt = bt ? targetOf(bt, b.id) : undefined;
    const building = !bt && s.now < b.readyAt;
    const dead = !!tgt?.dead;
    // traps and Storm Coils: the attacker (and you, scouting the opponent) only sees them once revealed
    const hiddenTrap = hides && ((bt && bt.attacker === "player" && !tgt?.revealed) || (!bt && owner === "rival"));
    if (modelRef.current) modelRef.current.visible = !dead && !hiddenTrap;
    if (rubble.current) rubble.current.visible = dead && !isTrap;
    if (scaffold.current) scaffold.current.visible = building;
    const frac = building ? Math.min(1, (s.now - b.buildStart) / Math.max(0.01, b.readyAt - b.buildStart))
      : tgt && !dead && tgt.hp < tgt.maxHp ? tgt.hp / tgt.maxHp : -1;
    if (bar.current) bar.current.visible = frac >= 0 && b.kind !== "wall";
    if (barFill.current && frac >= 0) {
      barFill.current.scale.x = Math.max(0.001, frac);
      barFill.current.position.x = -(1 - frac) * d.size * 0.4;
      (barFill.current.material as THREE.MeshBasicMaterial).color.set(building ? "#4FD1FF" : frac > 0.5 ? "#3EE68A" : frac > 0.25 ? "#FFB020" : "#FF4D5E");
    }
    if (bar.current?.visible) bar.current.quaternion.copy(camQuat);
  });

  return (
    <group
      ref={root}
      position={[cx, 0, cz]}
      onClick={(e) => {
        const s = useGame.getState();
        if (s.battle || s.placing || owner !== "player" || e.delta > 6) return;
        e.stopPropagation();
        s.select(b.id);
      }}
      onPointerOver={(e) => { if (owner === "player" && !useGame.getState().battle) { e.stopPropagation(); document.body.style.cursor = "pointer"; } }}
      onPointerOut={() => { document.body.style.cursor = ""; }}
    >
      <group ref={modelRef}>
        {b.kind !== "wall" && !isTrap && (
          <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0.35, 0.025, 0.35]}>
            <circleGeometry args={[d.size * 0.62, 24]} />
            <meshBasicMaterial color="#000" transparent opacity={0.22} depthWrite={false} />
          </mesh>
        )}
        {b.kind !== "wall" && !isTrap && (
          <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.03, 0]}>
            <planeGeometry args={[d.size - 0.12, d.size - 0.12]} />
            <meshStandardMaterial color={selected ? "#FFFFFF" : "#B49A6A"} roughness={1} />
          </mesh>
        )}
        {model ? <group rotation={[0, (b.rot * Math.PI) / 2, 0]}><primitive object={model} /></group> : isTrap ? (
          b.kind === "skymine" ? <mesh position={[0, 0.5, 0]}><octahedronGeometry args={[0.28]} /><meshStandardMaterial color={d.color} emissive={d.color} emissiveIntensity={0.5} /></mesh>
            : b.kind === "barrel" ? <mesh position={[0, 0.25, 0]}><cylinderGeometry args={[0.3, 0.3, 0.5, 10]} /><meshStandardMaterial color={d.color} emissive={d.color} emissiveIntensity={0.3} /></mesh>
              : <mesh position={[0, 0.12, 0]}><coneGeometry args={[0.32, 0.3, 4]} /><meshStandardMaterial color={d.color} emissive={d.color} emissiveIntensity={0.4} /></mesh>
        ) : null}
        <Accent kind={b.kind} size={d.size} level={b.level} />
        {selected && (
          <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.05, 0]}>
            <ringGeometry args={[d.size * 0.62, d.size * 0.7, 48]} />
            <meshBasicMaterial color="#FFFFFF" toneMapped={false} />
          </mesh>
        )}
      </group>
      <mesh ref={rubble} visible={false} position={[0, 0.12, 0]}>
        <boxGeometry args={[d.size * 0.8, 0.24, d.size * 0.8]} />
        <meshStandardMaterial color="#4A4038" roughness={1} />
      </mesh>
      <mesh ref={scaffold} visible={false} position={[0, d.size * 0.45, 0]}>
        <boxGeometry args={[d.size * 0.92, d.size * 0.9, d.size * 0.92]} />
        <meshBasicMaterial color="#FFC94D" wireframe transparent opacity={0.7} />
      </mesh>
      <group ref={bar} visible={false} position={[0, d.size * 0.9 + 0.8, 0]}>
        <mesh><planeGeometry args={[d.size * 0.8 + 0.08, 0.26]} /><meshBasicMaterial color="#111" /></mesh>
        <mesh ref={barFill} position={[0, 0, 0.01]}><planeGeometry args={[d.size * 0.8, 0.18]} /><meshBasicMaterial color="#3EE68A" toneMapped={false} /></mesh>
      </group>
    </group>
  );
}

// shared camera orientation for billboards (updated once per frame)
const camQuat = new THREE.Quaternion();
function CamQuat() {
  useFrame(({ camera }) => camQuat.copy(camera.quaternion));
  return null;
}

/* ------------------------------------------------------------------ ghost + selection */

function Ghost({ protos }: { protos: Record<string, { obj: THREE.Object3D; ext: number }> }) {
  const placing = useGame((s) => s.placing);
  const hover = useGame((s) => s.hover);
  const player = useGame((s) => s.player);
  const valid = useMemo(() => {
    if (!placing || !hover) return false;
    return canPlace(player, placing.kind, hover[0], hover[1], placing.moveId).ok;
  }, [placing, hover, player]);
  const model = useMemo(() => {
    if (!placing) return null;
    const p = protos[DEF[placing.kind].asset];
    if (!p) return null;
    const c = p.obj.clone(true);
    c.scale.setScalar((DEF[placing.kind].size * (placing.kind === "wall" ? 1 : 0.86)) / p.ext);
    const m = new THREE.MeshBasicMaterial({ color: "#3EE68A", transparent: true, opacity: 0.55, depthWrite: false });
    c.traverse((o: any) => { if (o.isMesh) { o.material = m; o.castShadow = false; } });
    c.userData.mat = m;
    return c;
  }, [placing, protos]);
  useEffect(() => {
    if (model) (model.userData.mat as THREE.MeshBasicMaterial).color.set(valid ? "#3EE68A" : "#FF4D5E");
  }, [model, valid]);
  if (!placing || !hover) return null;
  const d = DEF[placing.kind];
  const [cx, cz] = tileCentre(hover[0], hover[1], d.size);
  const col = valid ? "#3EE68A" : "#FF4D5E";
  return (
    <group position={[cx, 0, cz]}>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.06, 0]}>
        <planeGeometry args={[d.size, d.size]} />
        <meshBasicMaterial color={col} transparent opacity={0.45} depthWrite={false} toneMapped={false} />
      </mesh>
      {model && <group rotation={[0, (placing.rot * Math.PI) / 2, 0]}><primitive object={model} /></group>}
      {d.range && <RangeRing r={d.range + d.size / 2} min={d.minRange} color={col} />}
    </group>
  );
}

function RangeRing({ r, min, color }: { r: number; min?: number; color: string }) {
  const pts = useMemo(() => circle(r), [r]);
  const minPts = useMemo(() => (min ? circle(min, 48) : null), [min]);
  return (
    <group position={[0, 0.08, 0]}>
      <mesh rotation={[-Math.PI / 2, 0, 0]}>
        <circleGeometry args={[r, 64]} />
        <meshBasicMaterial color={color} transparent opacity={0.08} depthWrite={false} />
      </mesh>
      <Line points={pts} color={color} lineWidth={2} />
      {minPts && <Line points={minPts} color={color} lineWidth={1} dashed dashSize={0.4} gapSize={0.3} />}
    </group>
  );
}

function circle(r: number, n = 96): THREE.Vector3[] {
  return Array.from({ length: n + 1 }, (_, i) => {
    const a = (i / n) * Math.PI * 2;
    return new THREE.Vector3(Math.cos(a) * r, 0, Math.sin(a) * r);
  });
}

function SelectionRange() {
  const sel = useGame((s) => (s.selected ? s.player.buildings.find((b) => b.id === s.selected) ?? null : null));
  if (!sel) return null;
  const d = DEF[sel.kind];
  if (!d.range) return null;
  const [cx, cz] = tileCentre(sel.x, sel.y, d.size);
  return (
    <group position={[cx, 0, cz]}>
      <RangeRing r={d.range + d.size / 2} min={d.minRange} color="#FFFFFF" />
    </group>
  );
}

/** Green overlay on the outer ring while you are the attacker: the only tiles you may deploy on. */
function DeployZone() {
  const mine = useGame((s) => !!s.battle && s.battle.attacker === "player" && !s.battle.over);
  const geo = useMemo(() => {
    const shape = new THREE.Shape([new THREE.Vector2(-H, -H), new THREE.Vector2(H, -H), new THREE.Vector2(H, H), new THREE.Vector2(-H, H)]);
    const k = H - BUILD_MIN;
    shape.holes.push(new THREE.Path([new THREE.Vector2(-k, -k), new THREE.Vector2(-k, k), new THREE.Vector2(k, k), new THREE.Vector2(k, -k)]));
    return new THREE.ShapeGeometry(shape);
  }, []);
  if (!mine) return null;
  return (
    <mesh geometry={geo} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.04, 0]}>
      <meshBasicMaterial color="#5CFF9A" transparent opacity={0.45} depthWrite={false} toneMapped={false} />
    </mesh>
  );
}

/* ------------------------------------------------------------------ troops + shots */

const MAX_TROOPS = 220;
const dummy = new THREE.Object3D();

/** One instanced mesh per unit kind (and for the Ally Keep's guards): body + head + HP bar, positions copied from the
 * battle every frame. Flying units float above the buildings. */
function Troops() {
  return (
    <>
      {[...TROOPS, ...HEROES, ...SIEGES].map((t) => <TroopKind key={t.kind} kind={t.kind} side="atk" color={t.color} scale={t.scale} air={t.air} />)}
      <TroopKind kind="brute" side="def" color="#B49A6A" scale={0.42} air={false} />
      <TroopKind kind="ranger" side="def" color="#8C7A55" scale={0.36} air={false} />
    </>
  );
}

function TroopKind({ kind, side, color, scale: k, air }: { kind: string; side: "atk" | "def"; color: string; scale: number; air: boolean }) {
  const body = useRef<THREE.InstancedMesh>(null);
  const head = useRef<THREE.InstancedMesh>(null);
  const hp = useRef<THREE.InstancedMesh>(null);
  useFrame(({ clock }) => {
    const bt = useGame.getState().battle;
    let n = 0;
    const t = clock.getElapsedTime();
    if (bt) {
      for (const tr of bt.units) {
        if (tr.dead || tr.kind !== kind || tr.side !== side || n >= MAX_TROOPS) continue;
        const x = tr.x - H, z = tr.y - H;
        const veiled = tr.invisibleUntil > bt.time;
        const scale = k * 1.5 * (veiled ? 0.6 : 1);
        const lift = air ? 4.5 + Math.sin(t * 2 + tr.id) * 0.3 : 0;
        const bob = Math.abs(Math.sin(t * 9 + tr.id)) * 0.12 * scale;
        dummy.position.set(x, lift + scale * 1.1 + bob, z);
        dummy.scale.setScalar(scale);
        dummy.rotation.set(0, 0, 0);
        dummy.updateMatrix();
        body.current!.setMatrixAt(n, dummy.matrix);
        dummy.position.y = lift + scale * 2.35 + bob;
        dummy.updateMatrix();
        head.current!.setMatrixAt(n, dummy.matrix);
        const f = tr.hp / tr.maxHp;
        dummy.position.set(x - (1 - f) * 0.4 * Math.max(scale, 0.5), lift + scale * 3.2 + 0.3, z);
        dummy.scale.set(Math.max(f, 0.01) * Math.max(scale, 0.5), 1, 1);
        dummy.quaternion.copy(camQuat);
        dummy.updateMatrix();
        hp.current!.setMatrixAt(n, dummy.matrix);
        n++;
      }
    }
    for (const m of [body.current, head.current, hp.current]) {
      if (!m) continue;
      m.count = n;
      m.instanceMatrix.needsUpdate = true;
    }
  });
  return (
    <>
      <instancedMesh ref={body} args={[undefined, undefined, MAX_TROOPS]} castShadow frustumCulled={false}>
        <capsuleGeometry args={[0.55, 1.1, 4, 10]} />
        <meshStandardMaterial color={color} roughness={0.6} />
      </instancedMesh>
      <instancedMesh ref={head} args={[undefined, undefined, MAX_TROOPS]} castShadow frustumCulled={false}>
        <sphereGeometry args={[0.45, 12, 10]} />
        <meshStandardMaterial color="#F2D3B0" roughness={0.7} />
      </instancedMesh>
      <instancedMesh ref={hp} args={[undefined, undefined, MAX_TROOPS]} frustumCulled={false}>
        <planeGeometry args={[0.8, 0.1]} />
        <meshBasicMaterial color="#3EE68A" toneMapped={false} side={THREE.DoubleSide} />
      </instancedMesh>
    </>
  );
}

const SHOT_COLOR: Record<string, string> = {
  troop: "#7CE07C", air: "#FFB86B", guard: "#B49A6A", trap: "#FF4D5E", skymine: "#FF5CC8", barrel: "#FF8A3D", blast: "#FF6B6B",
  cannon: "#FFD25A", bow: "#C9A7FF", mortar: "#FF8A3D", lance: "#3EE6B0", spire: "#C9A7FF", coil: "#7CE0FF", ballista: "#E8B23A", artillery: "#FF4D5E",
};
const ARC: Record<string, number> = { mortar: 6, artillery: 10, trap: 1.2, barrel: 1.5 };
const BIG: Record<string, number> = { mortar: 0.45, artillery: 0.7, blast: 1.1, barrel: 0.8, skymine: 0.6, spire: 0.3 };
const MAX_SHOTS = 200;

/** Projectiles: a glowing ball travelling from shooter to target (beam for the Arc Pylon). */
function Shots() {
  const balls = useRef<THREE.InstancedMesh>(null);
  const beam = useRef<THREE.LineSegments>(null);
  const beamGeo = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(MAX_SHOTS * 6), 3));
    return g;
  }, []);
  const col = useMemo(() => new THREE.Color(), []);
  // create the per-instance colour buffer before the first render so the material compiles with it
  useLayoutEffect(() => {
    const b = balls.current;
    if (b && !b.instanceColor) for (let i = 0; i < MAX_SHOTS; i++) b.setColorAt(i, col.set("#FFFFFF"));
  }, [col]);
  useFrame(() => {
    const bt = useGame.getState().battle;
    let n = 0, m = 0;
    const pos = beamGeo.getAttribute("position") as THREE.BufferAttribute;
    if (bt) {
      for (const s of bt.shots) {
        const p = 1 - s.t / (s.dur || 0.25);
        const [fx, fy] = s.from, [tx, ty] = s.to;
        if ((s.kind === "pylon" || s.kind === "coil") && m < MAX_SHOTS) {
          const toAir = bt.units.some((u) => !u.dead && u.air && Math.abs(u.x - tx) < 0.01 && Math.abs(u.y - ty) < 0.01);
          pos.setXYZ(m * 2, fx - H, 2.2, fy - H);
          pos.setXYZ(m * 2 + 1, tx - H, toAir ? 5.5 : 0.8, ty - H);
          m++;
          continue;
        }
        if (n >= MAX_SHOTS || !balls.current) continue;
        const arc = ARC[s.kind] ? Math.sin(p * Math.PI) * ARC[s.kind] : 0.4;
        const high = s.kind === "lance" || s.kind === "skymine" || s.kind === "air" ? 4 * (s.kind === "air" ? 1 - p : p) : 0;
        dummy.position.set(fx - H + (tx - fx) * p, 1.2 + arc + high, fy - H + (ty - fy) * p);
        dummy.scale.setScalar((BIG[s.kind] ?? 0.22) * (s.kind === "blast" ? 0.5 + p : 1));
        dummy.quaternion.identity();
        dummy.updateMatrix();
        balls.current.setMatrixAt(n, dummy.matrix);
        balls.current.setColorAt(n, col.set(SHOT_COLOR[s.kind] ?? "#FFFFFF"));
        n++;
      }
    }
    if (balls.current) {
      balls.current.count = n;
      balls.current.instanceMatrix.needsUpdate = true;
      if (balls.current.instanceColor) balls.current.instanceColor.needsUpdate = true;
    }
    beamGeo.setDrawRange(0, m * 2);
    pos.needsUpdate = true;
  });
  return (
    <>
      <instancedMesh ref={balls} args={[undefined, undefined, MAX_SHOTS]} frustumCulled={false}>
        <sphereGeometry args={[1, 10, 8]} />
        <meshBasicMaterial toneMapped={false} />
      </instancedMesh>
      <lineSegments ref={beam} geometry={beamGeo} frustumCulled={false}>
        <lineBasicMaterial color="#FF5C7A" toneMapped={false} />
      </lineSegments>
    </>
  );
}

/** Active spells as coloured rings on the ground (a small pool of meshes updated every frame). */
const MAX_RINGS = 12;
function SpellRings() {
  const refs = useRef<(THREE.Mesh | null)[]>([]);
  useFrame(({ clock }) => {
    const bt = useGame.getState().battle;
    const live = bt ? bt.spells.filter((s) => s.until > bt.time) : [];
    refs.current.forEach((m, i) => {
      if (!m) return;
      const s = live[i];
      m.visible = !!s;
      if (!s) return;
      m.position.set(s.x - H, 0.1, s.y - H);
      m.scale.setScalar(s.r * (1 + Math.sin(clock.getElapsedTime() * 4) * 0.02));
      const mat = m.material as THREE.MeshBasicMaterial;
      mat.color.set(SPELL[s.kind]?.color ?? "#FFFFFF");
      mat.opacity = 0.28 + 0.12 * Math.sin(clock.getElapsedTime() * 6);
    });
  });
  return (
    <>
      {Array.from({ length: MAX_RINGS }, (_, i) => (
        <mesh key={i} ref={(m) => { refs.current[i] = m; }} visible={false} rotation={[-Math.PI / 2, 0, 0]} raycast={() => null}>
          <ringGeometry args={[0.15, 1, 48]} />
          <meshBasicMaterial transparent opacity={0.3} depthWrite={false} toneMapped={false} side={THREE.DoubleSide} />
        </mesh>
      ))}
    </>
  );
}

useGLTF.preload(BF);
