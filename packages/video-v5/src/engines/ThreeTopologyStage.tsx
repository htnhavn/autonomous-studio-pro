/**
 * @file ThreeTopologyStage.tsx
 * @description Engine A — Real 3D Hardware / Silicon / HBM Compute Topology Stage
 * powered by `@remotion/three` + Three.js + Custom GLSL Fragment Shaders.
 *
 * CRITICAL: 100% deterministic from `useCurrentFrame()` (ZERO `useFrame()` drift!).
 * Gives Track #1 Tech/AI videos ColdFusion / Nvidia Keynote / Lemmino 3D spatial depth
 * that generic flat "Claude + Remotion" templates cannot touch.
 */

import React, { useMemo } from 'react';
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { ThreeCanvas } from '@remotion/three';
import * as THREE from 'three';
import type { BrandTokens } from '../brand/tokens';

const SUBSTRATE_VERTEX_SHADER = /* glsl */ `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const SUBSTRATE_FRAGMENT_SHADER = /* glsl */ `
  uniform float uTime;
  uniform vec3 uColorA;
  uniform vec3 uColorB;
  varying vec2 vUv;

  void main() {
    vec2 grid = abs(fract(vUv * 24.0 - 0.5) - 0.5) / 0.035;
    float line = 1.0 - min(min(grid.x, grid.y), 1.0);

    // Travelling silicon bus wave radiating outward from GPU compute die
    float dist = length((vUv - 0.5) * 2.0);
    float pulse = smoothstep(0.08, 0.0, abs(fract(dist * 1.4 - uTime * 0.45) - 0.5));
    float radialFade = smoothstep(1.15, 0.15, dist);

    vec3 base = vec3(0.055, 0.068, 0.095);
    vec3 col = base + uColorA * line * 0.42 * radialFade + uColorB * pulse * 0.85 * radialFade;
    float alpha = clamp((0.62 + line * 0.38 + pulse * 0.45) * radialFade, 0.0, 0.96);
    gl_FragColor = vec4(col, alpha);
  }
`;

interface SiliconScene3DProps {
  progress: number;
  timeSec: number;
  variant: 'gpu-hbm-wall' | 'cluster-nvlink';
}

const SiliconScene3D: React.FC<SiliconScene3DProps> = ({ progress, timeSec, variant }) => {
  // Deterministic orbital camera coordinates computed cleanly from frame progress
  const camAngle = interpolate(progress, [0, 1], [-0.52, 0.32], { easing: Easing.inOut(Easing.sin) });
  const camRadius = interpolate(progress, [0, 1], [12.4, 10.6], { easing: Easing.out(Easing.cubic) });
  const camY = interpolate(progress, [0, 1], [6.6, 5.1]);

  const shaderUniforms = useMemo(
    () => ({
      uTime: { value: timeSec },
      uColorA: { value: new THREE.Color('#38D9F5') },
      uColorB: { value: new THREE.Color('#F5A623') },
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [],
  );
  shaderUniforms.uTime.value = timeSec;

  // HBM3E stacked memory towers flanking the central GPU compute die
  const hbmStacks = useMemo(
    () => [
      { pos: [-3.4, 0, -1.6] as [number, number, number], label: 'HBM3E-0' },
      { pos: [-3.4, 0, 0.0] as [number, number, number], label: 'HBM3E-1' },
      { pos: [-3.4, 0, 1.6] as [number, number, number], label: 'HBM3E-2' },
      { pos: [3.4, 0, -1.6] as [number, number, number], label: 'HBM3E-3' },
      { pos: [3.4, 0, 0.0] as [number, number, number], label: 'HBM3E-4' },
      { pos: [3.4, 0, 1.6] as [number, number, number], label: 'HBM3E-5' },
    ],
    [],
  );

  // Optical data packets moving from HBM stacks to central compute die
  const packets = useMemo(() => {
    const arr: Array<{ x: number; y: number; z: number; color: string }> = [];
    for (let s = 0; s < hbmStacks.length; s++) {
      const [hx, , hz] = hbmStacks[s].pos;
      const dir = hx < 0 ? 1 : -1;
      for (let p = 0; p < 3; p++) {
        const phase = (timeSec * 0.72 + s * 0.17 + p * 0.33) % 1.0;
        const x = hx + dir * phase * 2.15;
        const y = 0.24 + Math.sin(phase * Math.PI) * 0.32;
        arr.push({
          x,
          y,
          z: hz,
          color: p % 2 === 0 ? '#38D9F5' : '#F5A623',
        });
      }
    }
    return arr;
  }, [hbmStacks, timeSec]);

  // 8x8 SM Compute Core array on top of the central silicon die
  const smCores = useMemo(() => {
    const cores: Array<{ x: number; z: number; active: boolean }> = [];
    for (let r = 0; r < 6; r++) {
      for (let c = 0; c < 6; c++) {
        const idx = r * 6 + c;
        // In "gpu-hbm-wall" mode, show only ~12% of ALU cores lit (starved by memory bandwidth!)
        const active =
          variant === 'gpu-hbm-wall'
            ? (idx + Math.floor(timeSec * 5)) % 9 === 0
            : (idx + Math.floor(timeSec * 6)) % 2 === 0;
        cores.push({
          x: -1.25 + c * 0.5,
          z: -1.25 + r * 0.5,
          active,
        });
      }
    }
    return cores;
  }, [timeSec, variant]);

  return (
    <>
      <perspectiveCamera
        position={[Math.sin(camAngle) * camRadius, camY, Math.cos(camAngle) * camRadius]}
        fov={36}
        near={0.1}
        far={100}
        onUpdate={(self) => {
          self.lookAt(0, 0.5, 0);
          self.updateProjectionMatrix();
        }}
      />
      <ambientLight intensity={0.72} color="#c8d6eb" />
      <directionalLight position={[7, 13, 8]} intensity={2.1} color="#fff5e6" />
      <pointLight position={[-6, 5, -4]} intensity={3.2} color="#38D9F5" distance={26} />
      <pointLight position={[5, 4, 5]} intensity={2.6} color="#F5A623" distance={24} />

      <group position={[0, -0.55, 0]}>

      {/* Custom GLSL Silicon Interposer Bus Plane */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.02, 0]}>
        <planeGeometry args={[14, 14]} />
        <shaderMaterial
          vertexShader={SUBSTRATE_VERTEX_SHADER}
          fragmentShader={SUBSTRATE_FRAGMENT_SHADER}
          uniforms={shaderUniforms}
          transparent
        />
      </mesh>

      {/* Main CoWoS Interposer Package Slab */}
      <mesh position={[0, 0.08, 0]}>
        <boxGeometry args={[9.2, 0.16, 5.4]} />
        <meshStandardMaterial color="#11151E" metalness={0.78} roughness={0.32} />
      </mesh>

      {/* Central GPU Compute Die */}
      <group position={[0, 0.34, 0]}>
        <mesh>
          <boxGeometry args={[3.4, 0.34, 3.4]} />
          <meshStandardMaterial color="#171C28" metalness={0.85} roughness={0.22} />
        </mesh>
        {/* Architectural wireframe cage */}
        <mesh>
          <boxGeometry args={[3.46, 0.38, 3.46]} />
          <meshBasicMaterial color="#38D9F5" wireframe transparent opacity={0.22} />
        </mesh>
        {/* Compute SM Cores (mostly starved dark in memory-wall mode) */}
        {smCores.map((core, i) => (
          <mesh key={i} position={[core.x, 0.21, core.z]}>
            <boxGeometry args={[0.36, 0.09, 0.36]} />
            <meshStandardMaterial
              color={core.active ? '#F5A623' : '#1E2433'}
              emissive={core.active ? '#F5A623' : '#000000'}
              emissiveIntensity={core.active ? 1.6 : 0}
              metalness={0.6}
              roughness={0.25}
            />
          </mesh>
        ))}
      </group>

      {/* 6 Stacked HBM3E DRAM Towers (8 layers each) */}
      {hbmStacks.map((stack, sIdx) => {
        const rise = interpolate(progress, [0, 0.28], [0.25, 1.0], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
          easing: Easing.out(Easing.cubic),
        });
        return (
          <group key={stack.label} position={stack.pos}>
            {Array.from({ length: 6 }).map((_, layer) => {
              const isHot = (layer + sIdx + Math.floor(timeSec * 3)) % 3 === 0;
              return (
                <mesh
                  key={layer}
                  position={[0, 0.24 + layer * 0.24 * rise, 0]}
                >
                  <boxGeometry args={[1.15, 0.16, 1.15]} />
                  <meshStandardMaterial
                    color={isHot ? '#1A3B47' : '#141925'}
                    emissive={isHot ? '#38D9F5' : '#081822'}
                    emissiveIntensity={isHot ? 0.75 : 0.18}
                    metalness={0.72}
                    roughness={0.28}
                  />
                </mesh>
              );
            })}
          </group>
        );
      })}

      {/* Glowing Data Packets Crossing the Narrow Interposer Bus */}
      {packets.map((pkt, idx) => (
        <mesh key={idx} position={[pkt.x, pkt.y, pkt.z]}>
          <boxGeometry args={[0.24, 0.09, 0.09]} />
          <meshBasicMaterial color={pkt.color} />
        </mesh>
      ))}
      </group>
    </>
  );
};

export const ThreeTopologyStage: React.FC<{
  brand: BrandTokens;
  payload: Record<string, unknown>;
  durationInFrames: number;
}> = ({ brand, payload, durationInFrames }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const progress = frame / Math.max(1, durationInFrames - 1);
  const timeSec = frame / fps;

  const title = String(payload.title ?? 'CoWoS SILICON INTERPOSER');
  const eyebrow = String(payload.eyebrow ?? 'HARDWARE TOPOLOGY // 3D CUTAWAY');
  const callouts =
    (payload.callouts as Array<{ label: string; value: string; side: 'left' | 'right'; accent?: string }>) ?? [];
  const variant = (payload.variant as 'gpu-hbm-wall' | 'cluster-nvlink') ?? 'gpu-hbm-wall';

  const headerOp = interpolate(frame, [4, 18], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });

  return (
    <AbsoluteFill>
      {/* Full-bleed deterministic Three.js WebGL 3D scene */}
      <ThreeCanvas
        width={width}
        height={height}
        camera={{ position: [0, 6.2, 10.4], fov: 36 }}
        style={{ background: 'transparent' }}
      >
        <SiliconScene3D progress={progress} timeSec={timeSec} variant={variant} />
      </ThreeCanvas>

      {/* Clean orthographic engineering HUD overlaid cleanly in negative space */}
      <div
        style={{
          position: 'absolute',
          top: 108,
          left: 78,
          maxWidth: 740,
          opacity: headerOp,
        }}
      >
        <div
          style={{
            fontFamily: brand.fontMono,
            fontSize: 14,
            letterSpacing: '0.2em',
            color: brand.accentSecondary,
            textTransform: 'uppercase',
            marginBottom: 10,
          }}
        >
          {eyebrow}
        </div>
        <div
          style={{
            fontFamily: brand.fontDisplay,
            fontSize: 48,
            fontWeight: 700,
            letterSpacing: '-0.03em',
            color: brand.inkPrimary,
            lineHeight: 1.06,
          }}
        >
          {title}
        </div>
      </div>

      {/* Surgical side telemetry callouts anchored to hairlines (no rounded boxes) */}
      {callouts.map((c, idx) => {
        const cOp = interpolate(frame, [16 + idx * 10, 30 + idx * 10], [0, 1], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
        });
        const isLeft = c.side === 'left';
        const accent =
          c.accent === 'danger'
            ? brand.accentDanger
            : c.accent === 'cyan'
              ? brand.accentSecondary
              : brand.accentPrimary;
        return (
          <div
            key={c.label}
            style={{
              position: 'absolute',
              bottom: 118 + (idx % 2) * 116,
              left: isLeft ? 78 : undefined,
              right: isLeft ? undefined : 78,
              textAlign: isLeft ? 'left' : 'right',
              borderLeft: isLeft ? `2px solid ${accent}` : undefined,
              borderRight: !isLeft ? `2px solid ${accent}` : undefined,
              paddingLeft: isLeft ? 18 : 0,
              paddingRight: !isLeft ? 18 : 0,
              opacity: cOp,
            }}
          >
            <div
              style={{
                fontFamily: brand.fontMono,
                fontSize: 13,
                letterSpacing: '0.16em',
                color: brand.inkMuted,
                textTransform: 'uppercase',
              }}
            >
              {c.label}
            </div>
            <div
              style={{
                fontFamily: brand.fontMono,
                fontSize: 34,
                fontWeight: 700,
                color: brand.inkPrimary,
                fontVariantNumeric: 'tabular-nums',
              }}
            >
              {c.value}
            </div>
          </div>
        );
      })}
    </AbsoluteFill>
  );
};
