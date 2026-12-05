/*
 * frontend/src/three/WarRoom.tsx - the 3D Intelligence Command Centre, driven ONLY by reducer state (REQ-WEB-004..010).
 *
 * In:   WarRoomState (src/state/warroom.ts), selected claim id, quality tier.
 * Out:  R3F scene: environment + five agent stations (art/glb/proofstrike_{environment,agents}.glb), battlefield
 *       (proofstrike_battlefield.glb) with building instances cloned from the PS_ASSET_* prototypes at each Scout
 *       fact's tile, range rings, routes (violet), Critic traces (red), verdict colours, ledger blocks.
 * Used by: src/App.tsx. Falls back to src/fallback/Blueprint2D.tsx on GLB error / no WebGL2 / low FPS.
 *
 * Nothing here animates unless the state says an agent is working or a ledger/verify event just arrived.
 */
import { Line, OrbitControls, Sparkles, useGLTF } from "@react-three/drei";
import gsap from "gsap";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Bloom, EffectComposer, Vignette } from "@react-three/postprocessing";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import type { AgentKey, FactDetection, Tile } from "../events/types";
import { AGENTS } from "../events/types";
import { claimShown, visibleClaims, type WarRoomState } from "../state/warroom";
import { AGENT_COLOR, CONFIRM_COLOR, OBJECTION_COLOR, VERDICT_COLOR } from "./colors";
import { GRID_TOP_Y, T, TILES, tileToWorld } from "./grid";
import { useReducedMotion } from "../ui/useReducedMotion";

const GLB = {
  env: "/glb/proofstrike_environment.glb",
  agents: "/glb/proofstrike_agents.glb",
  bf: "/glb/proofstrike_battlefield.glb",
  show: "/glb/proofstrike_showcase.glb",
};

// detector class -> scene asset (mirrors agents/scout.py ASSET_OF)
const ASSET_OF: Record<string, string> = {
  town_hall: "town_hall", archer_tower: "archer_tower", cannon: "cannon", air_defense: "air_defense",
  inferno_tower: "inferno_tower", wall: "wall", unknown: "unknown",
  mortar: "generic_defense", wizard_tower: "generic_defense", x_bow: "generic_defense", scattershot: "generic_defense",
  eagle_artillery: "generic_defense", bomb_tower: "generic_defense", air_sweeper: "generic_defense",
  clan_castle: "generic_building", other_building: "generic_building", hero_pad: "generic_building",
};
const assetFor = (f: FactDetection) => (f.status === "unknown" ? "unknown" : ASSET_OF[f.cls] ?? "generic_building");

/** Centre of a footprint whose min corner is (x, y), in world metres. */
export function footprintCentre(tile: Tile, size: number): THREE.Vector3 {
  const [x, y, z] = tileToWorld(tile[0] + (size - 1) / 2, tile[1] + (size - 1) / 2);
  return new THREE.Vector3(x, y, z);
}

export type Quality = "high" | "low";

interface Props {
  state: WarRoomState;
  selected: string | null;
  /** station the camera should fly to (live focus or the agent the user is revisiting); null = whole-room overview */
  focus: AgentKey | null;
  /** cover page: the agent whose profile is open - its station lights up in its colour, the other stations go dark.
   * A selection highlight only: it never says the agent is working (that comes from backend events). */
  spotlight?: AgentKey | null;
  quality: Quality;
  /** stop rendering while the page holding the room is hidden */
  paused?: boolean;
  /** cover page: clicking an agent station (or its operator) reports which agent it is */
  onPickAgent?: (a: AgentKey) => void;
  /** cover page: clicking the island dives the camera into it, then this is called (enter the strategy game) */
  onEnterIsland?: () => void;
  onLowFps: () => void;
  onContextLost: () => void;
}

export default function WarRoom({ state, selected, focus, spotlight = null, quality, paused, onPickAgent, onEnterIsland, onLowFps, onContextLost }: Props) {
  return (
    <Canvas
      frameloop={paused ? "never" : "always"}
      dpr={quality === "high" ? [1, 1.5] : 1}
      gl={{ antialias: quality === "high", powerPreference: "high-performance" }}
      camera={{ fov: 40, near: 0.05, far: 400, position: [9, 7, 9] }}
      onCreated={({ gl }) => {
        gl.domElement.setAttribute("role", "img");
        gl.domElement.setAttribute("aria-label", "3D war room: the seven agent stations around an illustrative base. The same agents are listed as buttons at the top of the page.");
        gl.toneMapping = THREE.ACESFilmicToneMapping;
        gl.outputColorSpace = THREE.SRGBColorSpace;
        // the GPU can drop the context (e.g. a local AI model using the same GPU): hand over to the 2D view
        gl.domElement.addEventListener("webglcontextlost", (e) => {
          e.preventDefault();
          onContextLost();
        });
      }}
    >
      <color attach="background" args={["#05070D"]} />
      <hemisphereLight args={[0xbfd4ff, 0x20242c, 1.6]} />
      <directionalLight position={[-4, 13, 6]} intensity={2.6} color={0xfff1dc} />
      <Scene state={state} selected={selected} focus={focus} spotlight={spotlight} quality={quality} onPickAgent={onPickAgent} onEnterIsland={onEnterIsland} />
      <FpsWatch onLow={onLowFps} />
      {quality === "high" && (
        <EffectComposer>
          <Bloom intensity={0.7} luminanceThreshold={0.6} mipmapBlur />
          <Vignette offset={0.25} darkness={0.7} />
        </EffectComposer>
      )}
    </Canvas>
  );
}

function FpsWatch({ onLow }: { onLow: () => void }) {
  const acc = useRef({ t: 0, frames: 0, fired: false, warm: 0 });
  useFrame((_, dt) => {
    const a = acc.current;
    a.warm += dt;
    if (a.warm < 4 || a.fired) return; // ignore the loading seconds
    a.t += dt;
    a.frames += 1;
    if (a.t >= 5) {
      if (a.frames / a.t < 20) {
        a.fired = true;
        onLow();
      }
      a.t = 0;
      a.frames = 0;
    }
  });
  return null;
}

const STATION_RE = /^PS_ST_(SCOUT|TACTICIAN|CRITIC|REVIEWER|LEDGER)_/;
function agentOf(o: THREE.Object3D | null): AgentKey | null {
  for (let x = o; x; x = x.parent) {
    const m = STATION_RE.exec(x.name);
    if (m) return m[1].toLowerCase() as AgentKey;
  }
  return null;
}

function Scene({ state, selected, focus, spotlight, quality, onPickAgent, onEnterIsland }: { state: WarRoomState; selected: string | null; focus: AgentKey | null; spotlight: AgentKey | null; quality: Quality; onPickAgent?: (a: AgentKey) => void; onEnterIsland?: () => void }) {
  const env = useGLTF(GLB.env);
  const agents = useGLTF(GLB.agents);
  const bf = useGLTF(GLB.bf);
  const { camera } = useThree();
  const controls = useRef<any>(null);

  // hide prototypes / default-hidden nodes, give every station mesh its own material so states do not bleed
  useMemo(() => {
    for (const g of [env.scene, agents.scene, bf.scene]) {
      g.traverse((o: any) => {
        if (o.userData?.ps_hidden_default) o.visible = false;
        if (o.isMesh && /^PS_ST_/.test(o.name) && !o.userData.__ownMat) {
          o.material = Array.isArray(o.material) ? o.material.map((m: THREE.Material) => m.clone()) : o.material.clone();
          o.userData.__ownMat = true;
        }
      });
    }
  }, [env.scene, agents.scene, bf.scene]);

  const home = useRef<{ pos: THREE.Vector3; target: THREE.Vector3 } | null>(null);
  // world position of each station's display (art/SCENE_HIERARCHY.md: PS_ST_<AGENT>_Display)
  const anchors = useMemo(() => {
    agents.scene.updateMatrixWorld(true);
    const out: Partial<Record<AgentKey, THREE.Vector3>> = {};
    for (const a of AGENTS) {
      const o = agents.scene.getObjectByName(`PS_ST_${a.toUpperCase()}_Display`);
      if (o) out[a] = o.getWorldPosition(new THREE.Vector3());
    }
    // MINER and CLOCKTOWER have no modelled station: place a light one midway between their neighbours, same radius
    const built = Object.values(out) as THREE.Vector3[];
    const radius = built.length ? Math.max(...built.map((v) => Math.hypot(v.x, v.z))) : 0;
    for (const [a, left, right] of EXTRA) {
      const l = out[left], r = out[right];
      if (!out[a] && l && r) {
        const dir = new THREE.Vector3(l.x + r.x, 0, l.z + r.z).normalize().multiplyScalar(radius);
        out[a] = new THREE.Vector3(dir.x, (l.y + r.y) / 2, dir.z);
      }
    }
    return out;
  }, [agents.scene]);

  // start from the exported three-quarter camera, orbit around the island, never zoom out of the room
  useEffect(() => {
    const cam = agents.scene.getObjectByName("PS_CAM_ThreeQuarter");
    const src = cam && ((cam as any).isCamera ? cam : cam.children.find((c: any) => c.isCamera));
    agents.scene.updateMatrixWorld(true);
    if (src) {
      src.matrixWorld.decompose(camera.position, camera.quaternion, new THREE.Vector3());
      (camera as THREE.PerspectiveCamera).fov = (src as THREE.PerspectiveCamera).fov;
      camera.updateProjectionMatrix();
    }
    const box = new THREE.Box3().setFromObject(env.scene);
    const size = box.getSize(new THREE.Vector3());
    // frame the island in the upper part of the screen, leaving the bottom for the upload console
    const toCam = new THREE.Vector3(camera.position.x, 0, camera.position.z).normalize();
    const homeTarget = new THREE.Vector3(0, GRID_TOP_Y - 1.4, 0).addScaledVector(toCam, 4.2);
    if (controls.current) {
      controls.current.target.copy(homeTarget);
      controls.current.maxDistance = Math.min(size.x, size.z) * 0.5 * 0.85;
      controls.current.minDistance = 2;
      controls.current.maxPolarAngle = Math.PI * 0.48;
      controls.current.update();
    }
    home.current = { pos: camera.position.clone(), target: homeTarget.clone() };
  }, [agents.scene, env.scene, camera]);

  // camera tour: fly to the station the backend says is working (or the one the user picked); back to the overview
  // when nothing is in focus. Only `focus` changes move the camera - no timers, no scripted sequence.
  const reducedMotion = useReducedMotion();
  useEffect(() => {
    const c = controls.current;
    if (!c || !home.current) return;
    let pos: THREE.Vector3, target: THREE.Vector3;
    const at = focus ? anchors[focus] : undefined;
    if (at) {
      target = new THREE.Vector3(at.x, at.y * 0.62, at.z);
      const toCentre = new THREE.Vector3(-at.x, 0, -at.z).normalize();
      pos = target.clone().addScaledVector(toCentre, 8.6).add(new THREE.Vector3(0, 3.6, 0));
    } else {
      ({ pos, target } = home.current);
    }
    gsap.killTweensOf([camera.position, c.target]);
    const dur = reducedMotion ? 0 : 1.6;   // honour the OS "reduce motion" setting
    gsap.to(camera.position, { x: pos.x, y: pos.y, z: pos.z, duration: dur, ease: "power2.inOut", onUpdate: () => c.update() });
    gsap.to(c.target, { x: target.x, y: target.y, z: target.z, duration: dur, ease: "power2.inOut" });
  }, [focus, anchors, camera, reducedMotion]);

  // island click: highlight on hover, then a camera dive straight down into the island before entering the game.
  // The camera is put back to the overview afterwards (the room is hidden by then), so the cover looks the same on return.
  const [islandHot, setIslandHot] = useState(false);
  const diving = useRef(false);
  const dive = useCallback(() => {
    const c = controls.current;
    if (!onEnterIsland || !c || !home.current || diving.current) return;
    diving.current = true;
    gsap.killTweensOf([camera.position, c.target]);
    const tl = gsap.timeline({
      onComplete: () => {
        onEnterIsland();
        setTimeout(() => {
          camera.position.copy(home.current!.pos);
          c.target.copy(home.current!.target);
          c.update();
          diving.current = false;
        }, 400);
      },
    });
    tl.to(c.target, { x: 0, y: GRID_TOP_Y, z: 0, duration: 0.7, ease: "power2.inOut", onUpdate: () => c.update() }, 0);
    tl.to(camera.position, { x: 0.01, y: GRID_TOP_Y + 0.6, z: 0.4, duration: 1.5, ease: "power3.in", onUpdate: () => c.update() }, 0.2);
  }, [onEnterIsland, camera]);
  const islandEvents = onEnterIsland
    ? {
        onClick: (e: any) => { if (e.delta > 6) return; e.stopPropagation(); dive(); },
        onPointerOver: (e: any) => { e.stopPropagation(); setIslandHot(true); document.body.style.cursor = "pointer"; },
        onPointerOut: () => { setIslandHot(false); document.body.style.cursor = ""; },
      }
    : {};

  return (
    <>
      <primitive object={env.scene} />
      <primitive
        object={agents.scene}
        onClick={(e: any) => {
          const a = agentOf(e.object);
          if (a && onPickAgent) {
            e.stopPropagation();
            onPickAgent(a);
          }
        }}
        onPointerOver={(e: any) => { if (onPickAgent && agentOf(e.object)) document.body.style.cursor = "pointer"; }}
        onPointerOut={() => { document.body.style.cursor = ""; }}
      />
      <primitive object={bf.scene} {...islandEvents} />
      {onEnterIsland && <IslandHalo hot={islandHot} />}
      <Stations root={agents.scene} state={state} spotlight={spotlight} />
      {EXTRA.map(([a]) => anchors[a] && <LightStation key={a} agent={a} at={anchors[a]!} status={state.agents[a].status} onPick={onPickAgent} />)}
      {state.run.status === "idle" && state.factOrder.length === 0 && <Showcase events={islandEvents} />}
      <Buildings proto={bf.scene} state={state} selected={selected} />
      <Rings state={state} />
      <Routes state={state} selected={selected} />
      <Ambient quality={quality} />
      <FocusBeam at={focus ? anchors[focus] ?? null : null} color={focus ? AGENT_COLOR[focus] : "#fff"} working={!!focus && state.agents[focus].status === "working"} />
      <OrbitControls ref={controls} makeDefault enableDamping />
    </>
  );
}

/** Idle attract view only: the illustrative base from art/glb/proofstrike_showcase.glb. Never shown once a run is
 * loaded; the page labels it "Illustrative layout" while it is visible (src/App.tsx). */
function Showcase({ events }: { events?: Record<string, unknown> }) {
  const show = useGLTF(GLB.show);
  return <primitive object={show.scene} {...events} />;
}

/** Ring of light round the island while the pointer is over it: "click to enter". */
function IslandHalo({ hot }: { hot: boolean }) {
  const mat = useRef<THREE.MeshBasicMaterial>(null);
  useFrame(({ clock }) => {
    if (mat.current) mat.current.opacity = hot ? 0.55 + Math.sin(clock.getElapsedTime() * 5) * 0.25 : 0;
  });
  return (
    <mesh position={[0, GRID_TOP_Y + 0.03, 0]} rotation={[-Math.PI / 2, 0, 0]}>
      <ringGeometry args={[TILES * T * 0.74, TILES * T * 0.78, 96]} />
      <meshBasicMaterial ref={mat} color="#FFD25A" transparent opacity={0} toneMapped={false} depthWrite={false} />
    </mesh>
  );
}

/* ------------------------------------------------------------------ ambience + focus */

/** Room ambience: drifting dust and two slow energy rings around the island. Decoration only - it never changes
 * with agent state, so it cannot be mistaken for agent activity (stations stay dark until the backend reports work). */
function Ambient({ quality }: { quality: Quality }) {
  const rings = useRef<THREE.Group>(null);
  useFrame((_, dt) => {
    if (rings.current) rings.current.rotation.y += dt * 0.04;
  });
  return (
    <>
      <Sparkles count={quality === "high" ? 220 : 70} scale={[30, 9, 30]} position={[0, 4.5, 0]} size={2.2} speed={0.25} opacity={0.5} color="#6FD8FF" />
      <group ref={rings}>
        {[11.2, 12.4].map((r, i) => (
          <mesh key={r} position={[0, 0.06 + i * 0.03, 0]} rotation={[-Math.PI / 2, 0, 0]}>
            <ringGeometry args={[r, r + 0.05, 160, 1, 0, Math.PI * (i ? 1.3 : 1.7)]} />
            <meshBasicMaterial color={i ? "#9B6BFF" : "#4FD1FF"} transparent opacity={0.35} toneMapped={false} side={THREE.DoubleSide} />
          </mesh>
        ))}
      </group>
    </>
  );
}

/** A light column on the station in focus. It pulses only while that agent's state is "working". */
function FocusBeam({ at, color, working }: { at: THREE.Vector3 | null; color: string; working: boolean }) {
  const mat = useRef<THREE.MeshBasicMaterial>(null);
  useFrame(({ clock }) => {
    if (mat.current) mat.current.opacity = working ? 0.18 + Math.sin(clock.getElapsedTime() * 4) * 0.08 : 0.12;
  });
  if (!at) return null;
  return (
    <mesh position={[at.x, at.y * 0.5 + 1.5, at.z]}>
      <cylinderGeometry args={[1.3, 1.6, at.y + 3, 32, 1, true]} />
      <meshBasicMaterial ref={mat} color={color} transparent opacity={0.15} toneMapped={false} side={THREE.DoubleSide} depthWrite={false} />
    </mesh>
  );
}

/* ------------------------------------------------------------------ stations */

const EXTRA: [AgentKey, AgentKey, AgentKey][] = [["trapper", "scout", "tactician"], ["timing", "tactician", "critic"]];

/** A procedural station (pad, pillar, glyph) for an agent without a modelled one; lit by its real backend status. */
function LightStation({ agent, at, status, onPick }: { agent: AgentKey; at: THREE.Vector3; status: string; onPick?: (a: AgentKey) => void }) {
  const lit = status === "working" ? 2 : status === "done" ? 1.2 : status === "error" ? 2.2 : 0.2;
  const color = status === "error" ? "#FF3B4E" : AGENT_COLOR[agent];
  return (
    <group position={[at.x, 0, at.z]} onClick={(e) => { e.stopPropagation(); onPick?.(agent); }}>
      <mesh position={[0, 0.12, 0]}><cylinderGeometry args={[0.55, 0.65, 0.24, 8]} /><meshStandardMaterial color="#141821" metalness={0.6} roughness={0.5} /></mesh>
      <mesh position={[0, 0.26, 0]} rotation={[-Math.PI / 2, 0, 0]}><ringGeometry args={[0.38, 0.5, 8]} /><meshStandardMaterial color={color} emissive={color} emissiveIntensity={lit} /></mesh>
      <mesh position={[0, Math.max(at.y, 0.9), 0]}>{agent === "timing" ? <torusGeometry args={[0.22, 0.05, 8, 24]} /> : <octahedronGeometry args={[0.24]} />}<meshStandardMaterial color={color} emissive={color} emissiveIntensity={lit} /></mesh>
    </group>
  );
}

const STATUS_COLOR = { idle: "#2A3444", working: "", done: "", error: "#FF3B4E" };

function Stations({ root, state, spotlight }: { root: THREE.Object3D; state: WarRoomState; spotlight: AgentKey | null }) {
  const meshes = useMemo(() => {
    const out: Record<string, THREE.Mesh[]> = {};
    for (const a of AGENTS) {
      const A = a.toUpperCase();
      out[a] = ["Status", "Glyph", "Display", "PadInlay", "OperatorVisor", "OperatorTrim"]
        .map((n) => root.getObjectByName(`PS_ST_${A}_${n}`))
        .flatMap((o) => (o ? collectMeshes(o) : []));
    }
    out.blocks = Array.from({ length: 12 }, (_, i) => root.getObjectByName(`PS_ST_LEDGER_Block_${String(i + 1).padStart(2, "0")}`))
      .flatMap((o) => (o ? collectMeshes(o) : []));
    return out;
  }, [root]);

  const pulse = useRef({ seq: -1, t0: 0 });
  useFrame(({ clock }) => {
    const t = clock.getElapsedTime();
    for (const a of AGENTS) {
      const st = state.agents[a].status;
      const c = st === "idle" ? STATUS_COLOR.idle : st === "error" ? STATUS_COLOR.error : AGENT_COLOR[a];
      let k = st === "working" ? 1.6 + Math.sin(t * 5) * 0.9 : st === "done" ? 1.2 : st === "error" ? 2.2 : 0.15;
      let col = c;
      if (spotlight) {
        if (a === spotlight) { col = AGENT_COLOR[a]; k = Math.max(k, 1.3); } // selected: steady, no working pulse
        else k = Math.min(k, 0.03);
      }
      for (const m of meshes[a]) setEmissive(m, col, k);
    }
    // ledger blocks: one lit per recent ledger line (last 12); a verify event pulses all of them green / red
    if (state.verify && state.verify.seq !== pulse.current.seq) pulse.current = { seq: state.verify.seq, t0: t };
    const since = t - pulse.current.t0;
    const verifying = state.verify && since < 1.6;
    meshes.blocks.forEach((m, i) => {
      if (verifying) setEmissive(m, state.verify!.ok ? "#3EE68A" : "#FF3B4E", 2.5 * (1 - since / 1.6) + 0.4);
      else setEmissive(m, AGENT_COLOR.ledger, i < state.ledger.blocks.length ? 1.4 : 0.05);
    });
  });
  return null;
}

function collectMeshes(o: THREE.Object3D): THREE.Mesh[] {
  const out: THREE.Mesh[] = [];
  o.traverse((c: any) => c.isMesh && out.push(c));
  return out;
}

function setEmissive(m: THREE.Mesh, color: string, intensity: number) {
  const mats = Array.isArray(m.material) ? m.material : [m.material];
  for (const mat of mats as THREE.MeshStandardMaterial[]) {
    if (!mat.emissive) continue;
    mat.emissive.set(color);
    mat.emissiveIntensity = intensity;
  }
}

/* ------------------------------------------------------------------ battlefield */

function Buildings({ proto, state, selected }: { proto: THREE.Object3D; state: WarRoomState; selected: string | null }) {
  const cited = useMemo(() => new Set(selected ? state.claims[selected]?.cites ?? [] : []), [selected, state.claims]);
  const group = useMemo(() => {
    const g = new THREE.Group();
    for (const id of state.factOrder) {
      const f = state.facts[id];
      const p = proto.getObjectByName(`PS_ASSET_${assetFor(f)}`);
      if (!p) continue;
      const c = p.clone(true);
      c.visible = true;
      c.traverse((o) => (o.visible = true));
      c.position.copy(footprintCentre(f.tile, f.size));
      c.position.y = GRID_TOP_Y;
      c.userData.fact_id = id;
      g.add(c);
    }
    return g;
  }, [proto, state.factOrder, state.facts]);

  return (
    <>
      <primitive object={group} />
      {state.factOrder.map((id) => {
        const f = state.facts[id];
        const hi = cited.has(id);
        if (f.status !== "confirm" && !hi) return null;
        const c = footprintCentre(f.tile, f.size);
        return (
          <mesh key={id} position={[c.x, GRID_TOP_Y + 0.012, c.z]} rotation={[-Math.PI / 2, 0, 0]}>
            <ringGeometry args={[f.size * T * 0.55, f.size * T * 0.68, 40]} />
            <meshBasicMaterial color={hi ? "#FFFFFF" : CONFIRM_COLOR} transparent opacity={hi ? 0.95 : 0.8} toneMapped={false} />
          </mesh>
        );
      })}
    </>
  );
}

function circle(r: number, n = 96): THREE.Vector3[] {
  return Array.from({ length: n + 1 }, (_, i) => {
    const a = (i / n) * Math.PI * 2;
    return new THREE.Vector3(Math.cos(a) * r, 0, Math.sin(a) * r);
  });
}

function Rings({ state }: { state: WarRoomState }) {
  return (
    <>
      {state.rings.map((r) => {
        const f = state.facts[r.fact_id];
        if (!f) return null;
        const c = footprintCentre(f.tile, f.size);
        return (
          <group key={r.fact_id} position={[c.x, GRID_TOP_Y + 0.02, c.z]}>
            <Line points={circle(r.radius_tiles * T)} color="#FF6B6B" lineWidth={1.2} transparent opacity={0.55} />
            {r.min_tiles ? <Line points={circle(r.min_tiles * T, 48)} color="#FF6B6B" lineWidth={0.8} dashed transparent opacity={0.4} /> : null}
          </group>
        );
      })}
    </>
  );
}

const tilePts = (tiles: Tile[], lift: number) =>
  tiles.map(([x, y]) => {
    const [wx, , wz] = tileToWorld(x, y);
    return new THREE.Vector3(wx, GRID_TOP_Y + lift, wz);
  });

function Routes({ state, selected }: { state: WarRoomState; selected: string | null }) {
  return (
    <>
      {visibleClaims(state).map((c) => {
        const shown = claimShown(c);
        const sel = c.claim_id === selected;
        const trace = c.objections.find((o) => o.trace_tiles && o.trace_tiles.length > 1);
        return (
          <group key={c.claim_id}>
            {c.path_tiles && c.path_tiles.length > 1 && (
              <Line
                points={tilePts(c.path_tiles, 0.06)}
                color={VERDICT_COLOR[shown]}
                lineWidth={sel ? 6 : 3.5}
                transparent
                opacity={shown === "struck" ? 0.25 : 0.95}
              />
            )}
            {trace && <Line points={tilePts(trace.trace_tiles!, 0.09)} color={OBJECTION_COLOR} lineWidth={sel ? 4 : 2} dashed dashSize={0.12} gapSize={0.06} />}
          </group>
        );
      })}
    </>
  );
}

useGLTF.preload(GLB.env);
useGLTF.preload(GLB.agents);
useGLTF.preload(GLB.bf);
useGLTF.preload(GLB.show);
