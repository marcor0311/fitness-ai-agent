import type { Grid, Layout, Point, Section, Wall } from '../api';

export const CELL = 1;
export const EMPTY = '.';

export function newGrid(cols: number, rows: number): Grid {
  return { cell: CELL, cols, rows, cells: Array.from({ length: rows }, () => 'a'.repeat(cols)),
    rooms: [{ key: 'a', name: 'Máquinas', walled: false, preset: 'Máquinas' }], doors: [] };
}

// Casillas que cubre el arrastre: el bloque entre la casilla inicial y la final.
export function dragCells(g: Grid, [c0, r0]: Point, [c1, r1]: Point) {
  const out: Point[] = [];
  for (let r = Math.min(r0, r1); r <= Math.max(r0, r1); r += 1) for (let c = Math.min(c0, c1); c <= Math.max(c0, c1); c += 1) out.push([c, r]);
  return out.filter(([c, r]) => c >= 0 && r >= 0 && c < g.cols && r < g.rows);
}

// Cada sala cerrada sin puerta recibe una en el medio de la pared que comparte con el resto del gimnasio.
export function autoDoors(g: Grid, outside: Set<string>) {
  for (const room of g.rooms.filter((r) => r.walled !== false)) {
    for (const cells of components(g, (c, r) => cellAt(g, c, r) === room.key)) {
      const own = new Set(cells.map(([c, r]) => `${c},${r}`));
      const edges: string[] = [];
      for (const [c, r] of cells) {
        for (const [n, key] of [[[c - 1, r], `v,${c},${r}`], [[c + 1, r], `v,${c + 1},${r}`], [[c, r - 1], `h,${c},${r}`], [[c, r + 1], `h,${c},${r + 1}`]] as [Point, string][]) {
          if (own.has(`${n[0]},${n[1]}`) || cellAt(g, ...n) === EMPTY || outside.has(`${n[0]},${n[1]}`)) continue;
          if (wallBetween(g, outside, [c, r], n)) edges.push(key);
        }
      }
      if (!edges.length || edges.some((key) => g.doors.includes(key))) continue;
      edges.sort();
      g.doors.push(edges[Math.floor(edges.length / 2)]);
    }
  }
}

export const cellAt = (g: Grid, c: number, r: number) => (c < 0 || r < 0 || c >= g.cols || r >= g.rows ? EMPTY : g.cells[r][c]);
export function setCell(g: Grid, c: number, r: number, key: string) {
  if (c < 0 || r < 0 || c >= g.cols || r >= g.rows || g.cells[r][c] === key) return;
  g.cells[r] = g.cells[r].slice(0, c) + key + g.cells[r].slice(c + 1);
}
export const roomOf = (g: Grid, key: string) => g.rooms.find((room) => room.key === key);

// Casillas alcanzables desde afuera sin pasar por las que cumplen `blocked` (cuadrícula con un borde extra).
export function outsideOf(g: Grid, blocked: (c: number, r: number) => boolean) {
  const seen = new Set(['-1,-1']);
  const queue: Point[] = [[-1, -1]];
  while (queue.length) {
    const [c, r] = queue.pop()!;
    for (const [dc, dr] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      const n: Point = [c + dc, r + dr];
      const key = `${n[0]},${n[1]}`;
      if (n[0] < -1 || n[1] < -1 || n[0] > g.cols || n[1] > g.rows || seen.has(key) || blocked(...n)) continue;
      seen.add(key);
      queue.push(n);
    }
  }
  return seen;
}

export function components(g: Grid, test: (c: number, r: number) => boolean) {
  const seen = new Set();
  const result = [];
  for (let r = 0; r < g.rows; r += 1) {
    for (let c = 0; c < g.cols; c += 1) {
      if (!test(c, r) || seen.has(`${c},${r}`)) continue;
      const cells: Point[] = [];
      const queue: Point[] = [[c, r]];
      seen.add(`${c},${r}`);
      while (queue.length) {
        const [x, z] = queue.pop()!;
        cells.push([x, z]);
        for (const [dx, dz] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
          const key = `${x + dx},${z + dz}`;
          if (x + dx < 0 || z + dz < 0 || x + dx >= g.cols || z + dz >= g.rows || seen.has(key) || !test(x + dx, z + dz)) continue;
          seen.add(key);
          queue.push([x + dx, z + dz]);
        }
      }
      result.push(cells);
    }
  }
  return result;
}

// Contorno de un grupo de casillas sin huecos, en metros; null si se toca a sí mismo por una esquina.
function trace(inside: Set<string>): Point[] | null {
  const next = new Map<string, Point>();
  let pinch = false;
  const add = (a: Point, b: Point) => {
    const key = `${a[0]},${a[1]}`;
    if (next.has(key)) pinch = true;
    next.set(key, b);
  };
  for (const key of inside) {
    const [c, r] = key.split(',').map(Number);
    const has = (x: number, z: number) => inside.has(`${x},${z}`);
    if (!has(c, r - 1)) add([c, r], [c + 1, r]);
    if (!has(c + 1, r)) add([c + 1, r], [c + 1, r + 1]);
    if (!has(c, r + 1)) add([c + 1, r + 1], [c, r + 1]);
    if (!has(c - 1, r)) add([c, r + 1], [c, r]);
  }
  if (pinch || !next.size) return null;
  const start = next.keys().next().value!;
  const points: Point[] = [];
  let key = start;
  do {
    const [x, z] = key.split(',').map(Number);
    points.push([x, z]);
    const b = next.get(key)!;
    key = `${b[0]},${b[1]}`;
  } while (key !== start && points.length <= next.size);
  if (points.length !== next.size) return null; // más de un borde: partes separadas
  // Sin puntos intermedios en línea recta.
  const simple = points.filter((p, i) => {
    const a = points[(i - 1 + points.length) % points.length];
    const b = points[(i + 1) % points.length];
    return (b[0] - a[0]) * (p[1] - a[1]) !== (b[1] - a[1]) * (p[0] - a[0]);
  });
  return simple.map(([x, z]) => [x * CELL, z * CELL]);
}

// ¿Hay pared en el borde entre dos casillas? Afuera del gimnasio ya lo cierra el contorno.
export function wallBetween(g: Grid, outside: Set<string>, a: Point, b: Point) {
  if (outside.has(`${a[0]},${a[1]}`) || outside.has(`${b[0]},${b[1]}`)) return false;
  const ka = cellAt(g, ...a);
  const kb = cellAt(g, ...b);
  if (ka === kb) return false;
  if (ka === EMPTY || kb === EMPTY) return true; // hueco sin pintar adentro: se rodea
  return roomOf(g, ka)?.walled !== false || roomOf(g, kb)?.walled !== false;
}
export const edgeCells = (key: string): [Point, Point] => {
  const [dir, x, z] = key.split(',');
  const [i, j] = [Number(x), Number(z)];
  return dir === 'v' ? [[i - 1, j], [i, j]] : [[i, j - 1], [i, j]];
};

// Plano de casillas → { outline, sections, walls } para layout.py, o { problem } si todavía no se puede usar.
export function deriveLayout(g: Grid): { layout?: Layout; problem?: string } {
  const outside = outsideOf(g, (c, r) => cellAt(g, c, r) !== EMPTY);
  const solid = (c: number, r: number) => !outside.has(`${c},${r}`);
  const parts = components(g, solid);
  if (!parts.length) return { problem: 'Pintá al menos una sala.' };
  if (parts.length > 1) return { problem: 'Hay partes del gimnasio separadas entre sí: pintá casillas para unirlas.' };
  const outline = trace(new Set(parts[0].map(([c, r]) => `${c},${r}`)));
  if (!outline) return { problem: 'Dos partes del gimnasio se tocan solo por una esquina: pintá una casilla más para unirlas.' };
  const sections: Section[] = [];
  for (const room of g.rooms) {
    components(g, (c, r) => cellAt(g, c, r) === room.key).forEach((cells, n) => {
      // Sala que rodea a otra: su sección es el borde de afuera; la de adentro es más chica y gana en section_of.
      const own = new Set(cells.map(([c, r]) => `${c},${r}`));
      const around = outsideOf(g, (c, r) => own.has(`${c},${r}`));
      const filled = new Set<string>();
      for (let r = 0; r < g.rows; r += 1) for (let c = 0; c < g.cols; c += 1) if (!around.has(`${c},${r}`)) filled.add(`${c},${r}`);
      const polygon = trace(filled);
      if (!polygon) throw new Error(`La sala «${room.name}» se toca a sí misma solo por una esquina: pintá una casilla más.`);
      sections.push({ id: `seccion-${room.key}-${n + 1}`, name: room.name, outline: polygon, walled: false, doors: [], room: room.key });
    });
  }
  // Paredes: bordes entre salas distintas, unidos en tramos rectos; las puertas son huecos dentro del tramo.
  const doors = new Set(g.doors);
  const walls: Wall[] = [];
  const run = (dir: 'v' | 'h', line: number, length: number, cellsOf: (i: number) => [Point, Point], at: (i: number) => Point) => {
    let start: number | null = null;
    let gaps: number[] = [];
    const flush = (end: number) => {
      if (start === null) return;
      const from = start;
      const merged: Point[] = [];
      for (const i of gaps) {
        const last = merged[merged.length - 1];
        if (last && last[1] === i) last[1] = i + 1; else merged.push([i, i + 1]);
      }
      walls.push({ id: `pared-${walls.length + 1}`, from: at(start), to: at(end),
        doors: merged.map(([a, b]) => ({ offset: ((a + b) / 2 - from) * CELL, width: (b - a) * CELL })) });
      start = null;
      gaps = [];
    };
    for (let i = 0; i < length; i += 1) {
      const key = `${dir},${dir === 'v' ? line : i},${dir === 'v' ? i : line}`;
      if (wallBetween(g, outside, ...cellsOf(i))) {
        if (start === null) start = i;
        if (doors.has(key)) gaps.push(i);
      } else flush(i);
    }
    flush(length);
  };
  for (let x = 1; x < g.cols; x += 1) run('v', x, g.rows, (i) => [[x - 1, i], [x, i]], (i) => [x * CELL, i * CELL]);
  for (let z = 1; z < g.rows; z += 1) run('h', z, g.cols, (i) => [[i, z - 1], [i, z]], (i) => [i * CELL, z * CELL]);
  return { layout: { outline, sections, walls } };
}
