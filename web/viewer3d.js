import * as THREE from "three";
import { GLTFLoader } from "/assets/vendor/loaders/GLTFLoader.js";
import { DRACOLoader } from "/assets/vendor/loaders/DRACOLoader.js";
import { RoomEnvironment } from "/assets/vendor/utils/RoomEnvironment.js";

// Лёгкий 3D-просмотр: создаётся только при открытии окна, останавливается при закрытии.
export function createViewer(container, modelUrl, onStatus) {
  const width = Math.max(260, container.clientWidth || 480);
  const height = Math.max(260, container.clientHeight || 420);

  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power" });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  renderer.setSize(width, height);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.1;
  renderer.domElement.className = "viewer-canvas";
  container.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const pmrem = new THREE.PMREMGenerator(renderer);
  const room = new RoomEnvironment();
  scene.environment = pmrem.fromScene(room, 0.04).texture;
  room.dispose?.();
  pmrem.dispose?.();

  const camera = new THREE.PerspectiveCamera(28, width / height, 0.01, 50);
  camera.position.set(0, 0.15, 5.4);

  scene.add(new THREE.HemisphereLight(0xffffff, 0x20222c, 0.7));
  const key = new THREE.DirectionalLight(0xffffff, 1.5);
  key.position.set(2.5, 3, 4);
  scene.add(key);
  const rim = new THREE.PointLight(0xaa98ff, 6, 9);
  rim.position.set(-2.5, 1.2, -1.5);
  scene.add(rim);

  const pivot = new THREE.Group();
  scene.add(pivot);

  const draco = new DRACOLoader();
  draco.setDecoderPath("/assets/vendor/draco/");
  const loader = new GLTFLoader();
  loader.setDRACOLoader(draco);

  let disposed = false;
  let raf = 0;
  let last = performance.now();
  let idleSince = 0;
  let dragging = false;
  let lastX = 0;
  let velocity = 0;
  const SPIN = 0.45;

  loader.load(
    modelUrl,
    (gltf) => {
      if (disposed) return;
      const object = gltf.scene;
      object.updateMatrixWorld(true);
      const box = new THREE.Box3().setFromObject(object);
      const size = new THREE.Vector3();
      const center = new THREE.Vector3();
      box.getSize(size);
      box.getCenter(center);
      object.position.sub(center);
      pivot.add(object);
      pivot.scale.setScalar(2.3 / Math.max(size.x, size.y, size.z, 0.0001));
      onStatus?.("ready");
    },
    undefined,
    (error) => {
      if (!disposed) onStatus?.("error", error);
    }
  );

  const canvas = renderer.domElement;
  canvas.addEventListener("pointerdown", (event) => {
    dragging = true;
    lastX = event.clientX;
    velocity = 0;
    canvas.setPointerCapture?.(event.pointerId);
  });
  canvas.addEventListener("pointermove", (event) => {
    if (!dragging) return;
    const dx = event.clientX - lastX;
    lastX = event.clientX;
    velocity = dx * 0.012;
    pivot.rotation.y += velocity;
  });
  const release = () => {
    dragging = false;
    idleSince = performance.now();
  };
  canvas.addEventListener("pointerup", release);
  canvas.addEventListener("pointercancel", release);
  canvas.addEventListener("pointerleave", () => {
    if (dragging) release();
  });

  const tick = (now) => {
    if (disposed) return;
    const dt = Math.min((now - last) / 1000, 0.05);
    last = now;
    if (!dragging) {
      if (Math.abs(velocity) > 0.0005) {
        pivot.rotation.y += velocity;
        velocity *= 0.92;
      } else if (now - idleSince > 900) {
        pivot.rotation.y += SPIN * dt;
      }
    }
    renderer.render(scene, camera);
    raf = requestAnimationFrame(tick);
  };
  raf = requestAnimationFrame(tick);

  return {
    dispose() {
      if (disposed) return;
      disposed = true;
      cancelAnimationFrame(raf);
      scene.traverse((child) => {
        if (child.isMesh) {
          child.geometry?.dispose?.();
          const materials = Array.isArray(child.material) ? child.material : [child.material];
          materials.forEach((material) => material?.dispose?.());
        }
      });
      draco.dispose?.();
      renderer.dispose();
      renderer.forceContextLoss?.();
      container.innerHTML = "";
    },
  };
}
