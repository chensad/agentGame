(() => {
  const { width: w, height: h, shipY, start, step } = StarBay;
  const $ = selector => document.querySelector(selector);
  const canvas = $('canvas'), ctx = canvas.getContext('2d');
  const keys = new Set(), digits = n => String(n).padStart(2, '0');
  // 没有中文字形的离线环境会把汉字画成相同的空框。
  ctx.font = '24px system-ui';
  const ink = c => ctx.measureText(c).actualBoundingBoxAscent;
  const fallback = ink('一') === ink('星') && ink('星') === ink('口');
  if (fallback) {
    document.documentElement.lang = 'en';
    document.title = $('#title').textContent = 'Star Bay';
    $('#label').textContent = 'Best';
    $('#note').textContent = 'Collect stars. Dodge rocks.';
    $('button').textContent = 'Launch';
    $('#move').textContent = 'Move or drag';
    $('#space').textContent = 'Space to start';
    canvas.setAttribute('aria-label', $('#note').textContent);
  }
  let g = start(), playing = false, last = 0, drag = null, best = 0;
  try { best = Number(localStorage.getItem('starbay.best')) || 0; } catch {}
  $('#best').textContent = digits(best);

  function launch() {
    if (playing) return;
    g = start();
    playing = true;
    $('#prompt').hidden = true;
  }
  function finish() {
    playing = false;
    drag = null;
    best = Math.max(best, g.score);
    $('#best').textContent = digits(best);
    try { localStorage.setItem('starbay.best', best); } catch {}
    $('#note').textContent = fallback ? 'Flight over · Score ' + g.score :
      (g.lives ? '航程结束' : '护盾耗尽') + ' · 拾取 ' + g.score + ' 颗星';
    $('button').textContent = fallback ? 'Fly again' : '再飞一次';
    $('#prompt').hidden = false;
  }
  $('button').onclick = launch;
  window.addEventListener('keydown', e => {
    if (e.code === 'Space') {
      e.preventDefault();
      if (!e.repeat) launch();
    }
    if (['ArrowLeft', 'ArrowRight', 'KeyA', 'KeyD'].includes(e.code)) {
      e.preventDefault();
      keys.add(e.code);
    }
  });
  window.addEventListener('keyup', e => keys.delete(e.code));
  window.addEventListener('blur', () => { drag = null; keys.clear(); });
  const field = $('section');
  function steer(e) {
    const rect = canvas.getBoundingClientRect();
    drag = (e.clientX - rect.left) * w / rect.width;
  }
  field.onpointerdown = e => {
    if (!playing || !e.isPrimary) return;
    field.setPointerCapture(e.pointerId);
    steer(e);
  };
  field.onpointermove = e => { if (drag !== null && e.isPrimary) steer(e); };
  field.onlostpointercapture = () => { drag = null; };

  // 使用低分辨率绘制远山、星云和带环行星。
  const sky = ctx.createLinearGradient(0, 0, 0, h);
  ['#16143c','#333384','#84529e','#ee8a9d'].forEach((color, i) => sky.addColorStop(i / 3, color));
  function rect(x, y, width, height, color) {
    ctx.fillStyle = color;
    ctx.fillRect(Math.round(x), Math.round(y), width, height);
  }
  function landscape(t) {
    rect(0, 0, w, h, sky);
    for (let i = 0; i < 90; i++) {
      const x = (71 * i + 37) % w, y = (131 * i + t * (3 + i % 6)) % h;
      rect(x, y, 1 + i % 2, 2, Math.sin(t * 2 + i) > .6 ? '#ffe9dc' : '#a49ee1');
      if (i % 13 === 0) {
        rect(x - 2, y, 5, 1, '#fff');
        rect(x, y - 2, 1, 5, '#fff');
      }
    }
    ctx.save();
    ctx.translate(271, 111);
    ctx.rotate(-.3);
    for (let i = -34; i <= 34; i += 2) {
      const r = Math.round(Math.sqrt(34 ** 2 - i ** 2));
      rect(-r, i, r * 2, 3, i < -22 ? '#ffc293' : i < 4 ? '#fc9194' : '#cf669a');
    }
    rect(-26,-16,31,4,'#ffb886');
    rect(7,-10,15,3,'#ffb886');
    rect(-53,2,106,5,'#ffe4aa');
    rect(-42,9,84,2,'#ffbfaa');
    ctx.restore();
    ['#915195','#503975','#282558'].forEach((color, i) => {
      for (let x = 0; x < w; x += 4) {
        const f = x + t * (4 + i * 3);
        const y = 306 + i * 40 + 28 * Math.sin(f * .024 + i) + 8 * Math.sin(f * .081);
        rect(x, y, 4, 180, color);
      }
    });
  }

  const ship = ['.....c.....','....cwc....','....cwc....','...cwbwc...',
    '.c.wwbww.c.','.ccwbbbwcc.','cwwwwwwwwwc','ccbdddddbcc','...y...y...'];
  const star = ['....y....','...ywy...','...ywy...','yyywwwyyy','.ywwwwwy.',
    '..ywwwy..','..yy.yy..','.yy...yy.'];
  const rock = ['..pppp...','.prrrpp..','prrdrrrp.','prddrrrpp','prrrrddrp',
    '.prrrddpp','.pprrrpp.','..ppppp..'];
  const colors = { c:'#66f7ea', w:'#fffbee', b:'#237ad5', d:'#45284d',
    y:'#ffca42', p:'#8d4569', r:'#ff876a' };
  function sprite(shape, x, y, scale) {
    shape.forEach((row, j) => [...row].forEach((key, i) => {
      if (key !== '.') rect(x + (i - row.length / 2) * scale, y + (j - shape.length / 2) * scale,
        scale, scale, colors[key]);
    }));
  }
  function draw(t) {
    landscape(t);
    if (playing) {
      for (const item of g.items) sprite(item.rock ? rock : star, item.x, item.y, 2);
    } else {
      sprite(star, 73, 132, 3);
      sprite(star, 118, 192, 2);
      sprite(rock, 280, 210, 3);
    }
    if (g.cooldown === 0 || Math.floor(t * 10) % 2 === 0) {
      const y = playing ? shipY : shipY + Math.sin(t * 3) * 3;
      for (const x of [-6, 6]) rect(g.x + x - 1, y + 13, 3, 6 + Math.round(Math.sin(t * 36) * 3), '#ff927a');
      sprite(ship, g.x, y, 3);
    }
    if (g.combo > 0) {
      ctx.fillStyle = '#ffec91';
      ctx.font = 'bold 16px monospace';
      ctx.fillText('+1', g.x - 10, shipY - 42 + g.combo * 68);
    }
    $('#score').textContent = '★ ' + digits(g.score);
    $('#health').textContent = '♥'.repeat(g.lives) + '♡'.repeat(3 - g.lives);
    $('#time').textContent = Math.ceil(g.time) + 's';
  }

  function frame(ms) {
    const dt = Math.min(.05, (ms - last) / 1000);
    last = ms;
    if (playing) {
      const right = keys.has('ArrowRight') || keys.has('KeyD');
      const left = keys.has('ArrowLeft') || keys.has('KeyA');
      const offset = drag === null ? (right - left) * 290 * dt :
        Math.max(-480 * dt, Math.min(480 * dt, drag - g.x));
      step(g, dt, g.x + offset);
      if (g.over) finish();
    }
    draw(ms / 1000);
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
})();
