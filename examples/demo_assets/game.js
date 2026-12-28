// 纯逻辑，时间以秒计。传入随机数函数即可复现一局。
const StarBay = (() => {
  const width = 360, height = 420, shipY = 362;
  function start() {
    return { x: width / 2, score: 0, lives: 3, time: 45, next: 0,
      cooldown: 0, items: [], combo: 0, over: false };
  }

  function step(g, dt, target, random = Math.random) {
    if (g.over) return;
    g.x = Math.max(17, Math.min(width - 17, target));
    g.time = Math.max(0, g.time - dt);
    g.cooldown = Math.max(0, g.cooldown - dt);
    g.next -= dt;
    if (g.next <= 0) {
      g.items.push({ x: 14 + random() * (width - 28), y: -12,
        rock: random() < .28, speed: 105 + (45 - g.time) * 2 + random() * 50 });
      g.next = .29 + g.time / 190;
    }
    g.items = g.items.filter(item => {
      item.y += item.speed * dt;
      if (Math.abs(item.x - g.x) < 21 && Math.abs(item.y - shipY) < 15) {
        if (!item.rock) {
          g.score++;
          g.combo = 0.25;
        } else if (g.cooldown === 0) {
          g.lives--;
          g.cooldown = 1;
        }
        return false;
      }
      return item.y < height + 12;
    });
    g.combo = Math.max(0, g.combo - dt);
    g.over = g.lives <= 0 || g.time <= 0;
  }

  return { width, height, shipY, start, step };
})();
