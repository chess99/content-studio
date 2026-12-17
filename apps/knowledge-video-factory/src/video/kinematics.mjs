// Coordinates in canvas units, angles in radians. The caller owns the clock.
const point = p => Number.isFinite(p?.x) && Number.isFinite(p?.y);
const positive = n => Number.isFinite(n) && n > 0;

export function followChain(previous, head, spacing, maxTurn = Math.PI) {
  if (!point(head) || !previous.length || !previous.every(point) || !positive(spacing)
    || !positive(maxTurn) || maxTurn > Math.PI) throw new Error("检查关节坐标、节长和转角");
  const next = [{...head}];
  let angle;
  for (let i = 1; i < previous.length; ++i) {
    const p = next[i-1];
    let dx = previous[i].x - p.x, dy = previous[i].y - p.y;
    if (Math.hypot(dx,dy) < 1e-8) {
      dx = previous[i].x - previous[i-1].x;
      dy = previous[i].y - previous[i-1].y;
    }
    const direction = Math.atan2(dy,dx);
    if (angle === undefined) angle = direction;
    else {
      const delta = Math.atan2(Math.sin(direction-angle), Math.cos(direction-angle));
      angle += Math.max(-maxTurn, Math.min(maxTurn, delta));
    }
    next.push({x:p.x + spacing*Math.cos(angle), y:p.y + spacing*Math.sin(angle)});
  }
  return next;
}

// Clamp an unreachable target to the annulus, keeping both limb lengths intact.
export function solveLimb(root, target, upper, lower, bend = 1) {
  if (!point(root) || !point(target) || !positive(upper) || !positive(lower)
    || ![-1,1].includes(bend)) throw new Error("检查骨长、关节位置和弯曲方向");
  const dx = target.x-root.x, dy = target.y-root.y;
  const distance = Math.hypot(dx,dy);
  const d = Math.max(Math.abs(upper-lower), Math.min(distance, upper+lower));
  const ux = distance ? dx/distance : 1, uy = distance ? dy/distance : 0;
  const along = d ? (upper**2 - lower**2 + d**2)/(2*d) : 0;
  const offset = bend * Math.sqrt(Math.max(0,upper**2-along**2));
  return {
    joint: {x:root.x+along*ux-offset*uy, y:root.y+along*uy+offset*ux},
    end: {x:root.x+d*ux, y:root.y+d*uy},
    reachable: distance === d,
  };
}
