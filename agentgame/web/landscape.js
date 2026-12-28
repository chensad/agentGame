// Draw once at a fixed pixel resolution. All views use the same local artwork.
const landscape = (() => {
  const canvas = document.createElement('canvas');
  canvas.width = 560;
  canvas.height = 116;
  canvas.setAttribute('aria-hidden', 'true');
  const ctx = canvas.getContext('2d');
  let seed = 127;
  const random = n => {
    seed = seed * 16807 % 2147483647;
    return Math.floor(seed / 2147483647 * n);
  };

  function rect(x, y, w, h, color) {
    ctx.fillStyle = color;
    ctx.fillRect(Math.floor(x), Math.floor(y), w, h);
  }

  function gradient(y, height, colors) {
    const fill = ctx.createLinearGradient(0, y, 0, y + height);
    colors.forEach((color, index) => fill.addColorStop(index / (colors.length - 1), color));
    rect(0, y, 560, height, fill);
  }

  function spark(x, y, color) {
    rect(x, y - 2, 1, 5, color);
    rect(x - 1, y, 3, 1, color);
    rect(x, y, 1, 1, '#fff');
  }

  function glow(x, y, r, color) {
    const g = ctx.createRadialGradient(x, y, 1, x, y, r);
    g.addColorStop(0, color);
    g.addColorStop(1, 'transparent');
    rect(x - r, y - r, 2 * r, 2 * r, g);
  }

  function pine(x, y, h, color) {
    rect(x, y - h, 1, h, color);
    for (let j = 1; j <= h - 3; j++) {
      const size = Math.floor(j * 0.22 - (h - j) % 5 * j / 33);
      rect(x - size, y - h + j, 2 * size + 1, 1, color);
    }
  }

  function ridge(points, fill, edge, trees = 0, shore = 116) {
    for (let i = 1; i < points.length; ++i) {
      const [ax, ay] = points[i - 1], [bx, by] = points[i];
      for (let x = ax; x < bx; ++x) {
        const y = Math.floor(ay + (by - ay) * (x - ax) / (bx - ax)) + random(2);
        rect(x, y, 1, Math.max(0, shore - y), fill);
        if (trees && !random(3)) pine(x, y + 1, 3 + random(trees), fill);
        if (!trees && ay < by) rect(x, y, 1, 1 + random(4), edge);
      }
    }
  }

  gradient(0, 78, ['#21164c', '#54389c', '#9252cd', '#f377bc', '#ffac8e']);
  const sunX = 407;
  glow(sunX, 50, 70, '#ff8435b0');
  for (let i = 0; i < 200; ++i) {
    const x = random(560), y = random(52);
    if (i % 18) rect(x, y, 1, 1, ['#afa8ff80', '#a794fa', '#ffdefe'][i % 3]);
    else spark(x, y, '#9de8ff');
  }
  for (const [x, y] of [[312, 19], [455, 24], [506, 8]]) {
    for (let i = 0; i < 10; i++) rect(x + i * 2, y - i, 2, 1, '#e7fcff' + (223 - 22 * i).toString(16));
  }
  for (let y = -24; y <= 24; y++) {
    if ([4, 10, 15, 16, 20, 21].includes(y)) continue;
    const dx = Math.round(Math.sqrt(24 * 24 - y * y));
    rect(sunX - dx, 49 + y, dx * 2 + 1, 1, ['#fff5ba', '#ffe59f', '#ffc38a', '#ff9e8c', '#ff8f95'][Math.floor((y + 24) / 10)]);
  }
  for (const [x, y] of [[322, 41], [358, 29], [379, 48], [450, 39], [487, 33], [507, 22]]) {
    for (let i = 0; i < 8; i++) rect(x + random(28) - 20, y + random(4), 9 + random(16), 1, i % 2 ? '#eb89d6ac' : '#fba1cd99');
  }
  ridge([[0, 40], [280, 50], [313, 31], [345, 59], [370, 47], [394, 68], [407, 66], [415, 69], [458, 44], [490, 59], [560, 24]], '#a35cc6', '#fb8dbd');
  ridge([[0, 34], [277, 60], [295, 51], [312, 56], [340, 39], [362, 59], [371, 60], [400, 75], [426, 68], [458, 57], [480, 42], [527, 61], [560, 46]], '#6241a8', '#b06ede');
  ridge([[0, 63], [310, 47], [331, 60], [346, 57], [383, 74], [413, 78], [445, 70], [493, 51], [560, 71]], '#3c3086', null, 5);
  gradient(76, 40, ['#dc7ebd', '#8056ca', '#3e3890', '#30285d']);
  for (let y = 76; y < 116; y++) {
    const spread = 4 + random(15);
    rect(sunX - spread + random(5), y, 2 * spread, 1, y < 84 ? '#ffb9a5' : '#fc8ccf');
    for (let j = 0; j < 5; j++) {
      rect(300 + random(185), y, 4 + random(26), 1, j % 2 ? '#836cde9c' : '#51389e85');
    }
  }
  ridge([[0, 64], [305, 49], [348, 74], [385, 84]], '#272068', null, 9, 85);
  ridge([[0, 59], [332, 74], [352, 91], [368, 94]], '#181c4b', null, 14, 96);
  ridge([[414, 94], [452, 77], [510, 59], [560, 32]], '#242161', null, 13, 96);
  for (let i = 0; i < 26; i++) {
    rect(337 + random(31), 96 + random(15), 6 + random(10), 1, '#181c4ba0');
    rect(411 + random(43), 96 + random(20), 4 + random(12), 1, '#242161a0');
  }
  for (const [x,y,h] of [[315,89,47], [332,96,36], [350,109,29], [513,85,43], [522,94,62], [551,90,79], [540,88,39]]) {
    pine(x, y, h, '#111439');
  }
  function land(start, end, surface) {
    for (let x = start; x < end; ++x) {
      const y = Math.round(surface(x));
      rect(x, y, 1, 117 - y, '#0f1331');
      rect(x, y, 1, 4 + random(7), '#26225c');
      rect(x, y, 1, 2 + random(4), '#3e3c92');
      rect(x, y, 1, 2 + random(2), '#167079');
      rect(x, y, 1, 1, '#55ecc4');
      if (!random(3)) rect(x, y - random(4), 1, 4, '#3dbfb0');
      if (!random(8)) {
        rect(x, y - 3, 1, 4, '#248798');
        rect(x, y - 4, 2, 2, random(3) ? '#fd7cb9' : '#ffdc8d');
      }
    }
  }
  land(0, 361, x => 112 - (361 - x) * 0.22 + Math.sin(x / 11) * 2);
  land(441, 560, x => 90 + Math.floor(Math.max(0, 459-x) / 6) * 3 - Math.floor(Math.max(0, x-490) / 11) * 2);
  for (const [x, y] of [[364, 83], [376, 71], [433, 83], [458, 67], [503, 76], [528, 65], [329, 69]]) {
    glow(x, y, 7, '#54f6c07f');
    spark(x, y, '#75ffdf');
  }

  const palette = {
    '#':'#141638', '+':'#6572ad', '@':'#25305b', w:'#fff6ee',
    b:'#a2c6f2', m:'#56f5d4', y:'#ffc564', o:'#fd7858'
  };
  const robot = [
    '          mmm',
    '          mwm',
    '          mmm',
    '           #',
    '         ###',
    '    ###########',
    '   #wwwwwwwwwwb#',
    '  #wwwwwwwwwwb++#',
    '  #w#########b++#',
    ' ##w#@@@@@@@#bb##',
    '#ybw#@m@@@m@#byyy#',
    '#obw#@m@@@m@#byyo#',
    ' ##w#@@@@@@@#boo#',
    '  #bw#######bb+#',
    '   #bbbbbbbbb+#',
    '    ##########',
    '     #wbbww+#',
    '    #wwwwwww####',
    '   #wb#mmb#wb#y#',
    '   #bb#bbb#bb#o#',
    '   #++#+++#++###',
    '    ##@@@@@##',
    '    #wb# #wb#',
    '   #wbb# #wbb#',
    '   ####   ####'
  ];
  const ox = 466, oy = 40;
  glow(ox + 23, oy + 3, 10, '#68fffa');
  robot.forEach((row, y) => Array.from(row).forEach((c, x) => {
    if (palette[c]) rect(ox + x * 2, oy + y * 2, 2, 2, palette[c]);
  }));
  return canvas;
})();
