/**
 * 回放层：把一次 rollout 的事件日志逐步画到这个办公室里。
 *
 * 一条设计原则：**流动的是任务，不是人。**
 * 16 个 MBTI 待在各自工位上不动，任务作为一个会飞的包在工位之间移动。
 * 这既对应模型（座位固定、任务有持有者），也绕开了 office.moveAgent
 * 在目标座位被占时会抛错的限制——16 个工位全满，没法靠搬动物表现交接。
 */
import * as THREE from 'three';

/* ---------- 部署位置 ----------
 * 本地开发时站点和 API 是同一个 serve.py，两个 base 都是空串，下面这些就是原来的
 * 根绝对路径。公网上两者会分开：
 *   - 站点在 GitHub Pages 的子路径下（username.github.io/personspace/），
 *     `/runs/...` 会打到 username.github.io/runs/ 上去，404。所以要加 BASE。
 *   - API 在另一个域名上，而且要口令。所以要 API。
 * 值由 index.html 里的 window.PERSONSPACE 提供，不写就是本地那套。
 */
const CFG = (typeof window !== 'undefined' && window.PERSONSPACE) || {};
const BASE = (CFG.base || '').replace(/\/$/, '');      // 静态文件前缀
const API = (CFG.api || '').replace(/\/$/, '');        // API 前缀，空=同源
const TOKEN = CFG.token || '';
/** 给 API 的 URL 挂上口令。EventSource 发不了自定义头，所以只能走 query。 */
function apiUrl(path, params = {}) {
  const u = new URL(`${API}${path}`, location.href);
  for (const [k, v] of Object.entries(params)) u.searchParams.set(k, v);
  if (TOKEN) u.searchParams.set('token', TOKEN);
  return u.toString();
}
/** API 不在同源时，live 跑完的那局不在 Pages 的 index.json 里，别去拉。 */
const API_IS_REMOTE = Boolean(API);

const MBTI_SEAT = {
  INTJ: 'seat-11', INTP: 'seat-12', ENTJ: 'seat-05', ENTP: 'seat-06',
  INFJ: 'seat-13', INFP: 'seat-14', ENFJ: 'seat-15', ENFP: 'seat-16',
  ISTJ: 'seat-01', ISFJ: 'seat-02', ESTJ: 'seat-09', ESFJ: 'seat-10',
  ISTP: 'seat-03', ISFP: 'seat-07', ESTP: 'seat-04', ESFP: 'seat-08',
};

const C = {
  hold:    0x6f9b6a,   // 持有任务
  idle:    0xb9b4a6,   // 空闲
  bid:     0xd9a441,   // 出价中
  denied:  0x9a9a94,   // 抢输了
  reject:  0xc4604a,   // 拒收 / 退回
  done:    0x4f8f6d,   // 完成
  packet:  0x15151a,   // 任务包（黑：米白办公室上最显眼）
  msg:     0x8aa6c4,   // 消息
  credit:  0x7f77dd,   // 贡献被采纳
};

const office = await waitForOffice();
const scene = office.scene;

/**
 * 自愈：页面在视口为 0x0 时初始化的话，fit = Math.max(1, .95/aspect)
 * 会因为 0/0 变成 NaN，相机坐标随之全部 NaN，整个场景画不出来。
 * 页面自己的 resize 处理器只修 aspect、不重算位置，所以 NaN 会永久留下。
 */
function healCamera() {
  const c = office.camera;
  if (Number.isFinite(c.position.x)) return false;
  const w = innerWidth || document.documentElement.clientWidth || 1024;
  const h = innerHeight || document.documentElement.clientHeight || 768;
  c.aspect = w / h;
  const fit = Math.max(1, 0.95 / c.aspect);
  c.position.set(-15 * fit, 1.8 + 13.2 * fit, 20 * fit);
  c.updateProjectionMatrix();
  office.renderer?.setSize?.(w, h);
  // 光修 camera.position 不够：页面的 OrbitControls 自己的 target 也是 NaN，
  // 渲染循环里 controls.update() 会拿 NaN 的 target 把位置再算回 NaN。
  // 点一下页面自己的「参考视角」按钮，reference() 会把 position 和 target 一起重设成有限值。
  document.getElementById('reset')?.click();
  console.warn('[player] 相机坐标是 NaN（0x0 视口下初始化），已重建');
  return true;
}
healCamera();
addEventListener('resize', healCamera);

/* ---------- 投影方式 ----------
 * 页面的渲染循环用的是同一个 PerspectiveCamera 对象，换不成 OrthographicCamera，
 * 但可以接管它的投影矩阵自己写：
 *   正交 —— makeOrthographic，平行投影。这个场景本来就是等轴测小模型，
 *          正交下平行线保持平行，比透视干净。
 */
const cam = office.camera;
const origUpdate = cam.updateProjectionMatrix.bind(cam);
let projMode = 'ortho';   // 默认正交：这个场景本来就是等轴测小模型

/** 相机到轨道中心的距离。正交视锥的大小只能由它来定：用 position.length()（到世界原点）
 *  的话，右键平移也会改变这个值，于是平移会连带着缩放。 */
function orbitDistance() {
  const t = office.controls?.target;
  return t ? cam.position.distanceTo(t) : cam.position.length();
}

cam.updateProjectionMatrix = function () {
  origUpdate();
  const halfFov = Math.tan(THREE.MathUtils.degToRad(cam.fov / 2));
  if (projMode === 'ortho') {
    const d = orbitDistance();
    const h = d * halfFov, w = h * cam.aspect;
    cam.projectionMatrix.makeOrthographic(-w, w, h, -h, cam.near, cam.far);
    cam.projectionMatrixInverse.copy(cam.projectionMatrix).invert();
  }
};

function applyProjection() { cam.updateProjectionMatrix(); }

/* 正交下相机离得远近本身不改变成像，滚轮要生效，缩放必须落到正交视锥上。
 * 而 OrbitControls 只在相机是 OrthographicCamera 时才主动 updateProjectionMatrix——
 * 这里是被接管了投影矩阵的透视相机，dolly 完没人通知我们，于是滚轮看着像没反应。
 * 每帧比一次距离，变了就重算（tick 里调用）。 */
let lastOrbitDist = -1;
function syncOrthoZoom() {
  if (projMode !== 'ortho') return;
  const d = orbitDistance();
  if (Math.abs(d - lastOrbitDist) < 1e-3) return;
  lastOrbitDist = d;
  applyProjection();
}

// 页面在我接管投影之前就算好了矩阵，这里主动应用一次默认模式
applyProjection();

const layer = new THREE.Group();
layer.name = 'rollout playback layer';
layer.renderOrder = 999;
scene.add(layer);

/** 覆盖层要始终可见：办公室里到处是墙、隔板和家具，
 *  不关掉深度测试的话，标记一半时间被挡着，等于没画。 */
function overlay(obj) {
  obj.renderOrder = 1000;
  const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
  for (const m of mats) { if (m) { m.depthTest = false; m.depthWrite = false; } }
  return obj;
}

/* ---------- 工位锚点 ---------- */
const seatPos = new Map();
const seatInfo = new Map();     // 站着的人没有椅子，名牌要挂低一点
for (const s of office.getSeats()) {
  seatPos.set(s.id, new THREE.Vector3(s.position.x, s.position.y, s.position.z));
  seatInfo.set(s.id, s);
}
// team 模式会额外加一个无人格的 supervisor（SUP），它不占 16 个工位里的任何一个，
// 所以单独给它一个位置：任务板正下方，视觉上就是"站在板子前面分派"。
const SUP_POS = new THREE.Vector3(0, 2.4, 3.2);
const anchorOf = (who) =>
  who === 'SUP' ? SUP_POS : (seatPos.get(MBTI_SEAT[who]) || new THREE.Vector3(0, 2.4, 0));

/* 任务板：没有具体工位的事件（任务诞生、退回公共板）落在这里 */
const BOARD = new THREE.Vector3(0, 4.2, 2.5);

/* ---------- 状态环 ---------- */
const rings = new Map();
const ringFloat = [];   // 需要做旋转动画的那些环
function ringFor(mbti) {
  if (rings.has(mbti)) return rings.get(mbti);
  const g = overlay(new THREE.Mesh(
    new THREE.TorusGeometry(0.3, 0.05, 8, 28),
    new THREE.MeshBasicMaterial({ color: C.idle, transparent: true, opacity: 0.35 })
  ));
  g.rotation.x = -Math.PI / 2;
  const p = anchorOf(mbti);
  // 悬在头顶，不贴地；站着的人没有椅子，头顶低半截
  g.position.set(p.x, p.y + (seatInfo.get(MBTI_SEAT[mbti])?.standing ? 1.15 : 1.45), p.z);
  layer.add(g);
  rings.set(mbti, g);
  ringFloat.push(g);
  return g;
}
function setRing(mbti, color, opacity = 0.9) {
  const r = ringFor(mbti);
  r.material.color.setHex(color);
  r.material.opacity = opacity;
}

/* ---------- 16 个常驻 MBTI 名牌 ---------- */
function labelSprite(text) {
  const c = document.createElement('canvas');
  c.width = 256; c.height = 96;
  const x = c.getContext('2d');
  x.fillStyle = 'rgba(255,255,255,.82)';
  roundRect(x, 6, 6, 244, 84, 14); x.fill();
  x.strokeStyle = 'rgba(255,255,255,.18)'; x.lineWidth = 1.5; x.stroke();
  x.fillStyle = '#1d1d1f';
  x.font = '500 46px ui-sans-serif, system-ui, sans-serif';
  x.textAlign = 'center'; x.textBaseline = 'middle';
  x.fillText(text, 128, 48);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return overlay(new THREE.Sprite(
    new THREE.SpriteMaterial({ map: tex, transparent: true, depthTest: false })));
}

// 挂在场景根而不是 layer 下：layer 会被 reset() 整个清空，名牌是常驻的
const nameTags = new THREE.Group();
nameTags.name = 'MBTI name tags';
nameTags.renderOrder = 1000;
scene.add(nameTags);
for (const [mbti, seatId] of Object.entries(MBTI_SEAT)) {
  const sp = seatPos.get(seatId);
  if (!sp) continue;
  const tag = labelSprite(mbti);
  tag.scale.set(0.78, 0.29, 1);
  tag.position.set(sp.x, sp.y + (seatInfo.get(seatId)?.standing ? 1.42 : 1.95), sp.z);
  tag.userData.mbti = mbti;        // 「谁在场」要按人把牌子调暗
  nameTags.add(tag);
}
// SUP 的牌子只在 team 模式的 rollout 里才有意义，先建好、默认隐藏
const supTag = labelSprite('SUP');
supTag.scale.set(0.78, 0.29, 1);
supTag.position.set(SUP_POS.x, SUP_POS.y + 1.95, SUP_POS.z);
supTag.visible = false;
nameTags.add(supTag);

/* ---------- 谁在这一局里 ----------
 * 两种模式，场上看到的不一样：
 *   replay —— 回放历史 rollout，16 个人都在办公室里（那是这个场景的常态）。
 *   live   —— 现场配一局，只把选中的人放进办公室，其他工位是空的。
 * 直接显示/隐藏，不做淡出：既然「不在场」就是不在场，留一个半透明的影子
 * 反而让人以为他也参与了。
 */
const starOf = new Map();
let castGroup = null;      // 页面「Stars」按钮开关的就是这一组；名牌要跟着它显隐
{
  castGroup = office.root.getObjectByName('16 MBTI star models');
  // 按名字找不到就全场扫一遍；gallery 的那一份挂在 scene 上、不在 office.root 下，扫不到
  const hunt = castGroup || office.root;
  hunt.traverse((o) => {
    if (o.userData?.kind === 'mbti-star' && o.userData.mbti && !starOf.has(o.userData.mbti)) {
      starOf.set(o.userData.mbti, o);
    }
  });
}

/** keys = 这一局在场的人；传 null 表示 replay 模式，全员在场。 */
function setPresence(keys) {
  const here = keys ? new Set(keys) : null;
  for (const [mbti, star] of starOf) star.visible = !here || here.has(mbti);
  for (const tag of nameTags.children) {
    const m = tag.userData.mbti;
    if (!m) continue;                        // SUP 的牌子由 loadRun 自己管
    tag.visible = !here || here.has(m);
  }
}

/* ---------- 飞行的任务包 ---------- */
const flights = [];
function flyPacket(fromV, toV, { color = C.packet, dur = 0.9, bounce = false, dashed = false, size = 0.26,
                                 trace = false } = {}) {
  const box = overlay(new THREE.Mesh(
    new THREE.BoxGeometry(size, size, size),
    new THREE.MeshBasicMaterial({ color })
  ));
  layer.add(box);

  // 起终点抬到头顶高度，中段再拱起来——贴地飞会被家具吃掉
  const a = fromV.clone(); a.y += 1.45;
  const b = toV.clone();   b.y += 1.45;
  const mid = a.clone().lerp(b, 0.5);
  mid.y += Math.max(1.0, a.distanceTo(b) * 0.3);
  const curve = new THREE.QuadraticBezierCurve3(a, mid, b);

  // 留痕的那几条不要这根细线：下面的管子会盖在同一条曲线上，
  // 两条叠着只会让弧线边缘发毛。
  let trail = null;
  if (!trace) {
    trail = new THREE.Line(
      new THREE.BufferGeometry().setFromPoints(curve.getPoints(28)),
      dashed
        ? new THREE.LineDashedMaterial({ color, dashSize: 0.18, gapSize: 0.12,
                                         transparent: true, opacity: 0.8 })
        : new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.8 })
    );
    if (dashed) trail.computeLineDistances();
    overlay(trail);
    layer.add(trail);
  } else {
    addTrace(curve, color);
  }

  flights.push({ box, trail, curve, t: 0, dur, bounce });
}

/* ---------- 交接留痕 ----------
 * 任务真的换了人（accept / transfer / assign / submit_back）时留下的弧线。
 * 和 message、claim 那种一闪而过的细线不是一回事，两点不同：
 *
 * 1. 用 TubeGeometry，不用 Line。WebGL 里 `linewidth` 是被忽略的——
 *    LineBasicMaterial 画出来永远是 1px 的发丝，想让线「实」一点，
 *    只能给它真实的粗细，也就是沿曲线挤一根细管。
 * 2. 包飞到了，弧线不跟着消失。原地按 TRACE_HOLD 秒的满不透明度挂着，
 *    再用 TRACE_FADE 秒淡出。于是同一个时间片里好几条交接同时在画面上，
 *    「谁交给谁」才连得成一条链子；原来线随包一起淡掉，
 *    一眨眼就没了，只能看到最后一条。
 *
 * 末端加一个锥形箭头：弧线本身是对称的，没有箭头就读不出方向。
 * 同时在场的条数封顶 TRACE_MAX——swarm 一局几十次交接，
 * 全留着就是一团毛线球，老的先退场。
 */
const traces = [];
const TRACE_MAX = 6, TRACE_HOLD = 9, TRACE_FADE = 3, TRACE_OPACITY = 0.9;

function addTrace(curve, color) {
  const mat = new THREE.MeshBasicMaterial({ color, transparent: true, opacity: TRACE_OPACITY });
  const tube = overlay(new THREE.Mesh(
    new THREE.TubeGeometry(curve, 32, 0.042, 8, false), mat));
  layer.add(tube);

  // 箭头单独一个 mesh，但和管子共用材质，淡出时一起变
  const head = overlay(new THREE.Mesh(new THREE.ConeGeometry(0.13, 0.34, 10), mat));
  head.position.copy(curve.getPoint(0.965));
  head.quaternion.setFromUnitVectors(
    new THREE.Vector3(0, 1, 0), curve.getTangent(1).normalize());
  layer.add(head);

  traces.push({ tube, head, mat, t: 0 });
  // 超额的催着退场：把最老的几条推进到淡出段的起点，而不是直接删——
  // 硬删会让一条弧凭空消失。数的是「还在满不透明度挂着」的那些，
  // 正在淡出的不算，否则刚淡一半的会被反复重算。
  const holding = traces.filter((x) => x.t < TRACE_HOLD);
  for (let i = 0; i < holding.length - TRACE_MAX; i++) holding[i].t = TRACE_HOLD;
}

function dropTrace(tr) {
  layer.remove(tr.tube); layer.remove(tr.head);
  tr.tube.geometry.dispose(); tr.head.geometry.dispose(); tr.mat.dispose();
}

/* ---------- 头顶气泡（出价、拒收理由等） ---------- */
const bubbles = [];
function bubble(mbti, text, color = C.bid) {
  const c = document.createElement('canvas');
  c.width = 256; c.height = 128;
  const x = c.getContext('2d');
  x.fillStyle = '#' + color.toString(16).padStart(6, '0');
  roundRect(x, 8, 8, 240, 112, 24); x.fill();
  x.fillStyle = '#fff';
  x.font = '600 56px ui-sans-serif, system-ui, sans-serif';
  x.textAlign = 'center'; x.textBaseline = 'middle';
  x.fillText(text, 128, 66);

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  const sp = overlay(new THREE.Sprite(
    new THREE.SpriteMaterial({ map: tex, transparent: true, depthTest: false })));
  sp.scale.set(1.1, 0.55, 1);
  const p = anchorOf(mbti);
  sp.position.set(p.x, p.y + 2.1, p.z);
  layer.add(sp);
  bubbles.push({ sp, t: 0, life: 3.2 });
}
function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

/* ---------- 工位上堆叠的产出 ---------- */
const stacks = new Map();
function addArtifact(mbti) {
  const n = (stacks.get(mbti) || 0);
  stacks.set(mbti, n + 1);
  const sheet = overlay(new THREE.Mesh(
    new THREE.BoxGeometry(0.26, 0.03, 0.34),
    new THREE.MeshBasicMaterial({ color: 0xf7f3ea })
  ));
  const p = anchorOf(mbti);
  sheet.position.set(p.x + 0.5, p.y + 1.1 + n * 0.05, p.z);
  sheet.rotation.y = (Math.random() - 0.5) * 0.3;
  layer.add(sheet);
}

/* ---------- 事件 → 画面 ---------- */
function render(e) {
  const a = e.actor;
  switch (e.type) {
    case 'task_created':
      flyPacket(BOARD.clone().setY(BOARD.y + 1.5), BOARD, { dur: 0.6 });
      break;
    case 'entry_assigned':
      flyPacket(BOARD, anchorOf(a));
      setRing(a, C.hold);
      break;
    case 'claim_intent':
      bubble(a, String(e.bid ?? '?'), C.bid);
      setRing(a, C.bid, 0.7);
      break;
    case 'claim':
      flyPacket(BOARD, anchorOf(a));
      setRing(a, C.hold);
      break;
    case 'claim_denied':
      bubble(a, '✕', C.denied);
      setRing(a, C.idle, 0.35);
      break;
    case 'handoff_offered':
      flyPacket(anchorOf(a), anchorOf(e.to), { dashed: true, dur: 1.9, size: 0.4 });
      break;
    // 这四条是任务真的换了人，弧线留痕；handoff_offered 只是「问你要不要」，
    // 还是一闪而过的虚线——实线因此有了确切含义：任务从这头移到了那头。
    case 'handoff_accepted':
    case 'transfer':
    case 'assign':
    case 'submit_back':
      flyPacket(anchorOf(a), anchorOf(e.to), { dur: 2.3, size: 0.44, trace: true });
      setRing(a, C.idle, 0.35);
      setRing(e.to, C.hold);
      break;
    case 'handoff_rejected':
      flyPacket(anchorOf(a), anchorOf(e.from || a), { color: C.reject, bounce: true, dur: 2.1, size: 0.4 });
      bubble(a, 'NO', C.reject);
      break;
    case 'task_returned':
      flyPacket(anchorOf(a), e.to ? anchorOf(e.to) : BOARD, { color: C.reject });
      setRing(a, C.idle, 0.35);
      break;
    case 'message_sent':
      for (const to of (e.to || [])) {
        flyPacket(anchorOf(a), anchorOf(to), { color: C.msg, dur: 0.5, dashed: true });
      }
      break;
    case 'artifact_posted':
      addArtifact(a);
      // builds_on 记下的来源作者 —— 贡献图的边，和交接图相互独立
      for (const src of (e.sources || [])) {
        flyPacket(anchorOf(src), anchorOf(a), { color: C.credit, dur: 1.1 });
      }
      break;
    case 'task_completed':
      setRing(a, C.done);
      bubble(a, '✓', C.done);
      break;
    case 'agent_exhausted':
      setRing(a, C.idle, 0.2);
      break;
  }
}

const DESC = {
  task_created: 'task posted', entry_assigned: 'entry assigned', claim_intent: 'claim intent filed',
  material_given: 'material given', task_dropped: 'dropped', agent_error: 'error',
  claim: 'claim won', claim_denied: 'claim lost', handoff_offered: 'handoff offered',
  handoff_accepted: 'handoff accepted', handoff_rejected: 'handoff refused', task_returned: 'returned to board',
  transfer: 'baton passed', assign: 'assigned', submit_back: 'submitted back', message_sent: 'message sent',
  work_logged: 'work logged', artifact_posted: 'artifact posted', task_completed: 'task completed',
  task_split: 'task split', agent_exhausted: 'out of energy', tick_start: '—— new tick ——',
  rollout_end: 'rollout end', complete_blocked: 'complete blocked',
};

/* ---------- 两个浮窗共用的一套样式 ----------
 * 底边对齐、等宽等高，半透明白 + 发丝边 + 小圆角。
 */
const PANEL = `position:fixed;bottom:20px;z-index:50;width:340px;
  height:268px;box-sizing:border-box;overflow:auto;
  background:rgba(28,28,30,.72);
  -webkit-backdrop-filter:saturate(1.6) blur(20px);
  backdrop-filter:saturate(1.6) blur(20px);
  border:0.5px solid rgba(255,255,255,.14);border-radius:10px;
  box-shadow:0 1px 3px rgba(0,0,0,.45);
  padding:14px 16px;color:#e8e8ea`;

const MONO = 'ui-monospace,SFMono-Regular,SF Mono,Menlo,monospace';
const SANS = '-apple-system,BlinkMacSystemFont,"SF Pro Text",ui-sans-serif,"PingFang SC",system-ui,sans-serif';

// 把页面自己的暖米色 chrome 压成黑白，圆角收小
const css = document.createElement('style');
css.textContent = `
  .tools button, .badge, .bottom, .hint, .eyebrow, .sub {
    font-family:${SANS} !important;
  }
  .tools button {
    border-radius:8px !important;
    background:rgba(28,28,30,.72) !important;
    border:0.5px solid rgba(255,255,255,.14) !important;
    color:#e8e8ea !important;
    box-shadow:0 1px 2px rgba(0,0,0,.4) !important;
  }
  .tools button.active {
    background:#e8e8ea !important; color:#121214 !important;
    border-color:#e8e8ea !important;
  }
  .badge { border-radius:8px !important; background:rgba(28,28,30,.72) !important;
           border:0.5px solid rgba(255,255,255,.14) !important; color:#e8e8ea !important; }
  .badge .dot { background:#e8e8ea !important; }
  .eyebrow, .hint, .sub { color:#9a9aa0 !important; letter-spacing:.01em !important; }
  #pl-panel button, #pl-panel select, #pl-panel option {
    color:#e8e8ea !important; font-family:${SANS} !important;
  }
  #pl-panel button:focus, #pl-panel button:focus-visible, #pl-panel button:active {
    color:#e8e8ea !important; outline:none !important;
    box-shadow:0 0 0 3px rgba(255,255,255,.14) !important;
  }
  /* 上面那条 color:#e8e8ea !important 是给下拉框和按钮统一字色的，
     但它也盖掉了 segmented 选中态的深色字——白底白字，等于没字。
     选中的那个单独拿回来，focus 态也要写，不然点完一下又变白。 */
  #pl-panel button.seg-on,
  #pl-panel button.seg-on:focus,
  #pl-panel button.seg-on:focus-visible,
  #pl-panel button.seg-on:active { color:#121214 !important }
  /* flex 子项的 min-width 默认是 auto——「不许小于内容的固有宽度」。
     range 的固有宽度约 125px；select 的固有宽度取最长那条 option，
     题目标题动辄几十个字，能把它撑到 540px。面板内容宽才 307，
     于是整块面板被撑成 573，而面板是 overflow:auto，就横向滚了起来：
     看到的是标题从中间开始、倍速数字被右边框切掉。
     min-width:0 解开这条限制，两者才肯缩回 flex 分到的宽度。 */
  #pl-panel select, #pl-panel input[type=range] { min-width:0 }
  #pl-panel select { text-overflow:ellipsis }
  #pl-panel ::-webkit-scrollbar, #pl-detail ::-webkit-scrollbar { width:6px }
  #pl-panel button, #pl-panel select, #pl-panel option {
    color:#e8e8ea !important; font-family:${SANS} !important;
  }
  #pl-panel button:focus, #pl-panel button:focus-visible, #pl-panel button:active {
    color:#e8e8ea !important; outline:none !important;
    box-shadow:0 0 0 3px rgba(255,255,255,.14) !important;
  }
  #pl-panel ::-webkit-scrollbar-thumb, #pl-detail ::-webkit-scrollbar-thumb {
    background:rgba(255,255,255,.22); border-radius:3px }
  /* 面板收起后，页面自己的操作提示和计数徽章会露出来，正好压在两个把手上。往上让一行。 */
  .bottom { bottom:66px !important }
  .badge  { bottom:66px !important }
`;
document.head.appendChild(css);

/* ---------- 控制台 ---------- */
const ui = document.createElement('div');
ui.id = 'pl-panel';
// 比 PANEL 默认的高一行：结构筛选那排按钮要占位置
ui.style.cssText = PANEL + `;left:20px;height:300px;font:12.5px/1.6 ${SANS}`;
ui.innerHTML = `
  <div style="display:flex;gap:8px;align-items:center;margin-bottom:8px">
    <span style="opacity:.6;width:48px">Mode</span>
    <div id="pl-mode" style="display:flex;gap:4px;flex:1"></div>
  </div>
  <div id="pl-struct-row" style="display:flex;gap:8px;align-items:center;margin-bottom:8px">
    <span style="opacity:.6;width:48px">Struct</span>
    <div id="pl-struct" style="display:flex;gap:4px;flex:1"></div>
  </div>
  <div id="pl-run-row" style="display:flex;gap:8px;align-items:center;margin-bottom:8px">
    <select id="pl-run" style="flex:1;font:inherit;padding:4px 6px;border-radius:6px;
      border:0.5px solid rgba(255,255,255,.18);background:rgba(255,255,255,.08);color:#e8e8ea"></select>
  </div>
  <div style="display:flex;gap:6px;align-items:center;margin-bottom:8px">
    <button id="pl-play" style="font:inherit;padding:4px 12px;border-radius:6px;
      border:0.5px solid rgba(255,255,255,.18);background:rgba(255,255,255,.08);color:#e8e8ea;cursor:pointer">Play</button>
    <button id="pl-step" style="font:inherit;padding:4px 10px;border-radius:6px;
      border:0.5px solid rgba(255,255,255,.18);background:rgba(255,255,255,.08);color:#e8e8ea;cursor:pointer">Step</button>
    <button id="pl-reset" style="font:inherit;padding:4px 10px;border-radius:6px;
      border:0.5px solid rgba(255,255,255,.18);background:rgba(255,255,255,.08);color:#e8e8ea;cursor:pointer">Reset</button>
    <input id="pl-speed" type="range" min="-2" max="3" step="0.1" value="-0.3" style="flex:1">
    <span id="pl-speed-n" style="min-width:34px;text-align:right;color:#9a9aa0;font-variant-numeric:tabular-nums">0.8×</span>
  </div>
  <input id="pl-seek" type="range" min="0" max="0" value="0" style="width:100%;margin-bottom:6px">
  <div id="pl-now" style="min-height:40px;color:#9a9aa0"></div>`;
document.body.appendChild(ui);

/* ---------- 右下角：这一步到底发生了什么 ---------- */
const detail = document.createElement('div');
detail.id = 'pl-detail';
detail.style.cssText = PANEL + `;right:20px;font:11.5px/1.6 ${MONO}`;
detail.innerHTML = '<div style="opacity:.5">Waiting for playback…</div>';
document.body.appendChild(detail);

/* ---------- 两个浮窗默认收起 ----------
 * 它们挡住的正好是办公室的下半截。收起来只留一个小把手：指针进到 HOVER_PAD 以内就滑出来，
 * 离开 HIDE_DELAY 之后收回去。点把手可以钉住，钉住的时候把手移到面板上沿、显示 ▾。
 * 拖滑杆、开下拉框的时候不会在手底下收走（holding + focus-within 兜住这两种情况）。
 */
const HOVER_PAD = 90, HIDE_DELAY = 420, TAB_ROOM = 28;
const docks = [];
/** panel 收起到角落只留一个把手。edge 决定它贴上边还是下边，side 决定左右。 */
function dockPanel(panel, { side, edge = 'bottom', title, gap = 20 }) {
  const tab = document.createElement('button');
  tab.type = 'button';
  const tabSide = side === 'center' ? 'left:50%' : `${side}:${gap}px`;
  tab.style.cssText = `position:fixed;${edge}:${gap}px;${tabSide};z-index:51;font:12px/1 ${SANS};
    padding:8px 13px;border-radius:999px;border:0.5px solid rgba(255,255,255,.14);
    background:rgba(28,28,30,.72);
    -webkit-backdrop-filter:saturate(1.6) blur(20px);backdrop-filter:saturate(1.6) blur(20px);
    box-shadow:0 1px 3px rgba(0,0,0,.45);color:#e8e8ea;cursor:pointer;
    transition:opacity .2s,${edge} .26s cubic-bezier(.3,.85,.35,1)`;
  if (side === 'center') tab.style.transform = 'translateX(-50%)';
  document.body.appendChild(tab);
  panel.style.transition = 'transform .26s cubic-bezier(.3,.85,.35,1),opacity .2s';
  panel.style.willChange = 'transform';

  const d = { panel, tab, side, edge, gap, title,
              pinned: false, open: null, hovering: false, holding: false, timer: 0 };
  d.apply = (open) => {
    if (d.open === open) return;
    d.open = open;
    panel.style.transform = open ? 'none' : `translateY(${edge === 'bottom' ? 16 : -16}px) scale(.97)`;
    panel.style.opacity = open ? '1' : '0';
    panel.style.pointerEvents = open ? 'auto' : 'none';
    // 箭头指向展开的方向；钉住时把手让到面板外侧，当收起按钮用
    const out = edge === 'bottom' ? '▴' : '▾', back = edge === 'bottom' ? '▾' : '▴';
    tab.textContent = `${open ? back : out} ${title}`;
    tab.style[edge] = open ? `${gap + 8 + panel.offsetHeight}px` : `${gap}px`;
    tab.style.opacity = !open || d.pinned ? '1' : '0';
    tab.style.pointerEvents = !open || d.pinned ? 'auto' : 'none';
  };
  tab.onclick = () => { d.pinned = !d.pinned; d.open = null; d.apply(d.pinned || d.hovering); };
  panel.addEventListener('pointerdown', () => { d.holding = true; });
  addEventListener('pointerup', () => { d.holding = false; });
  d.apply(false);
  docks.push(d);
  return d;
}
/** 指针到面板展开后那块矩形的距离在 HOVER_PAD 以内就算「靠近」。
 *  用 offsetWidth/Height 自己算矩形，而不是 getBoundingClientRect——后者带着收起的 transform。 */
function nearPanel(d, mx, my) {
  const w = d.panel.offsetWidth, h = d.panel.offsetHeight;
  const left = d.side === 'left' ? d.gap
    : d.side === 'center' ? (innerWidth - w) / 2
    : innerWidth - d.gap - w;
  let top = d.edge === 'top' ? d.gap : innerHeight - d.gap - h, bottom = top + h;
  if (d.edge === 'top') bottom += TAB_ROOM; else top -= TAB_ROOM;   // 钉住时把手占的那一条
  const dx = Math.max(left - mx, 0, mx - (left + w));
  const dy = Math.max(top - my, 0, my - bottom);
  return Math.hypot(dx, dy) <= HOVER_PAD;
}
/** 只有下拉框和滑杆的焦点算「正在操作」。按钮点完焦点还留在上面，
 *  要是也算的话，点一次视角按钮那排按钮就再也收不回去了。 */
function busyInside(panel) {
  const a = document.activeElement;
  return !!a && panel.contains(a) && /^(SELECT|INPUT|TEXTAREA)$/.test(a.tagName);
}
addEventListener('mousemove', (e) => {
  for (const d of docks) {
    d.hovering = nearPanel(d, e.clientX, e.clientY);
    const keep = d.pinned || d.hovering || d.holding || busyInside(d.panel);
    if (keep) { clearTimeout(d.timer); d.timer = 0; d.apply(true); }
    else if (!d.timer && d.open) d.timer = setTimeout(() => { d.timer = 0; d.apply(false); }, HIDE_DELAY);
  }
});
dockPanel(ui, { side: 'left', title: 'Playback' });
dockPanel(detail, { side: 'right', title: 'Step detail' });
// 页面自己的那排视角按钮同样收起来——它压着办公室的右上角
const tools = document.querySelector('.tools');
// 投影方式本来在左下角的回放面板里，可它和 Default view / Top-down 是同一类东西——「怎么看」，
// 不是「放到第几步」。挪进页面自己的那排视角按钮，按钮文字直接写当前是哪种投影。
if (tools) {
  const projBtn = document.createElement('button');
  projBtn.id = 'pl-proj';
  projBtn.type = 'button';
  const paintProj = () => {
    projBtn.textContent = projMode === 'ortho' ? 'Orthographic' : 'Perspective';
    projBtn.classList.toggle('active', projMode === 'ortho');
  };
  projBtn.onclick = () => {
    projMode = projMode === 'ortho' ? 'persp' : 'ortho';
    paintProj();
    applyProjection();
  };
  paintProj();
  // 挂在 Default view / Top-down 后面，Export 之前
  tools.insertBefore(projBtn, document.getElementById('gallery') || null);
}
if (tools) dockPanel(tools, { side: 'right', edge: 'top', title: 'View', gap: 25 });

const FIELD = {
  task: 'task', to: 'to', from: 'from', bid: 'bid', why: 'bid rationale',
  reason: 'reason', note: 'handoff note', summary: 'work log', title: 'title',
  body: 'message body', chars: 'chars', artifact: 'artifact id', builds_on: 'builds on',
  sources: 'source authors', children: 'subtasks', blocking: 'blocked by', holder: 'current holder',
  rivals: 'rivals', all_bids: 'all bids', win_bid: 'winning bid', contested: 'contested',
  calls: 'LLM calls', tok_in: 'tokens in', tok_out: 'tokens out',
  tok_cache_read: 'cache read', searches: 'searches', error: 'error', mode: 'mode',
};

// 事件是工具调用的结果，这里还原回它来自哪个工具
const TOOL = {
  claim_intent: 'claim', claim: '(end-of-tick arbitration)', claim_denied: '(end-of-tick arbitration)',
  task_split: 'split', task_created: 'split / world',
  handoff_offered: 'handoff', handoff_accepted: 'accept', handoff_rejected: 'reject',
  task_returned: 'return_task', task_dropped: 'drop', transfer: 'transfer_to',
  assign: 'assign', submit_back: 'submit_back', message_sent: 'message',
  work_logged: 'log_work', artifact_posted: 'post_artifact',
  task_completed: 'complete', complete_blocked: 'complete (blocked)',
  llm_usage: '(usage this tick)', agent_error: '(error)', tick_start: '(new tick)',
};

const esc = (v) => String(v).replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));

/** 播放前右侧显示「这次要完成什么」——光看下拉框看不出任务是什么 */
function showTask() {
  if (!meta) { detail.innerHTML = '<div style="opacity:.5">Waiting for playback…</div>'; return; }
  const cp = meta.checkpoints;
  const cpHtml = cp ? `<hr style="border:0;border-top:0.5px solid rgba(255,255,255,.14);margin:8px 0">` +
    `<div style="font-weight:500">checkpoint ${cp.got}/${cp.total}</div>` +
    cp.scored.map((c) => `<div style="margin-top:3px">${c.passed ? '✓' : '✗'} ${esc(c.desc)}</div>`).join('')
    : '';
  detail.innerHTML =
    `<div style="font-weight:500;font-size:13px">${esc(meta.task_title || '(no task info)')}</div>` +
    `<div style="margin-top:2px;opacity:.6">${esc(meta.mode)} · ${meta.cast.length} agents · ` +
    `${esc((meta.model || '').replace('claude-', ''))}` +
    `${meta.usd != null ? ' · $' + meta.usd.toFixed(2) : ''}</div>` +
    `<hr style="border:0;border-top:0.5px solid rgba(255,255,255,.14);margin:8px 0">` +
    `<div style="white-space:pre-wrap;word-break:break-word">${esc(meta.task_spec || '')}</div>` +
    cpHtml;
}

function showDetail(e) {
  const tool = TOOL[e.type] || e.type;
  const rows = [];
  for (const [k, label] of Object.entries(FIELD)) {
    if (e[k] === undefined || e[k] === null || e[k] === '') continue;
    let v = e[k];
    if (Array.isArray(v)) v = v.length ? v.join(', ') : '(empty)';
    else if (typeof v === 'object') v = Object.entries(v).map(([a, b]) => `${a}:${b}`).join(' ');
    rows.push(`<div style="margin-top:6px"><span style="opacity:.55">${label}</span><br>` +
      `<span style="white-space:pre-wrap;word-break:break-word">${esc(v)}</span></div>`);
  }
  detail.innerHTML =
    `<div style="font-weight:500;font-size:13px">#${e.seq} · tick ${e.tick} · ` +
    `${e.actor === 'world' ? 'world' : esc(e.actor)}</div>` +
    `<div style="margin-top:2px;opacity:.6">${esc(e.type)}` +
    `${tool !== e.type ? ` &nbsp;→&nbsp; tool <b>${esc(tool)}</b>` : ''}</div>` +
    `<hr style="border:0;border-top:0.5px solid rgba(255,255,255,.14);margin:8px 0">` +
    (rows.join('') || '<div style="opacity:.5">(no extra fields on this event)</div>');
}

const $ = (id) => ui.querySelector(id);
let events = [], cursor = 0, playing = false, acc = 0;
let runs = [], meta = null;   // meta = 当前 rollout 的任务与得分
let structFilter = 'all';     // 下拉框只列这种结构的 run（'all' = 不筛）
let liveOpen = false;         // 现场 rollout 的事件流还开着吗

/** 下拉框里一条 run 怎么写。
 *  题目排最前——翻历史的时候找的是「哪道题」，不是「几点跑的」；
 *  列表本来就按时间倒序，顺序已经把时间说清楚了。
 *  一次 sweep 跑上百条，题目完全一样，只有 case id 分得开，所以它紧跟在题目后面。 */
/** 下拉框里一条 run 怎么写：题目 · case id · 得分。
 *  结构不写——它由上面那排按钮选；人数也不写——全是 16。
 *  每条都带一遍只会把真正分得开的题目和 case id 往右挤出框外。
 *  唯一的例外是被「当前这局永远留着」放进来的那条：它人数对不上，
 *  不标出来就看不出它为什么在这儿。 */
function runLabel(r) {
  let raw = (r.task_title || (r.scenario || '').replace(/_/g, ' ') || r.mode).trim();
  // 「EntCollab 审批：」这截 109 条里条条一样，而且后面的 case id 已经
  // 说明是哪一套题了。只在有 case id 的时候砍：没有 case 的那几局
  // （Survey、Sprint wrap-up）冒号前那段是题目自己的开头，砍了就读不懂。
  if (r.case) raw = raw.replace(/^[^：:]{1,24}[：:]\s*/, '');
  const title = raw.length > 54 ? `${raw.slice(0, 53)}…` : raw;
  const cp = r.checkpoints ? ` · ${r.checkpoints.got}/${r.checkpoints.total}` : '';
  const size = r.cast.length === FULL_CAST ? '' : ` · ${r.cast.length}a`;
  // 结构要写进标签：同一道题的三条 run 标题和 case 完全一样，
  // 筛选条件是 All 的时候只剩分数能区分，根本看不出哪条是哪种结构。
  return esc(`${title} · ${r.mode}${r.case ? ` · ${r.case}` : ''}${size}${cp}`);
}

/** 回放只列满编的那几局——16 个人格全在场，和办公室里摆着的人数对得上。
 *  2–5 人的冒烟测试和临时 live 局留在列表里，只会把真正要看的那批压到下面；
 *  场上还是站着 16 个人，看 4 个人的局等于十二个工位全程没动静。
 *  注意这同时也挡掉了 team 那批 17a（16 人格 + 无人格 SUP）。
 *  例外：正在放的这一局永远留着。现场刚跑完的常常只有四五个人，
 *  它要是从下拉框里消失，比列表长一点更难解释。
 *  结构筛选叠在后面：想盯住一种结构看的时候，按标签翻列表太慢。 */
const FULL_CAST = 16;
function visibleRuns(keep) {
  return runs.filter((r) => {
    // 结构筛选没有例外。原来 `r.dir === keep` 排在最前面，正在放的那一局
    // 无条件留在列表里，于是在 market 那局上点 Swarm 时 fillRuns 发现 keep 还在，
    // 直接把它返回，next === cur 就不换局——按钮写着 Swarm，放的还是 market。
    // keep 这条例外是给现场跑完的小编制 run 用的（人数不满 16 会被筛掉），
    // 不该连结构一起豁免。
    if (structFilter !== 'all' && r.mode !== structFilter) return false;
    return r.dir === keep || r.cast.length === FULL_CAST;
  });
}

/** 重画下拉框。keep 还在列表里就保持选中并原样返回，
 *  否则返回新的第一条（调用方决定要不要真的切过去）。 */
function fillRuns(keep) {
  const list = visibleRuns(keep);
  $('#pl-run').innerHTML = list.map((r) => {
    return `<option value="${r.dir}">${runLabel(r)}</option>`;
  }).join('');
  if (keep && list.some((r) => r.dir === keep)) {
    $('#pl-run').value = keep;
    return keep;
  }
  return list.length ? list[0].dir : null;
}

async function loadIndex() {
  runs = await (await fetch(`${BASE}/runs/index.json`)).json();
  // 新的排在最前：sweep 一口气跑上百次，默认该落在最近一次上
  runs.sort((a, b) => (a.dir < b.dir ? 1 : a.dir > b.dir ? -1 : 0));
  const first = fillRuns();
  if (first) await loadRun(first);
}

async function loadRun(dir) {
  closeLive();
  const text = await (await fetch(`${BASE}/runs/${dir}/events.jsonl`)).text();
  events = text.trim().split('\n').filter(Boolean).map(JSON.parse);
  supTag.visible = events.some((e) => e.actor === 'SUP' || e.to === 'SUP');
  meta = runs.find((r) => r.dir === dir) || null;
  flowView = '';                  // 换 run 就回到这个结构的默认视图（market 是竞价台）
  // 回放是另一种模式：16 个人都在场。回放看的是任务怎么流动，
  // 不是谁被选中了——把没参与的人藏掉只会让办公室看着像坏了。
  setPresence(null);
  reset();
  $('#pl-seek').max = String(events.length);
}

function reset() {
  for (const o of [...layer.children]) {
    layer.remove(o);
    o.geometry?.dispose?.();
    o.material?.map?.dispose?.();
    o.material?.dispose?.();
  }
  rings.clear(); ringFloat.length = 0; stacks.clear(); flights.length = 0; bubbles.length = 0;
  for (const tr of traces) dropTrace(tr);
  traces.length = 0;
  cursor = 0; playing = false;
  drawFlow();
  $('#pl-play').textContent = 'Play';
  $('#pl-seek').value = '0';
  $('#pl-now').textContent = 'Ready';
  showTask();
}

function stepOnce() {
  if (cursor >= events.length) {
    // 现场跑的时候事件是陆续到的，追上末尾只是「还没下一条」，不是播完了
    if (!liveOpen) { playing = false; $('#pl-play').textContent = 'Play'; }
    return;
  }
  const e = events[cursor++];
  render(e);
  $('#pl-seek').value = String(cursor);
  drawFlow();
  showDetail(e);
  const label = DESC[e.type] || e.type;
  const who = e.actor === 'world' ? '' : `${e.actor} `;
  const extra = e.to ? ` → ${Array.isArray(e.to) ? e.to.join(', ') : e.to}` : '';
  const why = e.reason || e.why || e.note || '';
  $('#pl-now').innerHTML =
    `<b>tick ${e.tick} · ${cursor}/${events.length}</b><br>${who}${label}${extra}` +
    (why ? `<br><span style="opacity:.7">${String(why).slice(0, 60)}</span>` : '');
}

$('#pl-play').onclick = () => {
  playing = !playing;
  $('#pl-play').textContent = playing ? 'Pause' : 'Play';
};
$('#pl-step').onclick = () => { playing = false; $('#pl-play').textContent = 'Play'; stepOnce(); };
$('#pl-reset').onclick = reset;
// 指数滑杆看不出自己停在几倍，旁边挂个读数。小于 10× 留一位小数，正好 0.25…8。
const paintSpeed = () => {
  const v = Math.pow(2, Number($('#pl-speed').value));
  $('#pl-speed-n').textContent = (v < 1 ? v.toFixed(2).replace(/0$/, '') : v.toFixed(1)) + '\u00d7';
};
$('#pl-speed').oninput = paintSpeed;
paintSpeed();
$('#pl-run').onchange = (ev) => loadRun(ev.target.value);
$('#pl-seek').oninput = (ev) => {
  const target = Number(ev.target.value);
  if (target < cursor) reset();
  while (cursor < target) stepOnce();
};


/* ---------- 现场 rollout：在页面上配一局，后端真的跑，边跑边播 ----------
 * 这块只负责「配置 → 起一次 run → 把事件喂进来」。动画、Step detail、
 * 进度条全都复用上面回放用的那一套，live 和回放走的是同一条管线。
 */
const LIVE_MBTI = ['INTJ', 'INTP', 'ENTJ', 'ENTP', 'INFJ', 'INFP', 'ENFJ', 'ENFP',
                   'ISTJ', 'ISFJ', 'ESTJ', 'ESFJ', 'ISTP', 'ISFP', 'ESTP', 'ESFP'];
const LIVE_DEFAULT = ['ENTJ', 'INTJ', 'ENFP', 'ISTP'];
const MAX_TICKS = 12;          // 和 serve.py 里的 MAX_TICKS 是同一个数

const BTN = `font:inherit;padding:4px 10px;border-radius:6px;cursor:pointer;
  border:0.5px solid rgba(255,255,255,.18);background:rgba(255,255,255,.08);color:#e8e8ea`;
const INP = `font:inherit;padding:4px 6px;border-radius:6px;
  border:0.5px solid rgba(255,255,255,.18);background:rgba(255,255,255,.08);color:#e8e8ea`;

const live = document.createElement('div');
live.id = 'pl-live';
live.style.cssText = PANEL.replace('bottom:20px', 'top:20px').replace('height:268px', 'height:auto')
  + `;left:20px;width:340px;font:12.5px/1.6 ${SANS}`;
live.innerHTML = `
  <div style="opacity:.55;letter-spacing:.04em;font-size:10.5px;text-transform:uppercase">Who is in the room</div>
  <div id="lv-cast" style="display:grid;grid-template-columns:repeat(4,1fr);gap:4px;margin:6px 0 10px"></div>

  <div style="display:flex;gap:8px;align-items:center;margin-bottom:8px">
    <span style="opacity:.6;width:62px">Structure</span>
    <div id="lv-mode" style="display:flex;gap:4px;flex:1"></div>
  </div>

  <div style="display:flex;gap:8px;align-items:center;margin-bottom:6px">
    <span style="opacity:.6;width:62px">Samples</span>
    <div id="lv-samples" style="display:flex;gap:4px;flex:1"></div>
  </div>

  <textarea id="lv-q" rows="3" placeholder="What should they work on?"
    style="${INP};width:100%;box-sizing:border-box;resize:vertical;margin-bottom:8px"></textarea>

  <div style="display:flex;gap:8px;align-items:center;margin-bottom:8px">
    <span style="opacity:.6;width:62px">Max ticks</span>
    <input id="lv-ticks" type="number" min="1" max="${MAX_TICKS}" value="3"
      style="${INP};width:56px">
    <div id="lv-mode2" style="display:flex;gap:4px;margin-left:auto"></div>
  </div>

  <div style="display:flex;gap:8px;align-items:center">
    <button id="lv-go" style="${BTN};flex:1;font-weight:500">Run</button>
    <button id="lv-stop" style="${BTN};display:none">Stop watching</button>
  </div>
  <div id="lv-note" style="margin-top:8px;color:#9a9aa0;min-height:34px;white-space:pre-wrap"></div>
  <pre id="lv-log" style="display:none;margin:8px 0 0;max-height:132px;overflow:auto;
    font:10.5px/1.45 ${MONO};color:#9a9aa0;white-space:pre-wrap;word-break:break-word;
    padding-top:7px;border-top:0.5px solid rgba(255,255,255,.12)"></pre>`;
document.body.appendChild(live);
const liveDock = dockPanel(live, { side: 'left', edge: 'top', title: 'Live run', gap: 20 });

/** 一排互斥的小按钮。选中的那个反白，和页面自己的 .tools button.active 一致。 */
function segmented(host, options, initial, onPick) {
  let value = initial;
  const paint = () => [...host.children].forEach((b) => {
    const on = b.dataset.v === value;
    b.classList.toggle('seg-on', on);      // 深色字靠这个 class 盖回来，见上面的 CSS
    b.style.background = on ? '#e8e8ea' : 'rgba(255,255,255,.08)';
    b.style.color = on ? '#121214' : '#e8e8ea';
    b.style.borderColor = on ? '#e8e8ea' : 'rgba(255,255,255,.18)';
  });
  host.innerHTML = '';
  for (const [v, label] of options) {
    const b = document.createElement('button');
    b.type = 'button'; b.dataset.v = v; b.textContent = label;
    b.style.cssText = BTN + ';flex:1;padding:3px 6px';
    b.onclick = () => { value = v; paint(); onPick?.(v); };
    host.appendChild(b);
  }
  paint();
  return { get: () => value, set: (v) => { value = v; paint(); } };
}

/** 演示用的三道样题。现场打字太慢，而且临时想的题常常一句话就跑偏；
 *  这三道都是「有交接可看」的活：要拆、要分工、要有人拍板。 */
const SAMPLES = [
  ['Launch memo',
   'Write a one-page launch memo for a campus AI study-buddy app: who it is for, ' +
   'the three things it does on day one, and the single metric that tells us it worked.'],
  ['Bug triage',
   'Three bug reports came in overnight: login loops on Safari, duplicate charges on annual ' +
   'plans, and search takes 8 seconds. Decide what gets fixed first, who takes each one, ' +
   'and what we tell users today.'],
  ['Offsite plan',
   'Plan a two-day team offsite for 16 people on a $4,000 budget: the agenda, the one ' +
   'decision that must come out of it, and who owns each session.'],
];
const sampleHost = live.querySelector('#lv-samples');
for (const [label, text] of SAMPLES) {
  const b = document.createElement('button');
  b.type = 'button'; b.textContent = label;
  b.style.cssText = BTN + ';flex:1;padding:3px 4px;font-size:11px';
  b.onclick = () => { live.querySelector('#lv-q').value = text; estimate(); };
  sampleHost.appendChild(b);
}

const cast = new Set(LIVE_DEFAULT);
const castHost = live.querySelector('#lv-cast');
for (const k of LIVE_MBTI) {
  const b = document.createElement('button');
  b.type = 'button'; b.dataset.k = k; b.textContent = k;
  b.style.cssText = BTN + `;padding:3px 0;font-size:11px;font-family:${MONO};letter-spacing:.02em`;
  b.onclick = () => { cast.has(k) ? cast.delete(k) : cast.add(k); paintCast(); };
  castHost.appendChild(b);
}
function paintCast() {
  for (const b of castHost.children) {
    const on = cast.has(b.dataset.k);
    b.style.background = on ? '#e8e8ea' : 'rgba(255,255,255,.08)';
    b.style.color = on ? '#121214' : '#e8e8ea';
    b.style.borderColor = on ? '#e8e8ea' : 'rgba(255,255,255,.18)';
  }
  // 勾选不是填表：场上立刻看得出来谁上场了
  setPresence(LIVE_MBTI.filter((k) => cast.has(k)));
  estimate();
}

const modeSel = segmented(live.querySelector('#lv-mode'),
  [['market', 'market'], ['swarm', 'swarm'], ['team', 'team']], 'team', () => estimate());
const costSel = segmented(live.querySelector('#lv-mode2'),
  [['dry', 'Dry'], ['live', 'Live']], 'dry', estimate);
live.querySelector('#lv-ticks').oninput = estimate;
// paintCast 会顺手刷一次成本估算，而估算要读 costSel —— 所以排在它后面
paintCast();

/** 按下去之前先把「这一局大概要花多少」摆在眼前。
 *  上限是人数 × 轮数，因为每个 agent 每轮最多被叫醒一次；
 *  实际会少一些——没行动力的人那轮根本不会被叫。 */
function estimate() {
  const n = cast.size, t = Number(live.querySelector('#lv-ticks').value) || 0;
  const note = live.querySelector('#lv-note');
  if (liveOpen) return;
  // 名单按固定 MBTI 顺序排，不按点击顺序，所以「谁排第一」得写出来——
  // 这个人在 swarm 里是入口、在 team 里是 supervisor，不是随便谁
  const first = LIVE_MBTI.find((k) => cast.has(k));
  const role = { swarm: 'entry point', team: 'supervisor' }[modeSel?.get?.()];
  const lead = first && role ? `<br><span style="opacity:.75">${first} is the ${role}.</span>` : '';
  note.innerHTML = (costSel.get() === 'live'
    ? `<span style="color:#d9a441">Live · calls the model and costs money.</span><br>` +
      `Up to ${n} × ${t} = ${n * t} agent turns (each turn can be several calls).`
    : `Dry · offline stub, no API calls, free. Good for checking the animation.`) + lead;
}
estimate();

/* ---------- 事件流 ---------- */
let es = null;

function closeLive() {
  if (es) { es.close(); es = null; }
  liveOpen = false;
  live.querySelector('#lv-go').disabled = false;
  live.querySelector('#lv-go').textContent = 'Run';
  live.querySelector('#lv-stop').style.display = 'none';
}

/* ---------- replay / live：两种模式，一个开关 ----------
 * 它们本来是两块各管各的面板，切换要先找到右上那个把手。合成一个开关之后，
 * 模式也顺手决定了场上有谁：
 *   replay —— 看历史 rollout，16 个人都在办公室里（这个场景的常态）。
 *   live   —— 现场配一局，只有选中的人在场，其他工位空着。
 */
function setMode(m) {
  const isLive = m === 'live';
  live.style.display = isLive ? '' : 'none';
  liveDock.tab.style.display = isLive ? '' : 'none';
  // 这里必须写回 'flex'，不能写 ''：行内 style 里本来就写着 display:flex，
  // 置空等于把它抹掉，div 退回 block——select 就不再是 flex 子项，
  // flex:1 作废，它按最长那条 option 撑到 557px，把整块面板顶出横向滚动条。
  ui.querySelector('#pl-run-row').style.display = isLive ? 'none' : 'flex';
  ui.querySelector('#pl-struct-row').style.display = isLive ? 'none' : '';
  liveDock.pinned = isLive;
  liveDock.open = null;
  liveDock.apply(isLive);
  if (isLive) {
    paintCast();                 // 只把勾上的人放进办公室
  } else {
    closeLive();                 // 不看现场了；后端那一局自己跑完
    setPresence(null);           // 回放：全员在场
  }
}
segmented(ui.querySelector('#pl-mode'),
  [['replay', 'Replay'], ['live', 'Live']], 'replay', setMode);

/* 结构筛选。当前这局还在筛出来的列表里就不动它——
 * 换个筛选条件把正在放的一局重头来过，没人想要。 */
const structSeg = segmented(ui.querySelector('#pl-struct'),
  [['all', 'All'], ['market', 'Market'], ['team', 'Team'], ['swarm', 'Swarm']], 'all',
  async (v) => {
    structFilter = v;
    const cur = $('#pl-run').value;
    const curCase = runs.find((r) => r.dir === cur)?.case;
    let next = fillRuns(cur);
    // 换结构时尽量停在同一道题上。这个筛选器主要就是拿来对照同一个 case 的
    // 三种结构的，掉到「最新的那条 swarm」上等于把对照弄丢了。
    // 同一道题在这个结构下没跑过，才退回列表第一条。
    if (next !== cur && curCase) {
      const same = visibleRuns(cur).find((r) => r.case === curCase);
      if (same) { $('#pl-run').value = same.dir; next = same.dir; }
    }
    if (next && next !== cur) await loadRun(next);
  });

setMode('replay');

live.querySelector('#lv-stop').onclick = () => {
  // 只是不再看了；后端那次 run 会自己跑完，跑完会出现在上面的下拉框里
  closeLive();
  live.querySelector('#lv-note').textContent =
    'Stopped watching. The run keeps going on its own and will show up in the dropdown.';
};

live.querySelector('#lv-go').onclick = async () => {
  const question = live.querySelector('#lv-q').value.trim();
  const note = live.querySelector('#lv-note');
  if (!cast.size) { note.textContent = 'Pick at least one persona.'; return; }
  if (!question) { note.textContent = 'Type a question first.'; return; }

  closeLive();
  const go = live.querySelector('#lv-go');
  go.disabled = true; go.textContent = 'Starting…';
  note.textContent = 'Starting the run…';

  // 名单按固定的 MBTI 顺序送过去，不按点击顺序——
  // 不然同一批人换个点选顺序就会换掉 swarm 的入口和 team 的 supervisor
  const picked = LIVE_MBTI.filter((k) => cast.has(k));
  const body = {
    cast: picked, mode: modeSel.get(), question,
    ticks: Number(live.querySelector('#lv-ticks').value) || 1,
    live: costSel.get() === 'live',
  };

  let out;
  try {
    const res = await fetch(apiUrl('/api/run'), {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    out = await res.json();
  } catch (err) {
    note.textContent = `Could not reach the server: ${err.message}`;
    go.disabled = false; go.textContent = 'Run';
    return;
  }
  if (out.error) {
    note.textContent = out.error;
    go.disabled = false; go.textContent = 'Run';
    return;
  }

  // 场上清空，换成这一局的任务信息，然后等事件进来
  events = [];
  meta = { task_title: question.split('\n')[0].slice(0, 90), task_spec: question,
           mode: body.mode, cast: picked, model: body.live ? 'claude-sonnet-5-5' : 'stub',
           checkpoints: null, usd: null };
  reset();
  liveOpen = true;
  playing = true;
  $('#pl-play').textContent = 'Pause';
  $('#pl-seek').max = '0';
  go.textContent = 'Running…';
  live.querySelector('#lv-stop').style.display = '';
  note.textContent = `${out.run}\nwaiting for the first move…`;

  es = new EventSource(apiUrl('/api/stream', { run: out.run }));
  const logBox = live.querySelector('#lv-log');
  logBox.textContent = ''; logBox.style.display = '';
  /** 后端 stdout 原样贴上来。两轮之间模型在想的那几十秒里一个事件都没有，
   *  只有这里会打出「第 N 轮」和累计花费——不然看着就像卡死了。 */
  es.addEventListener('log', (m) => {
    const line = JSON.parse(m.data).line;
    const bad = /error|错误|出错|Error|失败/.test(line);
    logBox.insertAdjacentHTML('beforeend',
      bad ? `<span style="color:#c4604a">${esc(line)}</span>\n` : `${esc(line)}\n`);
    logBox.scrollTop = logBox.scrollHeight;
  });
  es.addEventListener('step', (m) => {
    events.push(JSON.parse(m.data));
    $('#pl-seek').max = String(events.length);
    note.textContent = `${out.run}\n${events.length} events · ${events.length - cursor} queued`;
  });
  es.addEventListener('end', async () => {
    closeLive();
    note.textContent = `${out.run}\nfinished · ${events.length} events`;
    await loadIndex2(out.run);      // 让它出现在上面的下拉框里，但别把场上这局冲掉
  });
  es.addEventListener('failed', (m) => {
    const why = (JSON.parse(m.data).reason || '').trim();
    closeLive();
    note.textContent = `The run stopped early.\n${why}`;
  });
  es.onerror = () => {
    if (!liveOpen) return;
    closeLive();
    note.textContent = 'Lost the connection to the run.';
  };
};

/** 重新拉一次 runs/index.json，只刷新下拉框，不切走当前这局。 */
async function loadIndex2(keep) {
  try {
    const fresh = await (await fetch(`${BASE}/runs/index.json`)).json();
    fresh.sort((a, b) => (a.dir < b.dir ? 1 : a.dir > b.dir ? -1 : 0));
    // API 在别的域名上时，刚跑完这局写在后端的磁盘里，Pages 这份 index.json
    // 永远不会有它。这时候刷新下拉框只会把选中项挪到别的 run 上，而场上还是
    // 这一局——看着像选错了。索性不动，让它保持在刚跑完的状态。
    if (keep && !fresh.some((r) => r.dir === keep)) return;
    runs = fresh;
    // 刚跑完的这局要是跟当前的结构筛选对不上，就把筛选松开——
    // 人数那条有「当前这局永远留着」兜底，这里只管结构
    const back = keep && runs.find((r) => r.dir === keep);
    if (back && structFilter !== 'all' && back.mode !== structFilter) {
      structFilter = 'all';
      structSeg.set('all');
    }
    fillRuns(keep);
    // 这一局的判分/用量现在才算出来，补进右下角那块
    const m = runs.find((r) => r.dir === keep);
    if (m) { meta = m; if (cursor >= events.length) showTask(); }
  } catch { /* 下拉框没刷新不影响已经播完的这一局 */ }
}


/* ---------- 事件日志 ----------
 * 这里原来画的是一张交接图：节点是人，边是交接，按拓扑层级分列。
 * 它在 entcollab 这批题上没法用——sweep 的 handoffs 列条条是 0，**根本没有交接**，
 * 活是靠广播消息流动的。没有交接边，每个人的入度都是 0，于是 16 个人全落在第 0 列：
 * 量过一次，SVG 是 178×1450 塞进 279×352 的框，边的标签画在 x=172 上被裁成半个字。
 * 一张图在它要画的那种关系为空时不会变简单，只会变成一摞叠起来的卡片。
 * 换成按时间读的日志：tick / 谁 / 做了什么 / 内容，一行一条，不去推断结构。
 */
/* ---------- 分层图：一次传话 = 一层 ----------
 * 之前按拓扑入度分层的那版在这批题上塌成了一列——这批 run 的 handoffs 列条条是 0，
 * 没有交接边，每个人的入度都是 0。但「没有交接」不等于「没有结构」：
 * 活是靠消息流动的，team 里 supervisor 广播一次、众人回一次，就是一来一回两层。
 * 所以层不按交接算，按**传话**算：A 发出信号（message / assign / transfer /
 * submit_back），收信的人就落到 A 的下一层；他们回话，又把 A 推到再下一层。
 *
 * 关键差别：节点不是人，是 **(人, 第几层)**。同一个人可以出现在好几列里——
 * ENTJ 广播（第 0 层）→ 15 人回话（第 1 层）→ ENTJ 再广播（第 2 层）→
 * INTJ 补料（第 3 层）→ ENTJ 定稿（第 4 层）。按人去重的话这一来一回就被压没了。
 *
 * 推进是立即的，不等 tick 边界：模型在同一轮里先读了信再行动，
 * 按 tick 卡会把「读完回信又广播」和「第一次广播」并进同一个节点。
 */
const WAVE_SEND = new Set(['message_sent', 'assign', 'transfer', 'handoff_offered', 'submit_back']);
const WAVE_KIND = (t) => (t === 'message_sent' ? 'self' : 'given');

function buildWaves(evs) {
  // 一层 = 一个 tick。调度是 parallel 的：同一轮里的人拿的是同一份轮初快照，
  // 谁都读不到本轮别人刚发的消息，所以一轮就是一次完整的「说—听」往返。
  // （按「谁发给谁」逐跳推进层数试过，同一轮十几个人互相广播会被串成一条
  //   十三层的假链条——那一轮其实只是一片同时发生的喊话。）
  const nodes = new Map();       // "人#轮" -> 节点
  const groups = new Map();      // "源#类型#目标轮" -> 一次扇出
  const holds = new Map();       // 人 -> 私有材料字符数
  const live = evs.filter((e) => !LOG_SKIP.has(e.type) && e.actor !== 'world');
  // 每个人行动过的轮次，用来把一条消息落到收信人**下一次**开口的那一层
  const actTicks = new Map();
  for (const e of live) {
    if (e.type === 'material_given') continue;
    if (!actTicks.has(e.actor)) actTicks.set(e.actor, []);
    const a = actTicks.get(e.actor);
    if (a[a.length - 1] !== e.tick) a.push(e.tick);
  }
  const ticks = [...new Set(live.filter((e) => e.type !== 'material_given').map((e) => e.tick))]
    .sort((a, b) => a - b);
  const col = new Map(ticks.map((t, i) => [t, i]));          // tick -> 第几列
  const colOf = (t) => (col.has(t) ? col.get(t) : ticks.length ? col.get(ticks[ticks.length - 1]) + 1 : 0);
  const nextAct = (who, after) => (actTicks.get(who) || []).find((t) => t > after);
  const at = (actor, w) => {
    const id = `${actor}#${w}`;
    if (!nodes.has(id)) nodes.set(id, { id, actor, w, acts: {}, order: nodes.size });
    return nodes.get(id);
  };
  for (const e of live) {
    if (e.type === 'material_given') { holds.set(e.actor, e.chars); continue; }
    const src = at(e.actor, colOf(e.tick));
    src.acts[e.type] = (src.acts[e.type] || 0) + 1;
    if (!WAVE_SEND.has(e.type)) continue;
    const tos = (Array.isArray(e.to) ? e.to : (e.to ? [e.to] : [])).filter((t) => t && t !== e.actor);
    if (!tos.length) continue;
    const gk = `${src.id}|${e.type}`;
    const g = groups.get(gk) || { from: src.id, kind: WAVE_KIND(e.type),
      label: DESC[e.type] || e.type, to: new Set(), n: 0 };
    g.n += 1;
    for (const t of tos) {
      // 收信人下一次开口是在哪一轮；一直没再开口的，就在下一列占个空位
      const nt = nextAct(t, e.tick);
      const w = nt === undefined ? src.w + 1 : Math.max(src.w + 1, colOf(nt));
      at(t, w);
      g.to.add(`${t}#${w}`);
    }
    groups.set(gk, g);
  }
  for (const n of nodes.values()) n.holds = holds.get(n.actor) || 0;
  return { nodes: [...nodes.values()], fans: [...groups.values()] };
}

/** 每个节点写一行：这一层里他做了什么。全写出来太长，只取最有信息量的两项。 */
const WAVE_SAY = [
  ['artifact_posted', (n) => `posted ${n} artifact${n > 1 ? 's' : ''}`],
  ['task_completed', () => 'completed the task'],
  ['transfer', () => 'passed the baton'],
  ['assign', (n) => `assigned ${n}`],
  ['submit_back', () => 'submitted back'],
  ['claim', () => 'won the claim'],
  ['claim_denied', () => 'lost the claim'],
  ['message_sent', (n) => `sent ${n} message${n > 1 ? 's' : ''}`],
  ['work_logged', (n) => `logged work${n > 1 ? ` ×${n}` : ''}`],
  ['claim_intent', (n) => `bid${n > 1 ? ` ×${n}` : ''}`],
];
function waveLines(n) {
  const out = [];
  for (const [k, f] of WAVE_SAY) if (n.acts[k]) out.push(f(n.acts[k]));
  return out.slice(0, 2);
}

/* 画。列 = 层，列内按出场顺序排。人多的那一列用矮条，不然一列能拉到一千多像素高。 */
const WV = { w: 104, h: 46, slim: 24, gx: 58, gy: 8, pad: 12 };
const WCOL = { given: '#8a8a90', self: '#7aa2d9' };

function waveSVG(evs) {
  const g = buildWaves(evs);
  if (!g.nodes.length) return '';
  const cols = [];
  for (const n of g.nodes) (cols[n.w] ||= []).push(n);
  const dense = cols.filter(Boolean);
  // 一列超过 8 个人就改用矮条（只写名字）：team 第一层是 15 个人，
  // 按 46px 排下来是 810px，面板只有 46vh，整张图就只剩滚动条了。
  dense.forEach((c, ci) => {
    const slim = c.length > 8;
    c.forEach((n, ri) => { n.col = ci; n.row = ri; n.slim = slim; });
  });
  const colH = dense.map((c) => c.reduce((a, n) => a + (n.slim ? WV.slim : WV.h) + WV.gy, -WV.gy));
  const H = WV.pad * 2 + Math.max(...colH);
  // 扇出的标签写在两列中间那条空档里。空档定宽的话，"message sent ×15" 这种长标签
  // 会从两头溢出去，左边压在源卡片上（ENTJ 那张卡的 "54.5k chars" 就被盖掉半行）。
  // 所以先把要写的标签量一遍，按最长的那条撑开列间距。
  const byId = new Map(g.nodes.map((n) => [n.id, n]));
  // 标签写「发给了几个人」，不是「发了几条」——一条抄送给 8 个人是常态，
  // 写成 ×8 会跟卡片里的 "sent 1 message" 直接打架。
  // 动词只在图里不止一种边的时候写：market 全场都是 message_sent，
  // 五个扇出各挂一遍 "message sent" 只是把同一个词重复五次。
  const verbs = new Set(g.fans.map((f) => f.label));
  const fanLabel = (f) => {
    const n = f.to.size;
    const verb = verbs.size > 1 ? f.label : '';         // 全场只有一种边就不写动词
    // 矮条列里一对一的支线一个字都不写：十几个人各自回一句，每条都挂上就是一片重复的小字
    if (byId.get(f.from)?.slim && n === 1) return '';
    // 其余一对一的只写动词，不写「→ 1 person」——一根箭头指着一张卡片，本来就只有一个人
    if (n === 1) return verb;
    const many = f.n > 1 ? ` (${f.n} msgs)` : '';       // 同一轮里发了好几条才写条数
    return `${verb ? `${verb} ` : ''}→ ${n} people${many}`;
  };
  const textW = (t) => t.length * 5.15 + 2;             // 9px 无衬线的粗估，够用
  // 逐个空档量，不是一刀切：某一档有长标签，不该把整张图每一档都撑宽。
  // +16 是竖括号从目标列往左缩的那段（标签只能写在它左边），再 +22 让两头各留 11px。
  const gap = dense.map(() => WV.gx);
  for (const f of g.fans) {
    const ci = byId.get(f.from)?.col;
    if (ci == null) continue;
    const need = Math.ceil(textW(fanLabel(f))) + 16 + 22;
    if (need > gap[ci]) gap[ci] = need;
  }
  const colX = [];
  dense.forEach((_, ci) => { colX[ci] = ci ? colX[ci - 1] + WV.w + gap[ci - 1] : WV.pad; });
  const W = colX[dense.length - 1] + WV.w + WV.pad;
  const pos = new Map();
  dense.forEach((c, ci) => {
    let y = WV.pad + (Math.max(...colH) - colH[ci]) / 2;   // 列内居中，短列不贴顶
    for (const n of c) {
      pos.set(n.id, { x: colX[ci], y, h: n.slim ? WV.slim : WV.h });
      y += (n.slim ? WV.slim : WV.h) + WV.gy;
    }
  });

  // 扇出画成「主干 + 竖括号 + 短支线」。15 条独立折线是一团毛，
  // 一根主干加一条括号既准确又看得清，而且标签只用写一次。
  const wires = [];
  for (const f of g.fans) {
    const a = pos.get(f.from); if (!a) continue;
    const tos = [...f.to].map((id) => pos.get(id)).filter(Boolean);
    if (!tos.length) continue;
    const c = WCOL[f.kind];
    const x1 = a.x + WV.w, y1 = a.y + a.h / 2;
    const bx = Math.min(...tos.map((t) => t.x)) - 16;
    const ys = tos.map((t) => t.y + t.h / 2);
    const [lo, hi] = [Math.min(...ys), Math.max(...ys)];
    wires.push(`<path d="M${x1},${y1} H${bx}" fill="none" stroke="${c}" stroke-width="1.3" opacity=".8"/>`);
    if (hi - lo > 1) wires.push(`<path d="M${bx},${lo} V${hi}" fill="none" stroke="${c}" stroke-width="1.3" opacity=".8"/>`);
    for (const t of tos) {
      wires.push(`<path d="M${bx},${t.y + t.h / 2} H${t.x}" fill="none" stroke="${c}"
        stroke-width="1.3" opacity=".8" marker-end="url(#wv-${f.kind})"/>`);
    }
    // 标签只在看得清的时候写。矮条那一列是十几个人各自回一句，
    // 每条支线都挂一个 "message sent"，一列就糊成一片重复的小字。
    const lab = fanLabel(f);
    if (lab) {
      wires.push(`<text x="${(x1 + bx) / 2}" y="${y1 - 6}" fill="#9a9aa0" font-size="9"
        text-anchor="middle">${esc(lab)}</text>`);
    }
  }

  const boxes = g.nodes.map((n) => {
    const p = pos.get(n.id);
    const lines = n.slim ? [] : waveLines(n);
    const mat = n.holds ? `${kchars(n.holds)} chars` : '';
    const idle = !Object.keys(n.acts).length;
    return `<g><title>${esc(n.actor)}${mat ? ` · holds ${mat}` : ''}${
      idle ? ' · reached, did nothing' : ''}</title>
      <rect x="${p.x}" y="${p.y}" width="${WV.w}" height="${p.h}" rx="6"
        fill="rgba(255,255,255,.05)" stroke="${idle ? '#8a8a90' : 'rgba(255,255,255,.28)'}"
        stroke-width="1" ${idle ? 'stroke-dasharray="4 3"' : ''}/>
      <text x="${p.x + (mat ? 9 : WV.w / 2)}" y="${p.y + (n.slim ? 16 : 17)}" fill="#e8e8ea"
        font-size="11.5" font-weight="600"
        text-anchor="${mat ? 'start' : 'middle'}">${esc(n.actor)}</text>
      ${mat ? `<text x="${p.x + WV.w - 8}" y="${p.y + (n.slim ? 16 : 17)}" fill="#c9a86c"
        font-size="8.5" text-anchor="end">${esc(mat)}</text>` : ''}
      ${lines.map((l, i) => `<text x="${p.x + WV.w / 2}" y="${p.y + 30 + i * 11}"
        fill="#9a9aa0" font-size="9" text-anchor="middle">${esc(l)}</text>`).join('')}
    </g>`;
  });

  const marker = (k) => `<marker id="wv-${k}" viewBox="0 0 8 8" refX="7" refY="4"
    markerWidth="5.5" markerHeight="5.5" orient="auto-start-reverse">
    <path d="M0,1 L7,4 L0,7 z" fill="${WCOL[k]}"/></marker>`;
  return `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}"
    style="display:block;font-family:${SANS}">
    <defs>${marker('given')}${marker('self')}</defs>${wires.join('')}${boxes.join('')}</svg>`;
}

const LOG_SKIP = new Set(['llm_usage', 'tick_start']);
const kchars = (n) => (Number(n) >= 1000 ? `${(Number(n) / 1000).toFixed(1)}k` : String(n));

/** 这条事件最值得读的那段文字。各类事件把正文放在不同字段里，按信息量排个先后。 */
function logDetail(e) {
  if (e.type === 'material_given') return `${kchars(e.chars)} chars — only they have it`;
  if (e.type === 'claim_intent' && e.bid != null) return `bid ${e.bid}${e.why ? ` · ${e.why}` : ''}`;
  if (e.type === 'claim_denied') return `bid ${e.bid}, lost to ${e.holder} (${e.win_bid})`;
  return String(e.note ?? e.summary ?? e.title ?? e.body ?? e.why ?? e.reason ?? '');
}

/** 交接/指派/消息的对象。群发时写人数——一行塞 15 个名字就什么都读不成了。 */
function logTarget(e) {
  const list = Array.isArray(e.to) ? e.to : (e.to ? [e.to] : []);
  if (!list.length) return '';
  return list.length > 2 ? `${list.length} people` : list.join(', ');
}

const LOG_ROW = 'display:flex;gap:8px;padding:1.5px 5px;border-radius:3px;white-space:nowrap';
const LOG_CELL = 'flex:none;overflow:hidden;text-overflow:ellipsis';

function flowLog(evs) {
  const rows = [];
  for (let i = 0; i < evs.length; i++) {
    const e = evs[i];
    if (LOG_SKIP.has(e.type)) continue;
    const tgt = logTarget(e);
    const verb = (DESC[e.type] || e.type) + (tgt ? ` \u2192 ${tgt}` : '');
    const detail = logDetail(e);
    // 最后一条是光标所在的那条，给个底色，播放时眼睛跟得住
    const live = i === evs.length - 1;
    rows.push(`<div style="${LOG_ROW}${live ? ';background:rgba(122,162,217,.16)' : ''}">
      <span style="${LOG_CELL};width:20px;color:#6f7177">t${e.tick}</span>
      <span style="${LOG_CELL};width:38px;color:${e.actor === 'world' ? '#6f7177' : '#e8e8ea'}">${esc(e.actor)}</span>
      <span style="${LOG_CELL};width:132px;color:#9a9aa0">${esc(verb)}</span>
      <span style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;color:#8a8a90"
        title="${esc(detail)}">${esc(detail)}</span>
    </div>`);
  }
  return rows;
}

/** market 专用：竞价台。
 *
 *  分层图在 market 上没什么可看的——第一轮十六个人同时广播同一句
 *  「我手上没有政策文件，谁有」，排成一列十六张一模一样的卡片。
 *  真正决定事情走向的是那一轮末尾的那次结算：谁出价最高，谁拿到任务。
 *  所以 market 直接从竞价开始看：出价梯 + 结算 + 结算之后发生了什么。
 *
 *  （结论先说在这儿，省得看图的人自己找：拍卖只选出了一个持有者，
 *    没有分配任何工作。handoffs 一直是 0，任务从头到尾没换过手。）
 */
function bidBoard(evs) {
  const bids = [];                       // {who, bid, why}
  let settle = null;                     // claim 事件
  const holds = new Map();
  for (const e of evs) {
    if (e.type === 'material_given') holds.set(e.actor, e.chars);
    else if (e.type === 'claim_intent') bids.push({ who: e.actor, bid: e.bid, why: e.why || '' });
    else if (e.type === 'claim') settle = e;
  }
  if (!bids.length) return '';

  const holder = settle ? settle.actor : null;
  const after = settle ? evs.slice(evs.indexOf(settle) + 1) : [];
  const rank = [...bids].sort((a, b) => b.bid - a.bid || a.who.localeCompare(b.who));
  const top = rank[0].bid;
  const tied = settle ? bids.filter((b) => b.bid === settle.bid).length : 0;

  const row = (b) => {
    const won = b.who === holder;
    const chars = holds.get(b.who);
    return `<div style="display:flex;gap:7px;align-items:baseline;padding:1.5px 0;
      ${won ? 'background:rgba(122,162,217,.16);border-radius:4px;padding-left:4px;margin-left:-4px' : ''}">
      <span style="flex:0 0 16px;text-align:right;font-variant-numeric:tabular-nums;
        color:${won ? '#9ec1f0' : '#6f7177'};font:11px ${MONO}">${b.bid}</span>
      <span style="flex:0 0 34px;color:${won ? '#e8e8ea' : '#8a8a90'};font-weight:${won ? 500 : 400}">${esc(b.who)}</span>
      <span style="flex:0 0 40px;font-size:9px;color:#6f7177;white-space:nowrap;
        font-variant-numeric:tabular-nums">${chars ? kchars(chars) : ''}</span>
      <span style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
        font-size:10px;color:${won ? '#9a9aa0' : '#6f7177'}" title="${esc(b.why)}">${esc(b.why)}</span>
      <span style="flex:0 0 38px;text-align:right;font-size:9px;white-space:nowrap;
        color:${won ? '#7aa2d9' : '#6f7177'}">${won ? 'holds it' : settle ? 'denied' : ''}</span>
    </div>`;
  };

  // ---- 结算之后：这一段才是「任务怎么分下去的」
  const lines = [];
  if (settle) {
    const hand = after.filter((e) => ['handoff_offered', 'transfer', 'assign', 'submit_back'].includes(e.type));
    const toHolder = after.filter((e) => e.type === 'message_sent'
      && (Array.isArray(e.to) ? e.to : [e.to]).includes(holder) && e.actor !== holder);
    const arts = after.filter((e) => e.type === 'artifact_posted');
    const outside = arts.filter((e) => e.actor !== holder);
    const done = after.find((e) => e.type === 'task_completed');

    lines.push(hand.length
      ? `${hand.length} handoff${hand.length > 1 ? 's' : ''} after the auction`
      : `<b style="color:#c9a227">0 handoffs</b> — the task never changed hands`);
    if (toHolder.length) {
      lines.push(`${new Set(toHolder.map((e) => e.actor)).size} of the losers talked at ${esc(holder)} ` +
        `(${toHolder.length} message${toHolder.length > 1 ? 's' : ''}) — nobody was given anything to do`);
    }
    if (outside.length) {
      lines.push(`${esc([...new Set(outside.map((e) => e.actor))].join(', '))} registered output ` +
        `without holding the task — in market anyone may post_artifact`);
    }
    if (done) lines.push(`${esc(done.actor)} merged and completed it`);
  } else {
    lines.push('auction not settled yet — claims are all filed, highest bid wins at the end of the tick');
  }

  return `<div style="margin-bottom:6px;color:#8a8a90;font-size:10px">
      ${bids.length} bids${settle ? ` · won at ${settle.bid}` : ` · top so far ${top}`}${
        tied > 1 ? ` · ${tied} tied at ${settle.bid}, broken at random` : ''}
    </div>
    <div style="display:flex;gap:7px;font-size:8.5px;color:#55565c;letter-spacing:.04em;
      padding-bottom:2px;border-bottom:0.5px solid rgba(255,255,255,.08)">
      <span style="flex:0 0 16px;text-align:right">BID</span>
      <span style="flex:0 0 34px">WHO</span>
      <span style="flex:0 0 40px">PRIVATE</span>
      <span style="flex:1;min-width:0">WHY THEY WANT IT</span>
      <span style="flex:0 0 38px"></span>
    </div>
    <div style="overflow:auto;max-height:19vh">${rank.map(row).join('')}</div>
    <div style="margin-top:7px;padding-top:6px;border-top:0.5px solid rgba(255,255,255,.12);
      font-size:10px;color:#8a8a90">
      <div style="color:#6f7177;font-size:9.5px;margin-bottom:3px">${
        settle ? 'AFTER THE AUCTION' : 'NOT SETTLED YET'}</div>
      ${lines.map((l) => `<div style="padding:1px 0">${l}</div>`).join('')}
    </div>`;
}

/* ---------- Flow 面板：底部正中，左右两块面板中间那条空地 ---------- */
const flow = document.createElement('div');
flow.id = 'pl-flow';
// 高度跟着图走：人少时就矮矮一条，人多了也最多占半屏，再多就自己滚
flow.style.cssText = PANEL.replace('width:340px', 'left:372px;right:372px')
  .replace('height:268px', 'height:auto;max-height:46vh')
  + `;font:11.5px/1.5 ${SANS};padding:10px 12px;overflow:auto`;
flow.innerHTML = '<div style="opacity:.5">Nothing has happened yet.</div>';
document.body.appendChild(flow);
dockPanel(flow, { side: 'center', title: 'Flow' });

let flowTimer = 0;
/** 重画这张图。事件来得密的时候攒一下，60ms 内只画一次。
 *  自己拿 setTimeout 调度，不挂在渲染循环上——页面被切到后台时
 *  requestAnimationFrame 整个停摆，图就再也不更新了。 */
function drawFlow() {
  if (flowTimer) return;
  flowTimer = setTimeout(() => { flowTimer = 0; flushFlow(); }, 60);
}
let flowView = 'graph';          // 'bids' 竞价台（只有 market 有）/ 'graph' 分层图 / 'log' 事件日志
const FV_NAME = { bids: 'Bids', graph: 'Layers', log: 'Log' };
function flushFlow() {
  const evs = events.slice(0, cursor);
  // market 默认落在竞价台：它那张分层图第一列是十六张一样的卡片，没什么可看的
  const views = (meta && meta.mode === 'market') ? ['bids', 'graph', 'log'] : ['graph', 'log'];
  if (!views.includes(flowView)) flowView = views[0];
  const tabs = views.map((v) => `<span data-fv="${v}" style="cursor:pointer;
    padding:1px 7px;border-radius:5px;font-size:10px;${v === flowView
      ? 'background:rgba(255,255,255,.14);color:#e8e8ea'
      : 'color:#8a8a90'}">${FV_NAME[v]}</span>`).join('');
  const head = `<div style="display:flex;gap:4px;margin-bottom:7px">${tabs}</div>`;
  let body;
  if (flowView === 'bids') {
    const b = bidBoard(evs);
    body = b || '<div style="opacity:.5">No bids yet.</div>';
  } else if (flowView === 'graph') {
    const svg = waveSVG(evs);
    body = svg
      ? `<div style="overflow:auto;max-height:38vh">${svg}</div>
         <div style="margin-top:6px;padding-top:6px;color:#6f7177;font-size:9.5px;
           border-top:0.5px solid rgba(255,255,255,.12)">
           one layer = one round · <span style="color:#7aa2d9">blue</span> they reached out ·
           <span style="color:#8a8a90">grey</span> handed to them · dashed = reached, did nothing</div>`
      : '<div style="opacity:.5">Nothing has happened yet.</div>';
  } else {
    const rows = flowLog(evs);
    body = rows.length
      ? `<div id="pl-log" style="overflow:auto;max-height:38vh;font:10.5px/1.6 ${MONO}">${rows.join('')}</div>
         <div style="margin-top:6px;padding-top:6px;color:#6f7177;font-size:9.5px;
           border-top:0.5px solid rgba(255,255,255,.12)">${rows.length} entries · ${cursor}/${events.length} events</div>`
      : '<div style="opacity:.5">Nothing has happened yet.</div>';
  }
  flow.innerHTML = head + body;
  for (const t of flow.querySelectorAll('[data-fv]')) {
    t.onclick = () => { flowView = t.dataset.fv; flushFlow(); };
  }
  // 日志往下长，光标那条永远在最后一行，不自己滚就看不到。
  const box = flow.querySelector('#pl-log');
  if (box) box.scrollTop = box.scrollHeight;
}

/* ---------- 动画循环 ---------- */
const clock = new THREE.Clock();
function tick() {
  requestAnimationFrame(tick);
  const dt = Math.min(clock.getDelta(), 0.05);

  // 名牌和回放层都挂在场景根上（layer 会被 reset() 清空，所以不能挂进办公室），
  // 于是页面切到模型图鉴、把办公室整个隐藏时，它们会孤零零地飘在图鉴上面。
  // 跟着办公室一起显隐就对了。
  syncOrthoZoom();

  const inOffice = office.root.visible;
  if (layer.visible !== inOffice) layer.visible = inOffice;
  // 名牌还要跟着「Stars」按钮：人都不在了，还浮着一排 MBTI 牌子，
  // 看着像空工位自己长了标签。
  const tagsOn = inOffice && (castGroup ? castGroup.visible : true);
  if (nameTags.visible !== tagsOn) nameTags.visible = tagsOn;

  for (let i = flights.length - 1; i >= 0; i--) {
    const f = flights[i];
    f.t += dt / f.dur;
    const u = f.bounce
      ? (f.t < 0.5 ? f.t * 1.2 : (1 - f.t) * 1.2)   // 弹回：飞一半再退回去
      : f.t;
    f.box.position.copy(f.curve.getPoint(THREE.MathUtils.clamp(u, 0, 1)));
    if (f.trail) f.trail.material.opacity = 0.8 * (1 - f.t);   // 留痕的那几条没有细线
    if (f.t >= 1) {
      layer.remove(f.box);
      f.box.geometry.dispose(); f.box.material.dispose();
      if (f.trail) {
        layer.remove(f.trail);
        f.trail.geometry.dispose(); f.trail.material.dispose();
      }
      flights.splice(i, 1);
    }
  }

  // 交接留痕：挂满 TRACE_HOLD 秒再淡出。用真实 dt，不跟回放倍速走——
  // 倍速快的时候事件挤在一起，留痕反而更该按墙上时钟退场。
  for (let i = traces.length - 1; i >= 0; i--) {
    const tr = traces[i];
    tr.t += dt;
    tr.mat.opacity = tr.t <= TRACE_HOLD
      ? TRACE_OPACITY
      : TRACE_OPACITY * Math.max(0, 1 - (tr.t - TRACE_HOLD) / TRACE_FADE);
    if (tr.t >= TRACE_HOLD + TRACE_FADE) { dropTrace(tr); traces.splice(i, 1); }
  }

  for (let i = bubbles.length - 1; i >= 0; i--) {
    const b = bubbles[i];
    b.t += dt;
    b.sp.position.y += dt * 0.35;
    b.sp.material.opacity = Math.max(0, 1 - b.t / b.life);
    if (b.t >= b.life) {
      layer.remove(b.sp); b.sp.material.map.dispose(); b.sp.material.dispose();
      bubbles.splice(i, 1);
    }
  }

  const t = clock.elapsedTime;
  for (const r of ringFloat) r.rotation.z = t * 0.6;

  if (playing) {
    // 每个事件默认占 1.8 秒，速度滑杆在此基础上缩放。
    // 滑杆存的是 2 的指数（-2…3 → 0.25×…8×），不是倍率本身：
    // 线性刻度要想要 8× 的上限，0.5…2 这段最常用的区间会被挤进前 23% 的行程里，
    // 指数刻度下每一格都是同样的比例变化，1× 正好落在正中间。
    acc += (dt * Math.pow(2, Number($('#pl-speed').value))) / 1.8;
    while (acc >= 1 && cursor < events.length) { acc -= 1; stepOnce(); }
    if (cursor >= events.length && !liveOpen) { playing = false; $('#pl-play').textContent = 'Play'; }
  }
}
tick();
loadIndex();

function waitForOffice() {
  return new Promise((resolve) => {
    const go = () => (window.office ? resolve(window.office) : setTimeout(go, 120));
    go();
  });
}
