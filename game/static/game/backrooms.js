// The Backrooms: Level 0 demo. A tiny software raycaster, no libraries, no image assets.
(() => {
  'use strict';

  const canvas = document.getElementById('view');
  const ctx = canvas.getContext('2d');
  const W = canvas.width, H = canvas.height;
  const img = ctx.createImageData(W, H);
  const buf = new Uint32Array(img.data.buffer);
  const zbuf = new Float32Array(W);
  const DEMO_SECONDS = Number(canvas.dataset.seconds) || 5;

  const $ = (id) => document.getElementById(id);
  const ui = {
    timer: $('timer'), msg: $('msg'), start: $('overlay-start'), end: $('overlay-end'),
    summary: $('summary'), tested: $('tested'), again: $('again'), saved: $('saved'),
    radio: $('radio'), radioText: $('radio-text'), journal: $('journal'), outcome: $('outcome'),
  };

  // The layout is generated on the server from a seed (game/levelgen.py).
  // '.' = open, '#' = wall, 'E' = the exit door (solid, drawn as a door).
  const LEVEL = JSON.parse(document.getElementById('level-data').textContent);
  const MAP = LEVEL.rows;
  const MW = MAP[0].length, MH = MAP.length;
  const isWall = (x, y) => x < 0 || y < 0 || x >= MW || y >= MH || MAP[y | 0][x | 0] !== '.';
  const isExit = (x, y) => MAP[y] && MAP[y][x] === 'E';

  // ---- tunables ----
  const MOVE_SPEED = 2.6;   // tiles / s
  const TURN_SPEED = 2.5;   // rad / s
  const RADIUS = 0.22;      // player collision radius
  const FOV_PLANE = 0.66;
  const ENTITY_SPEED = 1.6;  // tiles / s: slower than the player, so you can outrun it
  const ENTITY_RADIUS = 0.2;
  const CATCH_RANGE = 0.55;  // it catches you when its centre is this close to yours
  const STUN_TIME = 2;       // seconds a pipe hit freezes it
  const ATTACK_TIME = 0.3;
  const ATTACK_RANGE = 1.7;
  const EXIT_REACH = RADIUS + 0.15;  // > RADIUS + the largest step (2.6 tiles/s x 0.05 s), so a stop short of the door still counts

  const KEYMAP = {
    KeyW: 'fwd', ArrowUp: 'fwd', KeyS: 'back', ArrowDown: 'back',
    KeyA: 'left', ArrowLeft: 'left', KeyD: 'right', ArrowRight: 'right', Space: 'attack',
  };
  const KEY_LABELS = { KeyW: 'W', KeyA: 'A', KeyS: 'S', KeyD: 'D', ArrowUp: '↑', ArrowLeft: '←', ArrowDown: '↓', ArrowRight: '→', Space: 'SPACE' };

  // ---- state ----
  let state, outcome, timeLeft, player, ent, stats, held, attackT, touchT, msgT, walkPhase, flicker, flickerT;
  let runSeq = 0;  // bumps on every restart, so late radio replies can't land on a newer run

  function reset() {
    runSeq++;
    state = 'ready';
    outcome = null;
    timeLeft = DEMO_SECONDS;
    player = { x: LEVEL.start.x, y: LEVEL.start.y, a: LEVEL.start.a };
    ent = { x: LEVEL.entity.x, y: LEVEL.entity.y, alive: true, hitT: 0, stunT: 0 };
    trailFrom = -1;
    stats = { dist: 0, turned: 0, attacks: 0, hits: 0, touched: 0, tested: new Set() };
    held = new Set();
    attackT = 0; touchT = 0; msgT = 0; walkPhase = 0; flicker = 1; flickerT = 0;
    ui.start.hidden = false;
    ui.end.hidden = true;
    if (ui.saved) ui.saved.textContent = '';
    if (ui.journal) { ui.journal.hidden = true; ui.journal.textContent = ''; }
    ui.msg.textContent = '';
    ui.timer.textContent = DEMO_SECONDS.toFixed(1) + 's';
  }

  function start() {
    state = 'running';
    ui.start.hidden = true;
    startHum();
    post(canvas.dataset.startedUrl, {}).catch(() => {});  // Play Now experiment conversion
  }

  function post(url, body) {
    if (!url) return Promise.reject(new Error('no url'));
    return fetch(url, {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': canvas.dataset.csrf },
      body: JSON.stringify(body),
    }).then((r) => (r.ok ? r.json() : Promise.reject(r.status)));
  }

  const HEADLINES = { escaped: 'ESCAPED', caught: 'CAUGHT', timeout: 'THE TAPE RAN OUT' };

  // outcome: 'escaped' (reached the exit door), 'caught' (the entity got you) or 'timeout' (the clock ran out)
  function end(how) {
    state = 'over';
    outcome = how;
    held.clear();
    const all = Object.keys(KEY_LABELS);
    const took = (DEMO_SECONDS - timeLeft).toFixed(1);
    ui.outcome.textContent = HEADLINES[how];
    ui.summary.innerHTML =
      (how === 'escaped' ? `Escaped in <b>${took}s</b> · ` : `Lost for <b>${took}s</b> · `) +
      `walked <b>${stats.dist.toFixed(1)}</b> tiles · ` +
      `${stats.attacks} attack${stats.attacks === 1 ? '' : 's'}, ${stats.hits} hit${stats.hits === 1 ? '' : 's'}` +
      (how === 'caught' ? ' · <b>it caught you</b>' : stats.hits ? ` · stunned it ${stats.hits} time${stats.hits === 1 ? '' : 's'}` : ' · it is still out there');
    ui.tested.textContent = 'Controls tested: ' + all.map((c) => KEY_LABELS[c] + (stats.tested.has(c) ? ' ✓' : ' ·')).join('  ');
    ui.end.hidden = false;
    saveRun().then((runId) => askRadio('ended', runId));
  }

  // ---- the radio: AI survival assistant (server calls the LLM; see assistant/llm.py) ----
  let radioBusy = false;
  function situation(phase, runId) {
    const dx = ent.x - player.x, dy = ent.y - player.y;
    let ang = Math.atan2(dy, dx) - player.a;
    ang = Math.atan2(Math.sin(ang), Math.cos(ang));
    const s = {
      phase, time_left: +timeLeft.toFixed(2), seconds_total: DEMO_SECONDS, distance: +stats.dist.toFixed(2),
      attacks: stats.attacks, hits: stats.hits, touched: stats.touched, entity_alive: ent.alive,
      entity_distance: +Math.min(100, Math.hypot(dx, dy)).toFixed(2), entity_ahead: Math.abs(ang) < 0.8,
      entity_stunned: ent.stunT > 0, ...exitClues(),
    };
    if (outcome) s.outcome = outcome;
    if (runId) s.run_id = runId;
    return s;
  }
  let radioQueuedEnd = null;  // end-of-run request that arrived while a hint was still pending
  function askRadio(phase, runId, snapshot) {
    const url = canvas.dataset.radioUrl;
    if (!url || !ui.radio) return;
    const body = snapshot || situation(phase, runId);
    if (radioBusy) {
      // Never drop the end-of-run journal: send it as soon as the pending hint returns.
      // (A second mid-run H press while one is pending is simply ignored.)
      if (phase === 'ended') radioQueuedEnd = { runId, body, seq: runSeq };
      return;
    }
    const seq = runSeq;
    radioBusy = true;
    ui.radio.classList.add('waiting');
    ui.radioText.textContent = 'kkhhhh… tuning…';
    post(url, body)
      .then((d) => {
        ui.radioText.textContent = d.hint;
        // Only show a journal for the run that is still on screen (not after R restarted it).
        if (phase === 'ended' && ui.journal && seq === runSeq) {
          ui.journal.innerHTML = '<b>JOURNAL</b> ';
          ui.journal.append(document.createTextNode(d.journal));
          ui.journal.hidden = false;
        }
      })
      .catch((status) => { ui.radioText.textContent = status === 429 ? 'The radio is silent. It has said enough for today.' : 'Only static.'; })
      .finally(() => {
        radioBusy = false;
        ui.radio.classList.remove('waiting');
        const queued = radioQueuedEnd;
        radioQueuedEnd = null;
        if (queued && queued.seq === runSeq) askRadio('ended', queued.runId, queued.body);
      });
  }

  // Send the finished run to the server, which stores it for the logged-in player.
  function saveRun() {
    const url = canvas.dataset.saveUrl;
    if (!url || !ui.saved) return Promise.resolve(null);
    ui.saved.textContent = 'saving run…';
    const run = {
      seconds: +(DEMO_SECONDS - timeLeft).toFixed(2), distance: +stats.dist.toFixed(2),
      attacks: stats.attacks, hits: stats.hits, touched: stats.touched, banished: !ent.alive,
      outcome, seed: LEVEL.seed,
    };
    return post(url, run)
      .then((d) => { ui.saved.textContent = (d.personal_best || d.first_run) ? 'Run saved · NEW PERSONAL BEST' : 'Run saved to your history'; return d.id; })
      .catch(() => { ui.saved.textContent = 'Could not save this run.'; return null; });
  }

  function flash(text) { ui.msg.textContent = text; msgT = 1.2; }

  // ---- input ----
  const down = (action) => {
    for (const code of held) if (KEYMAP[code] === action) return 1;
    return 0;
  };

  function lightKey(code, on) {
    const el = document.querySelector(`.keypanel [data-code="${code}"]`);
    if (el) el.classList.toggle('on', on);
  }


  window.addEventListener('keydown', (e) => {
    // A focused checkbox or button keeps Space/Enter (to toggle or press it).
    // Every other key still drives the game, so ticking a setting never "freezes" it.
    if ((e.code === 'Space' || e.code === 'Enter') && e.target?.closest?.('input, button, select, textarea, a')) return;
    const action = KEYMAP[e.code];
    if (action || e.code === 'KeyR' || e.code === 'KeyM' || e.code === 'KeyH') e.preventDefault();
    lightKey(e.code, true);
    if (e.code === 'KeyR') { newRun(); return; }
    if (e.code === 'KeyM') { toggleMute(); return; }
    if (e.code === 'KeyH') { if (!e.repeat) askRadio(state === 'over' ? 'ended' : 'running'); return; }
    if (!action || state === 'over') return;
    if (state === 'ready') start();
    stats.tested.add(e.code);
    if (action === 'attack') { if (!e.repeat) attack(); } else held.add(e.code);
  });
  window.addEventListener('keyup', (e) => { held.delete(e.code); lightKey(e.code, false); });
  window.addEventListener('blur', () => { held.clear(); document.querySelectorAll('.keypanel .on').forEach((el) => el.classList.remove('on')); });
   // Touchscreen controls for phones
  document.querySelectorAll('.touch-button').forEach((button) => {
    const code = button.dataset.key;
    const action = KEYMAP[code];
    if (!action) return;

    const release = () => {
      held.delete(code);
      button.classList.remove('pressed');
      lightKey(code, false);
    };

    button.addEventListener('pointerdown', (e) => {
      e.preventDefault();
      if (state === 'over') return;
      if (state === 'ready') start();

      stats.tested.add(code);
      button.classList.add('pressed');
      lightKey(code, true);

      if (action === 'attack') {
        attack();
      } else {
        held.add(code);
      }

      button.setPointerCapture(e.pointerId);
    });

    button.addEventListener('pointerup', release);
    button.addEventListener('pointercancel', release);
    button.addEventListener('lostpointercapture', release);
    button.addEventListener('contextmenu', (e) => e.preventDefault());
  });
  // The RADIO touch button does what H does on a keyboard.
  const radioButton = document.querySelector('.touch-radio');
  if (radioButton) {
    radioButton.addEventListener('pointerdown', (e) => {
      e.preventDefault();
      askRadio(state === 'over' ? 'ended' : 'running');
    });
  }
  ui.again.addEventListener('click', newRun);

  // Every run gets a new layout: reload /play/ without a seed. A replay link
  // (/play/?seed=N) keeps replaying layout N until the player picks "new layout".
  function newRun() {
    const params = new URLSearchParams(location.search);
    if (params.has('seed')) { reset(); return; }
    location.assign(location.pathname + location.search);
  }

  function attack() {
    if (attackT > 0) return;
    attackT = ATTACK_TIME;
    stats.attacks++;
    const dx = ent.x - player.x, dy = ent.y - player.y;
    let ang = Math.atan2(dy, dx) - player.a;
    ang = Math.atan2(Math.sin(ang), Math.cos(ang));
    if (Math.hypot(dx, dy) < ATTACK_RANGE && Math.abs(ang) < 0.45) {
      if (ent.stunT > 0) { flash('it is already reeling'); return; }  // no stun-locking it
      stats.hits++;
      ent.hitT = 0.2;
      ent.stunT = STUN_TIME;
      flash('STUNNED');
    } else {
      flash('miss');
    }
  }

  // ---- simulation ----
  // Walls stop the player RADIUS short of a wall, but exactly where depends on the frame's
  // step size, so test for the door just beyond that instead of a fixed distance.
  function touchingExit() {
    const { x, y } = player;
    return isExit((x + EXIT_REACH) | 0, y | 0) || isExit((x - EXIT_REACH) | 0, y | 0) ||
           isExit(x | 0, (y + EXIT_REACH) | 0) || isExit(x | 0, (y - EXIT_REACH) | 0);
  }

  function tryMove(obj, dx, dy, r) {
    let moved = 0;
    if (!isWall(obj.x + dx + Math.sign(dx) * r, obj.y)) { obj.x += dx; moved += Math.abs(dx); }
    if (!isWall(obj.x, obj.y + dy + Math.sign(dy) * r)) { obj.y += dy; moved += Math.abs(dy); }
    return moved;
  }

  // ---- accessibility settings (#9): saved per account on the server ----
  // The page renders each player's saved choices into the checkboxes. A player who has
  // never saved any gets "reduce flicker" on if their OS asks for reduced motion.
  const settingsBox = document.querySelector('.accessibility-settings');
  const reduceFlickerCheckbox = document.getElementById('reduce-flicker');
  const prefersReducedMotion = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  if (settingsBox && settingsBox.dataset.saved !== 'true' && prefersReducedMotion) reduceFlickerCheckbox.checked = true;

  function saveSettings() {
    if (!settingsBox) return;
    post(settingsBox.dataset.url, { reduce_flicker: reduceFlickerCheckbox.checked, muted: muteSoundCheckbox.checked })
      .then(() => { settingsBox.dataset.saved = 'true'; })
      .catch(() => { flash('could not save settings'); });
  }

  reduceFlickerCheckbox.addEventListener('change', saveSettings);


  function update(dt) {
    attackT = Math.max(0, attackT - dt);
    touchT = Math.max(0, touchT - dt);
    ent.hitT = Math.max(0, ent.hitT - dt);
    ent.stunT = Math.max(0, ent.stunT - dt);
    if (msgT > 0 && (msgT -= dt) <= 0) ui.msg.textContent = '';


    // Fluorescent flicker (optional for accessibility)
    if (reduceFlickerCheckbox.checked) {
      flicker = 1;
    } else {
      flickerT -= dt;
      if (flickerT <= 0) {
        flicker = Math.random() < 0.12 ? 0.55 + Math.random() * 0.25 : 1;
        flickerT = flicker < 1 ? 0.05 + Math.random() * 0.08 : 0.3 + Math.random() * 1.2;
      }
    }


    if (state !== 'running') return;

    timeLeft -= dt;
    if (timeLeft <= 0) { timeLeft = 0; ui.timer.textContent = '0.0s'; end('timeout'); return; }
    ui.timer.textContent = timeLeft.toFixed(1) + 's';

    const turn = down('right') - down('left');
    const move = down('fwd') - down('back');
    player.a += turn * TURN_SPEED * dt;
    stats.turned += Math.abs(turn * TURN_SPEED * dt);
    if (move) {
      const step = move * MOVE_SPEED * dt;
      stats.dist += tryMove(player, Math.cos(player.a) * step, Math.sin(player.a) * step, RADIUS);
      walkPhase += dt * 9;
      if (touchingExit()) { end('escaped'); return; }
    }

    if (Math.hypot(player.x - ent.x, player.y - ent.y) < CATCH_RANGE) {
      stats.touched++;
      touchT = 0.8;
      end('caught');
      return;
    }
    if (ent.stunT === 0) {
      const t = chaseTarget();
      const dx = t.x - ent.x, dy = t.y - ent.y, d = Math.hypot(dx, dy);
      if (d > 1e-3) {
        const step = Math.min(d, ENTITY_SPEED * dt);
        tryMove(ent, (dx / d) * step, (dy / d) * step, ENTITY_RADIUS);
      }
    }
  }

  // ---- the hunt: the entity follows the shortest path to you, around walls ----
  // `trail` holds, for every open tile, how many steps it is from the player's tile
  // (breadth-first search). It is rebuilt whenever the player steps onto a new tile.
  const trail = new Int16Array(MW * MH);
  let trailFrom = -1;
  function updateTrail() {
    const from = (player.y | 0) * MW + (player.x | 0);
    if (from === trailFrom) return;
    trailFrom = from;
    trail.fill(-1);
    trail[from] = 0;
    const queue = [from];
    for (let i = 0; i < queue.length; i++) {
      const c = queue[i], cx = c % MW, cy = (c / MW) | 0;
      for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
        const nx = cx + dx, ny = cy + dy, n = ny * MW + nx;
        if (!isWall(nx, ny) && trail[n] < 0) { trail[n] = trail[c] + 1; queue.push(n); }
      }
    }
  }

  // ---- exit clues for the radio: which way the route to the door heads, how long it is ----
  // Steps from every open tile to the exit, computed once per layout (the door never moves).
  const exitSteps = new Int16Array(MW * MH).fill(-1);
  (() => {
    const ex = LEVEL.exit.x | 0, ey = LEVEL.exit.y | 0, queue = [];
    for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      if (!isWall(ex + dx, ey + dy)) { exitSteps[(ey + dy) * MW + ex + dx] = 1; queue.push((ey + dy) * MW + ex + dx); }
    }
    for (let i = 0; i < queue.length; i++) {
      const c = queue[i], cx = c % MW, cy = (c / MW) | 0;
      for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
        const nx = cx + dx, ny = cy + dy, n = ny * MW + nx;
        if (!isWall(nx, ny) && exitSteps[n] < 0) { exitSteps[n] = exitSteps[c] + 1; queue.push(n); }
      }
    }
  })();

  function exitClues() {
    let x = player.x | 0, y = player.y | 0;
    const steps = exitSteps[y * MW + x];
    if (steps < 0) return {};
    // Follow the route a few tiles ahead and see which way that is from where the player faces.
    for (let i = 0; i < 4 && exitSteps[y * MW + x] > 1; i++) {
      for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
        const n = exitSteps[(y + dy) * MW + x + dx];
        if (n >= 0 && n < exitSteps[y * MW + x]) { x += dx; y += dy; break; }
      }
    }
    const tx = exitSteps[y * MW + x] === 1 && steps <= 4 ? LEVEL.exit.x : x + 0.5;
    const ty = exitSteps[y * MW + x] === 1 && steps <= 4 ? LEVEL.exit.y : y + 0.5;
    let ang = Math.atan2(ty - player.y, tx - player.x) - player.a;
    ang = Math.atan2(Math.sin(ang), Math.cos(ang));  // positive = to the player's right
    const way = Math.abs(ang) < Math.PI / 4 ? 'ahead' : Math.abs(ang) > (3 * Math.PI) / 4 ? 'behind' : ang > 0 ? 'right' : 'left';
    return { exit_steps: steps, exit_way: way, exit_in_sight: doorInSight() };
  }

  // Is there an unbroken line from the player to the door? (Walls block it; the door tile ends it.)
  function doorInSight() {
    const d = Math.hypot(LEVEL.exit.x - player.x, LEVEL.exit.y - player.y), n = Math.ceil(d * 4);
    for (let i = 1; i <= n; i++) {
      const x = player.x + ((LEVEL.exit.x - player.x) * i) / n, y = player.y + ((LEVEL.exit.y - player.y) * i) / n;
      if (isExit(x | 0, y | 0)) return true;
      if (isWall(x, y)) return false;
    }
    return true;
  }

  // Can a body of the entity's size slide straight from a to b without touching a wall?
  function clearLine(a, b) {
    const d = Math.hypot(b.x - a.x, b.y - a.y), n = Math.ceil(d * 4);
    for (let i = 1; i <= n; i++) {
      const x = a.x + ((b.x - a.x) * i) / n, y = a.y + ((b.y - a.y) * i) / n;
      for (const [ox, oy] of [[0, 0], [ENTITY_RADIUS, ENTITY_RADIUS], [-ENTITY_RADIUS, ENTITY_RADIUS], [ENTITY_RADIUS, -ENTITY_RADIUS], [-ENTITY_RADIUS, -ENTITY_RADIUS]]) {
        if (isWall(x + ox, y + oy)) return false;
      }
    }
    return true;
  }

  // Where the entity heads next: straight at you if nothing is in the way,
  // otherwise the centre of the neighbouring tile that is one step closer to you.
  function chaseTarget() {
    if (clearLine(ent, player)) return player;
    updateTrail();
    const ex = ent.x | 0, ey = ent.y | 0;
    let best = null, bestD = trail[ey * MW + ex];
    if (bestD < 0) bestD = Infinity;  // knocked onto an odd tile: take any step that leads to you
    for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      const nx = ex + dx, ny = ey + dy, d = isWall(nx, ny) ? -1 : trail[ny * MW + nx];
      if (d >= 0 && d < bestD) { bestD = d; best = { x: nx + 0.5, y: ny + 0.5 }; }
    }
    // Already on the best tile (or between tiles): line up with its centre first.
    return best || { x: ex + 0.5, y: ey + 0.5 };
  }

  // ---- rendering ----
  const FOG = [24, 20, 8];
  const pack = (r, g, b, s) =>
    (0xff000000 | (((FOG[2] + (b - FOG[2]) * s) | 0) << 16) | (((FOG[1] + (g - FOG[1]) * s) | 0) << 8) | ((FOG[0] + (r - FOG[0]) * s) | 0)) >>> 0;
  const shade = (dist) => Math.max(0, Math.min(1, flicker * (1.12 - dist * 0.1)));
  const hash = (x, y) => {
    let h = (Math.imul(x, 374761393) + Math.imul(y, 668265263)) | 0;
    h = Math.imul(h ^ (h >>> 13), 1274126177);
    return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
  };
  const mod = (n, m) => ((n % m) + m) % m;

  // "EXIT" in a 3x5 pixel font, with a 1-pixel margin: 17 x 7 cells across the sign.
  const EXIT_FONT = ['111101111111', '100101010010', '110010010010', '100101010010', '111101111010'];
  function exitSignPixel(u, v) {
    const col = Math.floor(u * 17) - 1, row = Math.floor(v * 7) - 1;
    if (row < 0 || row > 4 || col < 0 || col > 14 || col % 4 === 3) return false;
    return EXIT_FONT[row][(col >> 2) * 3 + (col & 3)] === '1';
  }

  function entityPixel(u, v) {
    // eyes (glow, ignore fog)
    if ((u - 0.44) ** 2 + (v - 0.13) ** 2 < 0.0011 || (u - 0.56) ** 2 + (v - 0.13) ** 2 < 0.0011) return 2;
    const du = Math.abs(u - 0.5);
    if ((du / 0.13) ** 2 + ((v - 0.14) / 0.11) ** 2 < 1) return 1;                 // head
    if (v > 0.22 && v < 0.64 && du < 0.13) return 1;                                // torso
    if (v > 0.25 && v < 0.8 && du > 0.16 && du < 0.205) return 1;                   // long arms
    if (v >= 0.64 && (Math.abs(u - 0.43) < 0.045 || Math.abs(u - 0.57) < 0.045)) return 1; // legs
    return 0;
  }

  function render() {
    const { x: px, y: py, a } = player;
    const dirX = Math.cos(a), dirY = Math.sin(a);
    const planeX = -dirY * FOV_PLANE, planeY = dirX * FOV_PLANE;
    const bob = state === 'running' && (down('fwd') || down('back')) ? Math.sin(walkPhase) * 2 : 0;
    const hz = (H >> 1) + Math.round(bob);

    // floor (carpet) and ceiling (tiles + light panels)
    const rx0 = dirX - planeX, ry0 = dirY - planeY, rx1 = dirX + planeX, ry1 = dirY + planeY;
    for (let y = 0; y < H; y++) {
      const floor = y > hz;
      const p = floor ? y - hz : hz - y;
      const row = y * W;
      if (p === 0) { buf.fill(pack(0, 0, 0, 0), row, row + W); continue; }
      const dist = (0.5 * H) / p;
      const sx = (dist * (rx1 - rx0)) / W, sy = (dist * (ry1 - ry0)) / W;
      let fx = px + dist * rx0, fy = py + dist * ry0;
      const s = shade(dist);
      for (let x = 0; x < W; x++) {
        const cx = Math.floor(fx), cy = Math.floor(fy), tx = fx - cx, ty = fy - cy;
        if (floor) {
          const n = hash((fx * 12) | 0, (fy * 12) | 0);
          buf[row + x] = pack(120 + n * 26, 104 + n * 22, 48 + n * 12, s);
        } else if (mod(cx, 3) === 1 && mod(cy, 3) === 1 && tx > 0.18 && tx < 0.82 && ty > 0.3 && ty < 0.7) {
          buf[row + x] = pack(255, 252, 228, Math.min(1, s * 1.4 + 0.15));
        } else if (tx < 0.035 || ty < 0.035) {
          buf[row + x] = pack(140, 134, 108, s);
        } else {
          buf[row + x] = pack(206, 199, 168, s);
        }
        fx += sx; fy += sy;
      }
    }

    // walls (DDA)
    for (let x = 0; x < W; x++) {
      const cam = (2 * x) / W - 1;
      const rdx = dirX + planeX * cam, rdy = dirY + planeY * cam;
      let mx = Math.floor(px), my = Math.floor(py);
      const ddx = Math.abs(1 / rdx), ddy = Math.abs(1 / rdy);
      const stepX = rdx < 0 ? -1 : 1, stepY = rdy < 0 ? -1 : 1;
      let sdx = rdx < 0 ? (px - mx) * ddx : (mx + 1 - px) * ddx;
      let sdy = rdy < 0 ? (py - my) * ddy : (my + 1 - py) * ddy;
      let side = 0;
      for (let i = 0; i < 64; i++) {
        if (sdx < sdy) { sdx += ddx; mx += stepX; side = 0; } else { sdy += ddy; my += stepY; side = 1; }
        if (isWall(mx, my)) break;
      }
      const dist = Math.max(0.05, side === 0 ? sdx - ddx : sdy - ddy);
      zbuf[x] = dist;
      const lineH = H / dist;
      const y0 = Math.floor(hz - lineH / 2), y1 = Math.floor(hz + lineH / 2);
      let wx = side === 0 ? py + dist * rdy : px + dist * rdx;
      wx -= Math.floor(wx);
      const stripe = (wx * 10) % 1 < 0.16;
      const stain = hash(mx * 31 + my * 17, (wx * 4) | 0);
      const s = shade(dist) * (side ? 0.8 : 1);
      const door = isExit(mx, my);
      const du = (side === 0 && rdx < 0) || (side === 1 && rdy > 0) ? 1 - wx : wx;  // door texture u, not mirrored
      for (let y = Math.max(0, y0); y < Math.min(H, y1); y++) {
        const v = (y - y0) / (y1 - y0);
        let r, g, b;
        if (door) {
          const sign = du > 0.3 && du < 0.7 && v > 0.07 && v < 0.17;
          if (sign) {                                                              // EXIT sign glows through the fog
            const lit = exitSignPixel((du - 0.3) / 0.4, (v - 0.07) / 0.1);
            buf[y * W + x] = lit ? pack(150, 255, 170, 1) : pack(20, 120, 50, 1);
            continue;
          }
          if (du > 0.2 && du < 0.8 && v > 0.22 && v < 0.95) {
            if (du < 0.25 || du > 0.75 || v < 0.27) { r = 64; g = 56; b = 38; }   // door frame
            else if (Math.abs(du - 0.68) < 0.025 && Math.abs(v - 0.6) < 0.03) { r = 220; g = 210; b = 160; } // handle
            else { r = 118; g = 116; b = 96; }                                     // metal door
            buf[y * W + x] = pack(r, g, b, s);
            continue;
          }
        }
        if (v > 0.93) { r = 92; g = 74; b = 36; }               // baseboard
        else if (stripe) { r = 186; g = 166; b = 88; }
        else { r = 214; g = 194; b = 106; }
        if (stain > 0.8 && v > 0.55 && v < 0.93) { r *= 0.86; g *= 0.84; b *= 0.8; } // water damage
        buf[y * W + x] = pack(r, g, b, s);
      }
    }

    // entity billboard
    {
      const sx = ent.x - px, sy = ent.y - py;
      const inv = 1 / (planeX * dirY - dirX * planeY);
      const tX = inv * (dirY * sx - dirX * sy);
      const tY = inv * (-planeY * sx + planeX * sy);
      if (tY > 0.15) {
        const screenX = Math.floor((W / 2) * (1 + tX / tY));
        const bottom = hz + H / (2 * tY);
        const h = (0.95 * H) / tY, w = h * 0.55;
        const top = bottom - h, left = screenX - w / 2;
        const s = shade(tY);
        const fade = reduceFlickerCheckbox.checked
          ? 1
          : (ent.stunT > 0 ? 0.55 + 0.25 * Math.sin(ent.stunT * 40) : 1);

        for (let x = Math.max(0, Math.floor(left)); x < Math.min(W, Math.ceil(left + w)); x++) {
          if (tY >= zbuf[x]) continue;
          const u = (x - left) / w;
          for (let y = Math.max(0, Math.floor(top)); y < Math.min(H, Math.ceil(bottom)); y++) {
            const v = (y - top) / h;
            const p = entityPixel(u, v);
            if (!p) continue;
            if (fade < 1 && hash(x * 7 + y, (fade * 30) | 0) > fade) continue;
            if (ent.hitT > 0) buf[y * W + x] = pack(220, 30, 30, 1);
            else buf[y * W + x] = p === 2 ? pack(255, 255, 240, 1) : pack(10, 9, 6, Math.max(s, 0.85));
          }
        }
      }
    }

    ctx.putImageData(img, 0, 0);

    // crosshair
    ctx.fillStyle = 'rgba(255,255,240,0.7)';
    ctx.fillRect(W / 2 - 1, hz - 1, 2, 2);

    // weapon: a length of pipe
    const swing = attackT > 0 ? Math.sin((1 - attackT / ATTACK_TIME) * Math.PI) : 0;
    ctx.save();
    ctx.translate(W * 0.8, H + 8 - bob * 2);
    ctx.rotate(-0.45 - swing * 1.0);
    ctx.fillStyle = '#585c60'; ctx.fillRect(-4, -105, 8, 105);
    ctx.fillStyle = '#7a7f84'; ctx.fillRect(-4, -105, 3, 105);
    ctx.fillStyle = '#3b3e41'; ctx.fillRect(-6, -110, 12, 9);
    ctx.fillStyle = '#b98c62'; ctx.fillRect(-9, -26, 18, 26);
    ctx.restore();

    if (touchT > 0) { ctx.fillStyle = `rgba(170,0,0,${touchT * 0.8})`; ctx.fillRect(0, 0, W, H); }
  }

  // ---- ambient hum (starts on first key press; M toggles) ----
  let audio = null, muted = false;
  function startHum() {
    if (audio) return;
    try {
      const ac = new (window.AudioContext || window.webkitAudioContext)();
      const gain = ac.createGain();
      gain.gain.value = muted ? 0 : 0.03;
      const lp = ac.createBiquadFilter();
      lp.type = 'lowpass'; lp.frequency.value = 500;
      [60, 120, 240].forEach((f, i) => {
        const o = ac.createOscillator();
        o.type = i === 0 ? 'sawtooth' : 'sine';
        o.frequency.value = f;
        o.connect(lp); o.start();
      });
      lp.connect(gain); gain.connect(ac.destination);
      audio = { ac, gain };
    } catch (_) { /* audio is optional */ }
  }


  const muteSoundCheckbox = document.getElementById('mute-sound');

  function setMuted(value) {
    muted = value;
    muteSoundCheckbox.checked = muted;
    if (audio) audio.gain.gain.value = muted ? 0 : 0.03;
  }

  function toggleMute() {
    setMuted(!muted);
    saveSettings();
    flash(muted ? 'muted' : 'sound on');
  }

  muteSoundCheckbox.addEventListener('change', () => {
    setMuted(muteSoundCheckbox.checked);
    saveSettings();
  });

  setMuted(muteSoundCheckbox.checked);  // the saved choice, rendered by the server


  // ---- loop ----
  reset();
  let last = performance.now();
  function frame(now) {
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    update(dt);
    render();
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);

  // test hook (used by automated browser checks)
  window.__backrooms = { get state() { return state; }, get stats() { return stats; }, get player() { return player; }, get ent() { return ent; }, get timeLeft() { return timeLeft; }, get outcome() { return outcome; }, level: LEVEL, exitClues: () => exitClues() };
})();
