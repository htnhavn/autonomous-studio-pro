/**
 * @file ThreeHardwareTopologyStage.tsx
 * @description Framework v17.1 — High-Tech PBR 3D Hardware Cinema Stage
 * powered by `@remotion/three` + Three.js + `RoomEnvironment` IBL Reflections +
 * `RoundedBoxGeometry` CNC bevels + `TubeGeometry` optical fiber arches +
 * `EffectComposer` / `UnrealBloomPass` + Beat-Synced Multi-Angle `cameraBeats[]`.
 *
 * CRITICAL: 100% deterministic from `useCurrentFrame()` (ZERO `useFrame()` drift!)
 * Supports 30fps and 60fps broadcast high-tech renders.
 */

import React, { useEffect, useLayoutEffect, useMemo, useRef } from 'react';
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { ThreeCanvas } from '@remotion/three';
import { useThree } from '@react-three/fiber';
import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { CinemaSurfaceBackdrop } from './CinemaSurfaceBackdrop';
import { StampTitle } from './StampTitle';
import { TransitionOverlay } from './TransitionOverlay';
import type {
  ArtDirectionTokens,
  HardwareCalloutSpec,
  StampOverlaySpec,
  ThreeCameraBeatSpec,
} from './types';

export type HardwareTopologyKind = 'gpu_cluster' | 'server_stack' | 'network_mesh';

export interface ThreeHardwareTopologyStageProps {
  art: ArtDirectionTokens;
  topology: HardwareTopologyKind;
  eyebrow?: string;
  title: string;
  sourceLabel?: string;
  callouts?: HardwareCalloutSpec[];
  /** Multi-angle beat-synced camera cuts/glides */
  cameraBeats?: ThreeCameraBeatSpec[];
  /** Musical BPM for rhythmic optical pulses along traces & cores */
  bpm?: number;
  /** Bloom intensity [0..1.5], default 0.55 */
  bloomStrength?: number;
  /** Active compute density [0.05..1.0] for gpu_cluster */
  activeRatio?: number;
  /** Node/rack count override for server_stack (3..6) or network_mesh (5..10) */
  unitCount?: number;
  /** Index of an alert/overheating rack or node */
  alertUnitIndex?: number;
  cameraOrbitStartDeg?: number;
  cameraOrbitEndDeg?: number;
  accentColor?: string;
  transitionFx?: string;
  overlay?: StampOverlaySpec;
  durationInFrames: number;
}

const SUBSTRATE_VERTEX_SHADER = /* glsl */ `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const SUBSTRATE_FRAGMENT_SHADER = /* glsl */ `
  uniform float uTime;
  uniform float uBeat;
  uniform vec3 uColorA;
  uniform vec3 uColorB;
  varying vec2 vUv;

  void main() {
    vec2 centered = (vUv - 0.5) * 2.0;
    float dist = length(centered);

    // Fine precision silicon micro-grid + major macro-grid
    vec2 fineGrid = abs(fract(vUv * 48.0 - 0.5) - 0.5) / 0.04;
    float fineLine = 1.0 - min(min(fineGrid.x, fineGrid.y), 1.0);
    vec2 majorGrid = abs(fract(vUv * 12.0 - 0.5) - 0.5) / 0.028;
    float majorLine = 1.0 - min(min(majorGrid.x, majorGrid.y), 1.0);

    // Concentric shockwave pulse synchronized to musical beat
    float ring = smoothstep(0.055, 0.0, abs(fract(dist * 1.35 - uTime * 0.55) - 0.5));
    float radialFade = smoothstep(1.12, 0.12, dist);

    vec3 base = vec3(0.032, 0.044, 0.068);
    vec3 col =
      base +
      uColorA * (fineLine * 0.18 + majorLine * 0.55) * radialFade +
      uColorB * ring * (0.65 + 0.55 * uBeat) * radialFade;
    float alpha = clamp((0.68 + fineLine * 0.2 + majorLine * 0.35 + ring * 0.45) * radialFade, 0.0, 0.96);
    gl_FragColor = vec4(col, alpha);
  }
`;

const CAMERA_PRESETS: Record<
  NonNullable<ThreeCameraBeatSpec['preset']>,
  { angleDeg: number; radius: number; height: number; lookAtY: number }
> = {
  'wide-hero': { angleDeg: -30, radius: 11.4, height: 5.8, lookAtY: 0.45 },
  'macro-die': { angleDeg: 14, radius: 6.4, height: 3.3, lookAtY: 0.55 },
  'low-angle': { angleDeg: -46, radius: 8.6, height: 2.35, lookAtY: 0.9 },
  'top-down': { angleDeg: 6, radius: 9.2, height: 9.8, lookAtY: 0.2 },
  'orbit-right': { angleDeg: 38, radius: 10.2, height: 4.8, lookAtY: 0.5 },
};

/** Studio IBL environment + deterministic UnrealBloom post-processing */
const StudioPbrAndBloom: React.FC<{
  bloomStrength: number;
  frame: number;
}> = ({ bloomStrength, frame }) => {
  const { gl, scene, camera, size } = useThree();
  const composerRef = useRef<EffectComposer | null>(null);

  useEffect(() => {
    gl.toneMapping = THREE.ACESFilmicToneMapping;
    gl.toneMappingExposure = 1.22;
    const pmrem = new THREE.PMREMGenerator(gl);
    const envTex = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    scene.environment = envTex;
    scene.fog = new THREE.FogExp2('#070b14', 0.028);

    const composer = new EffectComposer(gl);
    const renderPass = new RenderPass(scene, camera);
    const bloomPass = new UnrealBloomPass(
      new THREE.Vector2(size.width, size.height),
      bloomStrength,
      0.55,
      0.62,
    );
    composer.addPass(renderPass);
    composer.addPass(bloomPass);
    composer.setSize(size.width, size.height);
    composerRef.current = composer;

    return () => {
      composer.dispose();
      composerRef.current = null;
      envTex.dispose();
      pmrem.dispose();
      scene.environment = null;
    };
  }, [bloomStrength, camera, gl, scene, size.height, size.width]);

  // Deterministic post-processed render triggered on every frame change
  useLayoutEffect(() => {
    if (composerRef.current) {
      composerRef.current.render();
    }
  }, [frame]);

  return null;
};

/** Multi-beat deterministic camera director supporting hard cuts & smooth glides */
const MultiBeatOrbitCamera: React.FC<{
  timeSec: number;
  progress: number;
  beats?: ThreeCameraBeatSpec[];
  startDeg: number;
  endDeg: number;
}> = ({ timeSec, progress, beats, startDeg, endDeg }) => {
  const camera = useThree((state) => state.camera);

  const pose = useMemo(() => {
    if (!beats || beats.length === 0) {
      const angleDeg = interpolate(progress, [0, 1], [startDeg, endDeg], {
        easing: Easing.inOut(Easing.sin),
      });
      const radius = interpolate(progress, [0, 1], [11.6, 9.2], {
        easing: Easing.out(Easing.cubic),
      });
      const height = interpolate(progress, [0, 1], [6.0, 4.4]);
      return { angleDeg, radius, height, lookAtY: 0.45 };
    }

    const sorted = [...beats].sort((a, b) => a.atSec - b.atSec);
    let idx = 0;
    for (let i = 0; i < sorted.length; i++) {
      if (timeSec >= sorted[i].atSec) idx = i;
    }

    const resolveBeat = (b: ThreeCameraBeatSpec) => {
      const base = b.preset ? CAMERA_PRESETS[b.preset] : CAMERA_PRESETS['wide-hero'];
      return {
        angleDeg: b.angleDeg ?? base.angleDeg,
        radius: b.radius ?? base.radius,
        height: b.height ?? base.height,
        lookAtY: b.lookAtY ?? base.lookAtY,
      };
    };

    const cur = resolveBeat(sorted[idx]);
    const nxt = idx + 1 < sorted.length ? resolveBeat(sorted[idx + 1]) : null;
    const localT = timeSec - sorted[idx].atSec;
    const windowDur = nxt ? Math.max(0.4, sorted[idx + 1].atSec - sorted[idx].atSec) : 4.0;
    const u = Math.min(1, Math.max(0, localT / windowDur));

    if (nxt && sorted[idx + 1].transition === 'glide') {
      const eased = Easing.inOut(Easing.cubic)(u);
      return {
        angleDeg: cur.angleDeg + (nxt.angleDeg - cur.angleDeg) * eased,
        radius: cur.radius + (nxt.radius - cur.radius) * eased,
        height: cur.height + (nxt.height - cur.height) * eased,
        lookAtY: cur.lookAtY + (nxt.lookAtY - cur.lookAtY) * eased,
      };
    }

    // Crisp hard cut onto the new beat angle, followed by continuous micro-push-in & slow orbital drift
    return {
      angleDeg: cur.angleDeg + u * 11.5,
      radius: cur.radius - u * 0.85,
      height: cur.height - u * 0.35,
      lookAtY: cur.lookAtY,
    };
  }, [beats, endDeg, progress, startDeg, timeSec]);

  useLayoutEffect(() => {
    const rad = (pose.angleDeg * Math.PI) / 180;
    camera.position.set(Math.sin(rad) * pose.radius, pose.height, Math.cos(rad) * pose.radius);
    camera.lookAt(0, pose.lookAtY, 0);
    camera.updateProjectionMatrix();
  }, [camera, pose]);

  return null;
};

/** High-tech PBR CoWoS Silicon Interposer + HBM3E Towers + Optical Arches + SMD Capacitors */
const GpuClusterHighTech: React.FC<{
  progress: number;
  timeSec: number;
  beatPulse: number;
  activeRatio: number;
  primaryHex: string;
  cyanHex: string;
  alertHex: string;
}> = ({ progress, timeSec, beatPulse, activeRatio, primaryHex, cyanHex, alertHex }) => {
  const geometries = useMemo(() => {
    const pcb = new RoundedBoxGeometry(9.8, 0.24, 6.0, 4, 0.08);
    const interposer = new RoundedBoxGeometry(8.6, 0.16, 4.9, 3, 0.05);
    const dieBody = new RoundedBoxGeometry(3.45, 0.36, 3.45, 4, 0.07);
    const dieLid = new RoundedBoxGeometry(3.15, 0.06, 3.15, 2, 0.02);
    const hbmLayer = new RoundedBoxGeometry(1.18, 0.14, 1.18, 3, 0.035);
    const smCore = new RoundedBoxGeometry(0.32, 0.09, 0.32, 2, 0.02);
    const smdCap = new RoundedBoxGeometry(0.16, 0.11, 0.28, 2, 0.02);
    const nvBridge = new RoundedBoxGeometry(3.8, 0.12, 0.38, 2, 0.03);
    return { pcb, interposer, dieBody, dieLid, hbmLayer, smCore, smdCap, nvBridge };
  }, []);

  useEffect(() => {
    return () => {
      Object.values(geometries).forEach((g) => g.dispose());
    };
  }, [geometries]);

  const hbmStacks = useMemo(
    () => [
      [-3.35, 0, -1.55] as [number, number, number],
      [-3.35, 0, 0.0] as [number, number, number],
      [-3.35, 0, 1.55] as [number, number, number],
      [3.35, 0, -1.55] as [number, number, number],
      [3.35, 0, 0.0] as [number, number, number],
      [3.35, 0, 1.55] as [number, number, number],
    ],
    [],
  );

  // Curved 3D optical bus conduits linking HBM3E stacks to the central compute die
  const busCurves = useMemo(() => {
    return hbmStacks.map(([hx, , hz]) => {
      const sign = hx < 0 ? 1 : -1;
      const p0 = new THREE.Vector3(hx + sign * 0.56, 0.36, hz);
      const p1 = new THREE.Vector3(hx + sign * 1.12, 0.72, hz);
      const p2 = new THREE.Vector3(sign * -1.72, 0.56, hz * 0.78);
      const curve = new THREE.CatmullRomCurve3([p0, p1, p2]);
      const tube = new THREE.TubeGeometry(curve, 20, 0.026, 8, false);
      return { curve, tube, hz };
    });
  }, [hbmStacks]);

  useEffect(() => {
    return () => {
      busCurves.forEach((b) => b.tube.dispose());
    };
  }, [busCurves]);

  // 8x8 SM compute core matrix on the silicon die
  const smCores = useMemo(() => {
    const cores: Array<{ x: number; z: number; active: boolean; hot: boolean }> = [];
    const stride = Math.max(1, Math.round(1 / Math.max(0.08, Math.min(1, activeRatio))));
    for (let r = 0; r < 8; r++) {
      for (let c = 0; c < 8; c++) {
        const idx = r * 8 + c;
        const wave = Math.floor(timeSec * 4.5);
        const active =
          activeRatio >= 0.75
            ? (idx + wave) % 6 !== 0
            : (idx * 3 + wave) % stride === 0;
        const hot = active && (idx + wave) % 2 === 0;
        cores.push({ x: -1.36 + c * 0.39, z: -1.36 + r * 0.39, active, hot });
      }
    }
    return cores;
  }, [activeRatio, timeSec]);

  // Perimeter gold SMD decoupling capacitors around the interposer
  const smdPositions = useMemo(() => {
    const pts: Array<[number, number, number]> = [];
    for (let i = -3.6; i <= 3.6; i += 0.55) {
      pts.push([i, 0.26, -2.55]);
      pts.push([i, 0.26, 2.55]);
    }
    return pts;
  }, []);

  const rise = interpolate(progress, [0, 0.16], [0.72, 1.0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  return (
    <>
      {/* Main Dark Anodized Aluminum & PCB Carrier Substrate */}
      <mesh geometry={geometries.pcb} position={[0, 0.12, 0]}>
        <meshStandardMaterial color="#0e1420" metalness={0.86} roughness={0.28} />
      </mesh>
      {/* Brushed Metallic CoWoS Interposer */}
      <mesh geometry={geometries.interposer} position={[0, 0.28, 0]}>
        <meshPhysicalMaterial
          color="#172033"
          metalness={0.92}
          roughness={0.18}
          clearcoat={0.6}
          clearcoatRoughness={0.15}
        />
      </mesh>

      {/* Gold-plated NVLink Edge Rails */}
      <mesh geometry={geometries.nvBridge} position={[0, 0.32, -2.85]}>
        <meshStandardMaterial color="#b98a32" metalness={0.95} roughness={0.2} />
      </mesh>
      <mesh geometry={geometries.nvBridge} position={[0, 0.32, 2.85]}>
        <meshStandardMaterial color="#b98a32" metalness={0.95} roughness={0.2} />
      </mesh>

      {/* Perimeter SMD Capacitors */}
      {smdPositions.map((pos, idx) => (
        <mesh key={`smd-${idx}`} geometry={geometries.smdCap} position={pos}>
          <meshStandardMaterial color="#c9a45c" metalness={0.88} roughness={0.24} />
        </mesh>
      ))}

      {/* Central Mirror-Finish GPU Compute Die + 64 SM Tensor Cores */}
      <group position={[0, 0.52, 0]}>
        <mesh geometry={geometries.dieBody}>
          <meshPhysicalMaterial
            color="#101726"
            metalness={0.94}
            roughness={0.12}
            clearcoat={1.0}
            clearcoatRoughness={0.08}
          />
        </mesh>
        <mesh geometry={geometries.dieLid} position={[0, 0.19, 0]}>
          <meshStandardMaterial color="#0b101b" metalness={0.95} roughness={0.15} />
        </mesh>

        {smCores.map((core, i) => {
          const coreCol = core.active ? (core.hot ? primaryHex : cyanHex) : '#182132';
          const emissiveInt = core.active ? 1.85 + 0.9 * beatPulse : 0.04;
          return (
            <mesh key={i} geometry={geometries.smCore} position={[core.x, 0.25, core.z]}>
              <meshStandardMaterial
                color={coreCol}
                emissive={core.active ? coreCol : '#09111e'}
                emissiveIntensity={emissiveInt}
                metalness={0.75}
                roughness={0.2}
              />
            </mesh>
          );
        })}
      </group>

      {/* 6 CNC-Beveled HBM3E 8-High DRAM Stacks with Glowing Interconnect Slices */}
      {hbmStacks.map((pos, sIdx) => (
        <group key={sIdx} position={pos}>
          {Array.from({ length: 8 }).map((_, layer) => {
            const isHot = (layer + sIdx + Math.floor(timeSec * 3.5)) % 3 === 0;
            const isAlert = activeRatio <= 0.18 && layer === 7;
            const emCol = isAlert ? alertHex : cyanHex;
            return (
              <mesh
                key={layer}
                geometry={geometries.hbmLayer}
                position={[0, 0.4 + layer * 0.21 * rise, 0]}
              >
                <meshPhysicalMaterial
                  color={isHot ? '#18374a' : '#141c2c'}
                  emissive={isHot || isAlert ? emCol : '#061522'}
                  emissiveIntensity={isAlert ? 1.65 + 0.8 * beatPulse : isHot ? 1.15 + 0.45 * beatPulse : 0.15}
                  metalness={0.88}
                  roughness={0.18}
                  clearcoat={0.5}
                />
              </mesh>
            );
          })}
        </group>
      ))}

      {/* Curved Optical Fiber Conduits + High-Luminance Photon Packets */}
      {busCurves.map((bus, bIdx) => (
        <React.Fragment key={`bus-${bIdx}`}>
          <mesh geometry={bus.tube}>
            <meshStandardMaterial
              color="#1b3c52"
              emissive={cyanHex}
              emissiveIntensity={0.45 + 0.35 * beatPulse}
              metalness={0.7}
              roughness={0.2}
            />
          </mesh>
          {[0, 0.33, 0.66].map((offset, pIdx) => {
            const u = (timeSec * 0.82 + bIdx * 0.14 + offset) % 1.0;
            const pt = bus.curve.getPointAt(u);
            const pCol = pIdx % 2 === 0 ? cyanHex : primaryHex;
            return (
              <mesh key={pIdx} position={[pt.x, pt.y, pt.z]}>
                <sphereGeometry args={[0.075, 12, 12]} />
                <meshStandardMaterial
                  color="#ffffff"
                  emissive={pCol}
                  emissiveIntensity={2.8 + 1.1 * beatPulse}
                />
              </mesh>
            );
          })}
        </React.Fragment>
      ))}
    </>
  );
};

/** High-tech PBR Server Cluster Racks with Glass Doors & Overhead Fiber Arches */
const ServerStackHighTech: React.FC<{
  progress: number;
  timeSec: number;
  beatPulse: number;
  unitCount: number;
  alertUnitIndex?: number;
  primaryHex: string;
  alertHex: string;
  cyanHex: string;
}> = ({ progress, timeSec, beatPulse, unitCount, alertUnitIndex, primaryHex, alertHex, cyanHex }) => {
  const count = Math.max(3, Math.min(6, unitCount));
  const spacing = 2.05;
  const startX = -((count - 1) * spacing) / 2;

  const geos = useMemo(() => {
    const plinth = new RoundedBoxGeometry(count * spacing + 2.6, 0.2, 4.8, 3, 0.06);
    const chassis = new RoundedBoxGeometry(1.42, 3.2, 1.9, 3, 0.06);
    const blade = new RoundedBoxGeometry(1.16, 0.14, 0.08, 2, 0.02);
    return { plinth, chassis, blade };
  }, [count, spacing]);

  useEffect(() => {
    return () => {
      Object.values(geos).forEach((g) => g.dispose());
    };
  }, [geos]);

  const fiberArches = useMemo(() => {
    const arr: Array<{ curve: THREE.CatmullRomCurve3; tube: THREE.TubeGeometry }> = [];
    for (let i = 0; i < count - 1; i++) {
      const x1 = startX + i * spacing;
      const x2 = startX + (i + 1) * spacing;
      const curve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(x1, 3.4, 0),
        new THREE.Vector3((x1 + x2) / 2, 4.35, -0.2),
        new THREE.Vector3(x2, 3.4, 0),
      ]);
      arr.push({ curve, tube: new THREE.TubeGeometry(curve, 24, 0.032, 8, false) });
    }
    return arr;
  }, [count, spacing, startX]);

  useEffect(() => {
    return () => {
      fiberArches.forEach((f) => f.tube.dispose());
    };
  }, [fiberArches]);

  const rackRise = interpolate(progress, [0, 0.15], [0.78, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  return (
    <>
      <mesh geometry={geos.plinth} position={[0, 0.1, 0]}>
        <meshStandardMaterial color="#0e1420" metalness={0.86} roughness={0.28} />
      </mesh>

      {Array.from({ length: count }).map((_, rIdx) => {
        const x = startX + rIdx * spacing;
        const isAlert = alertUnitIndex === rIdx;
        const accent = isAlert ? alertHex : rIdx % 2 === 0 ? cyanHex : primaryHex;
        return (
          <group key={rIdx} position={[x, 0.2, 0]} scale={[1, rackRise, 1]}>
            <mesh geometry={geos.chassis} position={[0, 1.6, 0]}>
              <meshPhysicalMaterial
                color="#121928"
                metalness={0.9}
                roughness={0.22}
                clearcoat={0.7}
              />
            </mesh>
            {Array.from({ length: 8 }).map((__, bIdx) => {
              const lit = isAlert || (bIdx + rIdx + Math.floor(timeSec * 4.5)) % 3 !== 0;
              return (
                <mesh key={bIdx} geometry={geos.blade} position={[0, 0.36 + bIdx * 0.36, 0.94]}>
                  <meshStandardMaterial
                    color={lit ? accent : '#1d2536'}
                    emissive={lit ? accent : '#000000'}
                    emissiveIntensity={lit ? (isAlert ? 2.4 : 1.4) + 0.8 * beatPulse : 0}
                    metalness={0.7}
                    roughness={0.2}
                  />
                </mesh>
              );
            })}
          </group>
        );
      })}

      {fiberArches.map((arch, idx) => (
        <React.Fragment key={idx}>
          <mesh geometry={arch.tube}>
            <meshStandardMaterial
              color="#1b3850"
              emissive={cyanHex}
              emissiveIntensity={0.6 + 0.4 * beatPulse}
            />
          </mesh>
          {[0, 0.5].map((off, k) => {
            const pt = arch.curve.getPointAt((timeSec * 0.78 + idx * 0.21 + off) % 1.0);
            const col = k === 0 ? cyanHex : primaryHex;
            return (
              <mesh key={k} position={[pt.x, pt.y, pt.z]}>
                <sphereGeometry args={[0.09, 12, 12]} />
                <meshStandardMaterial
                  color="#ffffff"
                  emissive={col}
                  emissiveIntensity={2.9 + beatPulse}
                />
              </mesh>
            );
          })}
        </React.Fragment>
      ))}
    </>
  );
};

/** High-tech PBR Distributed Network Mesh with Gyroscope Control Core & Optical Beams */
const NetworkMeshHighTech: React.FC<{
  timeSec: number;
  beatPulse: number;
  unitCount: number;
  alertUnitIndex?: number;
  primaryHex: string;
  alertHex: string;
  cyanHex: string;
}> = ({ timeSec, beatPulse, unitCount, alertUnitIndex, primaryHex, alertHex, cyanHex }) => {
  const count = Math.max(5, Math.min(10, unitCount));
  const nodeGeo = useMemo(() => new RoundedBoxGeometry(0.86, 0.86, 0.86, 3, 0.09), []);
  useEffect(() => () => nodeGeo.dispose(), [nodeGeo]);

  const ringNodes = useMemo(() => {
    const arr: Array<{ x: number; y: number; z: number; curve: THREE.CatmullRomCurve3; tube: THREE.TubeGeometry }> = [];
    for (let i = 0; i < count; i++) {
      const ang = (i / count) * Math.PI * 2;
      const x = Math.cos(ang) * 4.05;
      const y = 0.82;
      const z = Math.sin(ang) * 3.25;
      const curve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(x, y + 0.2, z),
        new THREE.Vector3(x * 0.5, 2.05, z * 0.5),
        new THREE.Vector3(0, 1.5, 0),
      ]);
      arr.push({ x, y, z, curve, tube: new THREE.TubeGeometry(curve, 20, 0.024, 8, false) });
    }
    return arr;
  }, [count]);

  useEffect(() => {
    return () => {
      ringNodes.forEach((n) => n.tube.dispose());
    };
  }, [ringNodes]);

  return (
    <>
      {/* Central Control Plane Gyroscope + Glowing Core */}
      <group position={[0, 1.5, 0]}>
        <mesh rotation={[timeSec * 0.5, timeSec * 0.8, 0]}>
          <icosahedronGeometry args={[0.82, 0]} />
          <meshPhysicalMaterial
            color="#152238"
            emissive={cyanHex}
            emissiveIntensity={1.25 + 0.65 * beatPulse}
            metalness={0.9}
            roughness={0.14}
            clearcoat={1.0}
          />
        </mesh>
        <mesh rotation={[Math.PI / 2 + Math.sin(timeSec) * 0.3, timeSec * 0.7, 0]}>
          <torusGeometry args={[1.32, 0.04, 12, 48]} />
          <meshStandardMaterial
            color="#c7d5e8"
            emissive={primaryHex}
            emissiveIntensity={0.8 + 0.5 * beatPulse}
            metalness={0.95}
            roughness={0.15}
          />
        </mesh>
      </group>

      {ringNodes.map((n, idx) => {
        const isAlert = alertUnitIndex === idx;
        const col = isAlert ? alertHex : idx % 2 === 0 ? primaryHex : cyanHex;
        const floatY = n.y + Math.sin(timeSec * 2.2 + idx * 0.9) * 0.14;
        const pt = n.curve.getPointAt((timeSec * 0.72 + idx * 0.17) % 1.0);
        return (
          <React.Fragment key={idx}>
            <mesh geometry={nodeGeo} position={[n.x, floatY, n.z]} rotation={[0, idx * 0.5 + timeSec * 0.25, 0]}>
              <meshPhysicalMaterial
                color="#141e30"
                emissive={col}
                emissiveIntensity={isAlert ? 2.1 + beatPulse : 0.75 + 0.35 * beatPulse}
                metalness={0.88}
                roughness={0.18}
                clearcoat={0.8}
              />
            </mesh>
            <mesh geometry={n.tube}>
              <meshStandardMaterial color="#18324a" emissive={col} emissiveIntensity={0.55} />
            </mesh>
            <mesh position={[pt.x, pt.y, pt.z]}>
              <sphereGeometry args={[0.095, 12, 12]} />
              <meshStandardMaterial color="#ffffff" emissive={col} emissiveIntensity={2.8 + beatPulse} />
            </mesh>
          </React.Fragment>
        );
      })}
    </>
  );
};

export const ThreeHardwareTopologyStage: React.FC<ThreeHardwareTopologyStageProps> = ({
  art,
  topology = 'gpu_cluster',
  eyebrow = 'HARDWARE TOPOLOGY // 3D PBR CINEMA',
  title,
  sourceLabel,
  callouts = [],
  cameraBeats,
  bpm = 124,
  bloomStrength = 0.58,
  activeRatio = 0.14,
  unitCount = 5,
  alertUnitIndex,
  cameraOrbitStartDeg = -28,
  cameraOrbitEndDeg = 18,
  accentColor,
  transitionFx,
  overlay,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const progress = frame / Math.max(1, durationInFrames - 1);
  const timeSec = frame / fps;

  // Deterministic musical beat pulse envelope (sharp attack, smooth exponential decay)
  const beatPhase = (timeSec * (bpm / 60)) % 1.0;
  const beatPulse = Math.exp(-beatPhase * 5.2);

  const primaryHex = accentColor ?? art.accentPrimary;
  const cyanHex = '#38D9F5';
  const alertHex = art.accentAlert;

  const shaderUniforms = useMemo(
    () => ({
      uTime: { value: timeSec },
      uBeat: { value: beatPulse },
      uColorA: { value: new THREE.Color(cyanHex) },
      uColorB: { value: new THREE.Color(primaryHex) },
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [cyanHex, primaryHex],
  );
  shaderUniforms.uTime.value = timeSec;
  shaderUniforms.uBeat.value = beatPulse;

  const headerOp = interpolate(frame, [0, 8], [0.88, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <AbsoluteFill style={{ overflow: 'hidden' }}>
      <CinemaSurfaceBackdrop variant="cinema-grain" baseColor="#070B14" />

      <ThreeCanvas
        width={width}
        height={height}
        camera={{ position: [0, 5.8, 11.2], fov: 35, near: 0.1, far: 120 }}
        gl={{ antialias: true, alpha: true, powerPreference: 'high-performance' }}
        style={{ position: 'absolute', inset: 0, background: 'transparent' }}
      >
        <MultiBeatOrbitCamera
          timeSec={timeSec}
          progress={progress}
          beats={cameraBeats}
          startDeg={cameraOrbitStartDeg}
          endDeg={cameraOrbitEndDeg}
        />
        <ambientLight intensity={0.45} color="#b8cde8" />
        <hemisphereLight args={['#a9d2ff', '#0b1020', 0.85]} />
        <directionalLight position={[9, 14, 10]} intensity={2.6} color="#fff7eb" />
        <directionalLight position={[-10, 6, -8]} intensity={1.8} color={cyanHex} />
        <pointLight position={[-6, 4.5, -4]} intensity={4.0 + 1.8 * beatPulse} color={cyanHex} distance={28} />
        <pointLight position={[6, 4.0, 5]} intensity={3.2 + 1.5 * beatPulse} color={primaryHex} distance={26} />

        <group position={[0, -0.7, 0]}>
          <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.02, 0]}>
            <planeGeometry args={[18, 18]} />
            <shaderMaterial
              vertexShader={SUBSTRATE_VERTEX_SHADER}
              fragmentShader={SUBSTRATE_FRAGMENT_SHADER}
              uniforms={shaderUniforms}
              transparent
            />
          </mesh>

          {topology === 'server_stack' ? (
            <ServerStackHighTech
              progress={progress}
              timeSec={timeSec}
              beatPulse={beatPulse}
              unitCount={unitCount}
              alertUnitIndex={alertUnitIndex}
              primaryHex={primaryHex}
              alertHex={alertHex}
              cyanHex={cyanHex}
            />
          ) : topology === 'network_mesh' ? (
            <NetworkMeshHighTech
              timeSec={timeSec}
              beatPulse={beatPulse}
              unitCount={unitCount}
              alertUnitIndex={alertUnitIndex}
              primaryHex={primaryHex}
              alertHex={alertHex}
              cyanHex={cyanHex}
            />
          ) : (
            <GpuClusterHighTech
              progress={progress}
              timeSec={timeSec}
              beatPulse={beatPulse}
              activeRatio={activeRatio}
              primaryHex={primaryHex}
              cyanHex={cyanHex}
              alertHex={alertHex}
            />
          )}
        </group>

        <StudioPbrAndBloom bloomStrength={bloomStrength} frame={frame} />
      </ThreeCanvas>

      {/* Editorial Engineering Header */}
      <div
        style={{
          position: 'absolute',
          top: 68,
          left: 100,
          right: 100,
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'flex-start',
          opacity: headerOp,
          pointerEvents: 'none',
        }}
      >
        <div style={{ maxWidth: 960 }}>
          <div
            style={{
              fontFamily: art.fontMono,
              fontSize: 15,
              fontWeight: 700,
              letterSpacing: '0.2em',
              color: cyanHex,
              textTransform: 'uppercase',
              marginBottom: 8,
            }}
          >
            {eyebrow}
          </div>
          <div
            style={{
              fontFamily: art.fontDisplay,
              fontSize: 50,
              fontWeight: 800,
              letterSpacing: '-0.03em',
              color: art.inkPrimary,
              lineHeight: 1.06,
              textShadow: '0 4px 28px rgba(0, 0, 0, 0.72)',
            }}
          >
            {title}
          </div>
        </div>

        {sourceLabel && (
          <div
            style={{
              fontFamily: art.fontMono,
              fontSize: 14,
              letterSpacing: '0.1em',
              color: art.inkMuted,
              textTransform: 'uppercase',
              borderTop: '2px solid rgba(56,217,245,0.35)',
              paddingTop: 8,
              maxWidth: 420,
              textAlign: 'right',
            }}
          >
            {sourceLabel}
          </div>
        )}
      </div>

      {/* Surgical Hairline Side Callouts */}
      {callouts.map((c, idx) => {
        const appearSec = c.appearAtSec ?? 0.35 + idx * 0.32;
        const cOp = interpolate(timeSec, [appearSec, appearSec + 0.35], [0, 1], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
        });
        const isLeft = c.side === 'left';
        const col =
          c.accent === 'danger'
            ? art.accentAlert
            : c.accent === 'cyan'
              ? cyanHex
              : c.accent === 'success'
                ? '#2DD4BF'
                : primaryHex;
        return (
          <div
            key={`${c.label}-${idx}`}
            style={{
              position: 'absolute',
              bottom: 132 + Math.floor(idx / 2) * 114,
              left: isLeft ? 100 : undefined,
              right: isLeft ? undefined : 100,
              textAlign: isLeft ? 'left' : 'right',
              borderLeft: isLeft ? `3px solid ${col}` : undefined,
              borderRight: !isLeft ? `3px solid ${col}` : undefined,
              paddingLeft: isLeft ? 18 : 0,
              paddingRight: !isLeft ? 18 : 0,
              opacity: cOp,
              pointerEvents: 'none',
            }}
          >
            <div
              style={{
                fontFamily: art.fontMono,
                fontSize: 14,
                letterSpacing: '0.16em',
                color: art.inkMuted,
                textTransform: 'uppercase',
              }}
            >
              {c.label}
            </div>
            <div
              style={{
                fontFamily: art.fontMono,
                fontSize: 36,
                fontWeight: 800,
                color: art.inkPrimary,
                fontVariantNumeric: 'tabular-nums',
                textShadow: `0 0 24px ${col}55`,
              }}
            >
              {c.value}
            </div>
          </div>
        );
      })}

      {transitionFx && <TransitionOverlay kind={transitionFx} />}
      {overlay && <StampTitle art={art} spec={overlay} durationInFrames={durationInFrames} />}
    </AbsoluteFill>
  );
};
