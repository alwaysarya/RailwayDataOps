import { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { prefersReducedMotion, onReducedMotionChange } from '../../lib/motion';

/**
 * RailNetwork — a restrained, selective Three.js scene used only as the
 * dashboard's focal visual.
 *
 * Design goals:
 *  - one thin perspective field of stations + track connections
 *  - a few slow, purposeful pulses travelling the tracks (no constant noise)
 *  - pointer parallax with a tiny amplitude
 *  - zero work when the tab is hidden or the canvas is off-screen
 *  - full disposal on unmount
 *  - static single frame for prefers-reduced-motion
 *  - graceful CSS/SVG fallback when WebGL is unavailable
 */

type Palette = {
  line: number;
  node: number;
  accent: number;
  glow: number;
  bgTop: number;
};

function readPalette(): Palette {
  const dark =
    typeof document !== 'undefined' && document.documentElement.getAttribute('data-theme') === 'dark';
  return dark
    ? { line: 0x2f6f9f, node: 0x9ad6ff, accent: 0x0a84ff, glow: 0x3ea6ff, bgTop: 0x05070b }
    : { line: 0x9db7cf, node: 0x1d4f74, accent: 0x0071e3, glow: 0x4aa3ff, bgTop: 0xf2f6fb };
}

function makeGlowTexture(): THREE.CanvasTexture {
  const size = 128;
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');
  if (ctx) {
    const g = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
    g.addColorStop(0, 'rgba(255,255,255,1)');
    g.addColorStop(0.22, 'rgba(255,255,255,0.85)');
    g.addColorStop(0.55, 'rgba(255,255,255,0.18)');
    g.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, size, size);
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.needsUpdate = true;
  return texture;
}

/** Deterministic pseudo-random so the layout is stable across re-renders. */
function seeded(seed: number): () => number {
  let s = seed;
  return () => {
    s = (s * 1664525 + 1013904223) % 4294967296;
    return s / 4294967296;
  };
}

export function RailNetwork({ className = '' }: { className?: string }) {
  const mountRef = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const mount = mountRef.current;
    if (!mount) return;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'low-power' });
    } catch {
      setFailed(true);
      return;
    }

    const reduced = prefersReducedMotion();
    let palette = readPalette();
    renderer.setClearColor(0x000000, 0);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.domElement.setAttribute('aria-hidden', 'true');
    renderer.domElement.style.display = 'block';
    renderer.domElement.style.width = '100%';
    renderer.domElement.style.height = '100%';
    mount.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 100);
    camera.position.set(0, 4.4, 13.5);
    camera.lookAt(0, 0, 0);

    const group = new THREE.Group();
    scene.add(group);

    const rand = seeded(20260412);
    const NODE_COUNT = 17;
    const nodes: THREE.Vector3[] = [];
    for (let i = 0; i < NODE_COUNT; i += 1) {
      const t = i / (NODE_COUNT - 1);
      nodes.push(
        new THREE.Vector3(
          (t - 0.5) * 17 + (rand() - 0.5) * 1.6,
          (rand() - 0.5) * 5.2,
          (rand() - 0.5) * 4.2,
        ),
      );
    }
    // A small number of hubs get the accent treatment.
    const hubs = new Set([2, 7, 11, 15]);
    nodes.forEach((n, i) => {
      if (hubs.has(i)) n.y *= 0.55;
    });

    const nodePositions = new Float32Array(NODE_COUNT * 3);
    const nodeColors = new Float32Array(NODE_COUNT * 3);
    const accent = new THREE.Color();
    const base = new THREE.Color();
    nodes.forEach((n, i) => {
      nodePositions[i * 3] = n.x;
      nodePositions[i * 3 + 1] = n.y;
      nodePositions[i * 3 + 2] = n.z;
      const c = hubs.has(i) ? accent : base;
      nodeColors[i * 3] = c.r;
      nodeColors[i * 3 + 1] = c.g;
      nodeColors[i * 3 + 2] = c.b;
    });

    const nodeGeometry = new THREE.BufferGeometry();
    nodeGeometry.setAttribute('position', new THREE.BufferAttribute(nodePositions, 3));
    nodeGeometry.setAttribute('color', new THREE.BufferAttribute(nodeColors, 3));
    const glowTexture = makeGlowTexture();
    const nodeMaterial = new THREE.PointsMaterial({
      size: 0.62,
      map: glowTexture,
      transparent: true,
      depthWrite: false,
      vertexColors: true,
      blending: THREE.AdditiveBlending,
      sizeAttenuation: true,
      opacity: 0.95,
    });
    const points = new THREE.Points(nodeGeometry, nodeMaterial);
    group.add(points);

    // Connect each node to its two nearest neighbours — reads as a network,
    // not a fully-connected mesh.
    const edgeVertices: number[] = [];
    const connections: Array<[number, number]> = [];
    const seen = new Set<string>();
    nodes.forEach((a, i) => {
      const nearest = nodes
        .map((b, j) => ({ j, d: a.distanceToSquared(b) }))
        .filter((x) => x.j !== i)
        .sort((x, y) => x.d - y.d)
        .slice(0, 2);
      nearest.forEach(({ j }) => {
        const key = i < j ? `${i}-${j}` : `${j}-${i}`;
        if (seen.has(key)) return;
        seen.add(key);
        connections.push([i, j]);
        edgeVertices.push(a.x, a.y, a.z, nodes[j].x, nodes[j].y, nodes[j].z);
      });
    });

    const edgeGeometry = new THREE.BufferGeometry();
    edgeGeometry.setAttribute('position', new THREE.Float32BufferAttribute(edgeVertices, 3));
    const edgeMaterial = new THREE.LineBasicMaterial({
      transparent: true,
      opacity: 0.34,
      depthWrite: false,
    });
    const edges = new THREE.LineSegments(edgeGeometry, edgeMaterial);
    group.add(edges);

    // Two long, gentle routes that give the field a railway feel.
    const routeCurves = [
      new THREE.CatmullRomCurve3([
        new THREE.Vector3(-9, -1.4, 1.2),
        new THREE.Vector3(-3.5, 0.9, -0.6),
        new THREE.Vector3(2, -0.7, 0.8),
        new THREE.Vector3(8.5, 1.3, -1.1),
      ]),
      new THREE.CatmullRomCurve3([
        new THREE.Vector3(-8, 2.1, -1.6),
        new THREE.Vector3(-1.5, -0.4, 1.1),
        new THREE.Vector3(4.5, 2.2, -0.4),
        new THREE.Vector3(9, -0.9, 1.4),
      ]),
    ];
    const routeGroup = new THREE.Group();
    group.add(routeGroup);
    const routeMaterials: THREE.LineBasicMaterial[] = [];
    routeCurves.forEach((curve) => {
      const material = new THREE.LineBasicMaterial({ transparent: true, opacity: 0.18, depthWrite: false });
      routeMaterials.push(material);
      const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints(curve.getPoints(72)), material);
      routeGroup.add(line);
    });

    // Slow pulses travelling the curves.
    const pulseGeometry = new THREE.SphereGeometry(0.075, 10, 10);
    const pulses: Array<{ mesh: THREE.Mesh; curve: THREE.CatmullRomCurve3; offset: number; speed: number }> = [];
    routeCurves.forEach((curve, i) => {
      const material = new THREE.MeshBasicMaterial({ transparent: true, opacity: 0.9 });
      const mesh = new THREE.Mesh(pulseGeometry, material);
      mesh.position.copy(curve.getPointAt((i * 0.37) % 1));
      routeGroup.add(mesh);
      pulses.push({ mesh, curve, offset: i * 0.37, speed: 0.035 + i * 0.012 });
    });

    const applyPalette = () => {
      palette = readPalette();
      base.setHex(palette.node);
      accent.setHex(palette.accent);
      nodes.forEach((_, i) => {
        const c = hubs.has(i) ? accent : base;
        nodeColors[i * 3] = c.r;
        nodeColors[i * 3 + 1] = c.g;
        nodeColors[i * 3 + 2] = c.b;
      });
      (nodeGeometry.getAttribute('color') as THREE.BufferAttribute).needsUpdate = true;
      nodeMaterial.color.setHex(0xffffff);
      nodeMaterial.needsUpdate = true;
      edgeMaterial.color.setHex(palette.line);
      routeMaterials.forEach((m) => m.color.setHex(palette.line));
      pulses.forEach((p) => (p.mesh.material as THREE.MeshBasicMaterial).color.setHex(palette.glow));
    };
    applyPalette();

    const resize = () => {
      const { clientWidth, clientHeight } = mount;
      const w = Math.max(clientWidth, 1);
      const h = Math.max(clientHeight, 1);
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    };
    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(mount);

    const themeObserver = new MutationObserver(applyPalette);
    themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });

    // Pointer parallax — small and damped.
    const pointer = { x: 0, y: 0 };
    const target = { x: 0, y: 0 };
    const onPointerMove = (event: PointerEvent) => {
      const rect = mount.getBoundingClientRect();
      target.x = ((event.clientX - rect.left) / rect.width - 0.5) * 2;
      target.y = ((event.clientY - rect.top) / rect.height - 0.5) * 2;
    };
    const onPointerLeave = () => {
      target.x = 0;
      target.y = 0;
    };
    mount.addEventListener('pointermove', onPointerMove);
    mount.addEventListener('pointerleave', onPointerLeave);

    let raf = 0;
    let running = true;
    let visible = true;
    let clock = 0;
    let last = 0;

    const draw = (dt: number) => {
      clock += dt;
      pointer.x += (target.x - pointer.x) * 0.045;
      pointer.y += (target.y - pointer.y) * 0.045;

      group.rotation.y = pointer.x * 0.12;
      group.rotation.x = -0.06 + pointer.y * 0.05;
      group.position.y = Math.sin(clock * 0.35) * 0.14;

      const breathe = 0.9 + Math.sin(clock * 0.7) * 0.06;
      nodeMaterial.size = 0.62 * breathe;
      routeMaterials.forEach((m, i) => {
        m.opacity = 0.16 + Math.sin(clock * 0.5 + i) * 0.045;
      });

      pulses.forEach((pulse) => {
        const t = (pulse.offset + clock * pulse.speed) % 1;
        pulse.mesh.position.copy(pulse.curve.getPointAt(t));
        const fade = Math.sin(t * Math.PI);
        (pulse.mesh.material as THREE.MeshBasicMaterial).opacity = 0.25 + fade * 0.7;
      });

      renderer.render(scene, camera);
    };

    const loop = (time: number) => {
      if (!running) return;
      raf = requestAnimationFrame(loop);
      if (!visible) return;
      const dt = Math.min((time - last) / 1000 || 0, 0.05);
      last = time;
      draw(dt);
    };

    draw(0);
    if (!reduced) {
      last = performance.now();
      raf = requestAnimationFrame(loop);
    }

    // Pause work entirely when hidden or scrolled away.
    const onVisibility = () => {
      if (document.hidden) {
        visible = false;
        if (running && !reduced) {
          cancelAnimationFrame(raf);
          running = false;
        }
      } else if (!visible || !running) {
        visible = true;
        if (!reduced) {
          running = true;
          last = performance.now();
          raf = requestAnimationFrame(loop);
        }
      }
    };
    document.addEventListener('visibilitychange', onVisibility);

    const io = new IntersectionObserver(
      ([entry]) => {
        visible = entry.isIntersecting && !document.hidden;
      },
      { threshold: 0.01 },
    );
    io.observe(mount);

    const unsubscribeMotion = onReducedMotionChange((isReduced) => {
      if (isReduced) {
        cancelAnimationFrame(raf);
        running = false;
        draw(0);
        renderer.render(scene, camera);
      } else if (!running) {
        running = true;
        last = performance.now();
        raf = requestAnimationFrame(loop);
      }
    });

    // Ensure a refresh once the WebGL canvas changes layout.
    const refresh = window.setTimeout(() => resize(), 120);

    return () => {
      window.clearTimeout(refresh);
      running = false;
      cancelAnimationFrame(raf);
      unsubscribeMotion();
      io.disconnect();
      ro.disconnect();
      themeObserver.disconnect();
      document.removeEventListener('visibilitychange', onVisibility);
      mount.removeEventListener('pointermove', onPointerMove);
      mount.removeEventListener('pointerleave', onPointerLeave);
      scene.traverse((object) => {
        const anyObject = object as THREE.Mesh;
        if (anyObject.geometry) anyObject.geometry.dispose();
        const material = (anyObject as THREE.Mesh).material as
          | THREE.Material
          | THREE.Material[]
          | undefined;
        if (Array.isArray(material)) material.forEach((m) => m.dispose());
        else material?.dispose();
      });
      glowTexture.dispose();
      renderer.dispose();
      if (renderer.domElement.parentNode === mount) mount.removeChild(renderer.domElement);
    };
  }, []);

  return (
    <div className={`rail-network ${className}`} ref={mountRef}>
      {failed && <RailNetworkFallback />}
    </div>
  );
}

function RailNetworkFallback() {
  return (
    <svg className="rail-network-fallback" viewBox="0 0 600 320" role="img" aria-label="Abstract railway network">
      <defs>
        <linearGradient id="rn-fade" x1="0" x2="1">
          <stop offset="0%" stopColor="currentColor" stopOpacity="0.05" />
          <stop offset="50%" stopColor="currentColor" stopOpacity="0.55" />
          <stop offset="100%" stopColor="currentColor" stopOpacity="0.05" />
        </linearGradient>
      </defs>
      {[
        'M20 250 C120 210 180 90 300 120 S480 60 580 90',
        'M10 190 C140 160 200 220 320 180 S500 210 590 150',
        'M40 110 C160 150 210 60 340 80 S520 130 600 40',
      ].map((d, i) => (
        <path key={d} d={d} fill="none" stroke="url(#rn-fade)" strokeWidth={i === 0 ? 1.6 : 1} />
      ))}
      {[
        [52, 232], [138, 190], [222, 128], [300, 120], [388, 96], [470, 72], [556, 92],
        [96, 168], [196, 202], [320, 180], [430, 202], [520, 156],
      ].map(([cx, cy], i) => (
        <circle key={i} cx={cx} cy={cy} r={i % 5 === 0 ? 3.4 : 2.2} fill="currentColor" opacity={i % 5 === 0 ? 0.85 : 0.38} />
      ))}
    </svg>
  );
}
