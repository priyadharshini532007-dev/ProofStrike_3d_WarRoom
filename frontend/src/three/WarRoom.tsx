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
import { Line, OrbitControls, useGLTF } from "@react-three/drei";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Bloom, EffectComposer, Vignette } from "@react-three/postprocessing";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import type { FactDetection, Tile } from "../events/types";
import { AGENTS } from "../events/types";
import { claimShown, visibleClaims, type WarRoomState } from "../state/warroom";
import { AGENT_COLOR, CONFIRM_COLOR, OBJECTION_COLOR, VERDICT_COLOR } from "./colors";
import { GRID_TOP_Y, T, tileToWorld } from "./grid";

const GLB = {
  env: "/glb/proofstrike_environment.glb",
  agents: "/glb/proofstrike_agents.glb",
  bf: "/glb/proofstrike_battlefield.glb",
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
  quality: Quality;
  onLowFps: () => void;
  onContextLost: () => void;
}

export default function WarRoom({ state, selected, quality, onLowFps, onContextLost }: Props) {
  return (
    <Canvas
      dpr={quality === "high" ? [1, 1.5] : 1}
      gl={{ antialias: quality === "high", powerPreference: "high-performance" }}
      camera={{ fov: 40, near: 0.05, far: 400, position: [9, 7, 9] }}
      onCreated={({ gl }) => {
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
      <Scene state={state} selected={selected} />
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

function Scene({ state, selected }: { state: WarRoomState; selected: string | null }) {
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
    if (controls.current) {
      controls.current.target.set(0, GRID_TOP_Y, 0);
      controls.current.maxDistance = Math.min(size.x, size.z) * 0.5 * 0.85;
      controls.current.minDistance = 2;
      controls.current.maxPolarAngle = Math.PI * 0.48;
      controls.current.update();
    }
  }, [agents.scene, env.scene, camera]);

  return (
    <>
      <primitive object={env.scene} />
      <primitive object={agents.scene} />
      <primitive object={bf.scene} />
      <Stations root={agents.scene} state={state} />
      <Buildings proto={bf.scene} state={state} selected={selected} />
      <Rings state={state} />
      <Routes state={state} selected={selected} />
      <OrbitControls ref={controls} makeDefault enableDamping />
    </>
  );
}

/* ------------------------------------------------------------------ stations */

const STATUS_COLOR = { idle: "#2A3444", working: "", done: "", error: "#FF3B4E" };

function Stations({ root, state }: { root: THREE.Object3D; state: WarRoomState }) {
  const meshes = useMemo(() => {
    const out: Record<string, THREE.Mesh[]> = {};
    for (const a of AGENTS) {
      const A = a.toUpperCase();
      out[a] = ["Status", "Glyph", "Display", "PadInlay"]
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
      const k = st === "working" ? 1.6 + Math.sin(t * 5) * 0.9 : st === "done" ? 1.2 : st === "error" ? 2.2 : 0.15;
      for (const m of meshes[a]) setEmissive(m, c, k);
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
