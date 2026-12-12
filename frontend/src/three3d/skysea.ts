// Gökyüzü kubbesi ve prosedürel dalgalı deniz (yerel shader; dış varlık yok). Tamamı TEMSİLİ görseldir.
import * as THREE from "three";

export const SKY = { zenith: new THREE.Color("#2f6fb0"), horizon: new THREE.Color("#c9dbe8"), fog: new THREE.Color("#c3d6e3") };
export const SUN_DIR = new THREE.Vector3(0.45, 0.55, -0.7).normalize();

export function makeSky(): THREE.Mesh {
  const m = new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, fog: false,
    uniforms: { uZen: { value: SKY.zenith }, uHor: { value: SKY.horizon }, uSun: { value: SUN_DIR } },
    vertexShader: `varying vec3 vDir; void main(){ vDir = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0);
      #ifdef USE_LOGDEPTHBUF
      #endif
    }`,
    fragmentShader: `uniform vec3 uZen; uniform vec3 uHor; uniform vec3 uSun; varying vec3 vDir;
      void main(){ float h = max(vDir.y, 0.0);
        vec3 c = mix(uHor, uZen, pow(h, 0.45));
        float s = max(dot(normalize(vDir), uSun), 0.0);
        c += vec3(1.0,0.92,0.75) * (pow(s, 900.0) * 3.0 + pow(s, 12.0) * 0.18);
        if (vDir.y < 0.0) c = uHor;
        gl_FragColor = vec4(c, 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });
  const sky = new THREE.Mesh(new THREE.SphereGeometry(30000, 32, 16), m);
  sky.renderOrder = -10;
  sky.frustumCulled = false;
  return sky;
}

export function makeSea(): { mesh: THREE.Mesh; uniforms: Record<string, THREE.IUniform> } {
  const uniforms: Record<string, THREE.IUniform> = {
    ...THREE.UniformsUtils.clone(THREE.UniformsLib.fog),
    uTime: { value: 0 }, uOff: { value: new THREE.Vector2() }, uSun: { value: SUN_DIR },
    uDeep: { value: new THREE.Color("#0a3550") }, uShal: { value: new THREE.Color("#1e6c80") }, uSky: { value: SKY.horizon },
  };
  const mat = new THREE.ShaderMaterial({
    uniforms, fog: true,
    vertexShader: `#include <common>
      #include <fog_pars_vertex>
      #include <logdepthbuf_pars_vertex>
      varying vec3 vW;
      void main(){ vec4 wp = modelMatrix * vec4(position, 1.0); vW = wp.xyz; vec4 mvPosition = viewMatrix * wp;
        gl_Position = projectionMatrix * mvPosition;
        #include <logdepthbuf_vertex>
        #include <fog_vertex>
      }`,
    fragmentShader: `#include <common>
      #include <fog_pars_fragment>
      #include <logdepthbuf_pars_fragment>
      uniform float uTime; uniform vec2 uOff; uniform vec3 uSun; uniform vec3 uDeep; uniform vec3 uShal; uniform vec3 uSky;
      varying vec3 vW;
      vec2 wv(vec2 p, vec2 d, float f, float a, float s){ float ph = dot(p, d) * f + uTime * s; return d * (a * f * cos(ph)); }
      void main(){
        #include <logdepthbuf_fragment>
        vec2 p = vW.xz + uOff;
        vec2 g = wv(p, normalize(vec2(1.0, 0.3)), 0.040, 0.55, 1.2) + wv(p, normalize(vec2(-0.4, 1.0)), 0.075, 0.30, 1.8)
               + wv(p, normalize(vec2(0.7, -0.8)), 0.16, 0.12, 2.6) + wv(p, normalize(vec2(-0.9, -0.25)), 0.33, 0.05, 3.5)
               + wv(p, normalize(vec2(0.2, 0.95)), 0.71, 0.02, 5.0);
        vec3 n = normalize(vec3(-g.x, 1.0, -g.y));
        vec3 V = normalize(cameraPosition - vW);
        float fr = pow(1.0 - max(dot(n, V), 0.0), 5.0);
        vec3 R = reflect(-V, n);
        float sp = pow(max(dot(R, uSun), 0.0), 220.0);
        vec3 c = mix(uDeep, uShal, clamp(0.45 + 0.6 * (n.x + n.z), 0.0, 1.0));
        c = mix(c, uSky, clamp(0.06 + 0.85 * fr, 0.0, 1.0)) + vec3(1.0, 0.95, 0.85) * sp * 1.6;
        gl_FragColor = vec4(c, 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
        #include <fog_fragment>
      }`,
  });
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(60000, 60000, 1, 1), mat);
  mesh.rotation.x = -Math.PI / 2;
  mesh.frustumCulled = false;
  return { mesh, uniforms };
}
