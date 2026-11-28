import { MathUtils } from 'three';
import type { Point, Position, Section, Wall } from '../api';

export type PlanWall = Pick<Wall, 'from' | 'to' | 'doors'>;

export const rectOutline = ([w, d]: Point): Point[] => [[0, 0], [w, 0], [w, d], [0, d]];

export const dist = (a: Point, b: Point) => Math.hypot(a[0] - b[0], a[1] - b[1]);
function orient(a: Point, b: Point, c: Point) {
  const v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
  return Math.abs(v) < 1e-9 ? 0 : Math.sign(v);
}
function onSegment(a: Point, b: Point, c: Point) {
  return Math.min(a[0], b[0]) - 1e-9 <= c[0] && c[0] <= Math.max(a[0], b[0]) + 1e-9
    && Math.min(a[1], b[1]) - 1e-9 <= c[1] && c[1] <= Math.max(a[1], b[1]) + 1e-9;
}
export function segmentsCross(p1: Point, p2: Point, q1: Point, q2: Point) {
  const o1 = orient(p1, p2, q1); const o2 = orient(p1, p2, q2); const o3 = orient(q1, q2, p1); const o4 = orient(q1, q2, p2);
  if (o1 !== o2 && o3 !== o4) return true;
  return (o1 === 0 && onSegment(p1, p2, q1)) || (o2 === 0 && onSegment(p1, p2, q2))
    || (o3 === 0 && onSegment(q1, q2, p1)) || (o4 === 0 && onSegment(q1, q2, p2));
}
export function pointInPolygon([x, z]: Point, polygon: Point[]) {
  let inside = false;
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i, i += 1) {
    const [xi, zi] = polygon[i];
    const [xj, zj] = polygon[j];
    if ((zi > z) !== (zj > z) && x < ((xj - xi) * (z - zi)) / (zj - zi) + xi) inside = !inside;
  }
  return inside;
}
export const edgesOf = (polygon: Point[]) => polygon.map((p, i): [Point, Point] => [p, polygon[(i + 1) % polygon.length]]);
export function polygonArea(polygon: Point[]) {
  return Math.abs(edgesOf(polygon).reduce((sum, [a, b]) => sum + a[0] * b[1] - b[0] * a[1], 0)) / 2;
}
export const wallLength = (wall: PlanWall) => dist(wall.from, wall.to);
export function wallPieces(wall: PlanWall) {
  const length = wallLength(wall);
  const ux = (wall.to[0] - wall.from[0]) / length; const uz = (wall.to[1] - wall.from[1]) / length;
  const at = (t: number): Point => [wall.from[0] + ux * t, wall.from[1] + uz * t];
  const cuts = (wall.doors || []).map((d) => [d.offset - d.width / 2, d.offset + d.width / 2]).sort((a, b) => a[0] - b[0]);
  const pieces: [Point, Point][] = [];
  let cursor = 0;
  for (const [a, b] of [...cuts, [length, length]]) {
    if (a - cursor > 1e-9) pieces.push([at(cursor), at(a)]);
    cursor = Math.max(cursor, b);
  }
  return pieces;
}

export function sectionEdges(section: Section) {
  const polygon = section.outline;
  return polygon.map((a, i) => ({
    from: a, to: polygon[(i + 1) % polygon.length], section: section.id, edge: i,
    doors: (section.doors || []).filter((d) => d.edge === i),
  }));
}

export function centroid(polygon: Point[]): Point {
  let area = 0; let cx = 0; let cz = 0;
  for (const [a, b] of edgesOf(polygon)) {
    const cross = a[0] * b[1] - b[0] * a[1];
    area += cross; cx += (a[0] + b[0]) * cross; cz += (a[1] + b[1]) * cross;
  }
  if (Math.abs(area) < 1e-9) return polygon[0];
  return [cx / (3 * area), cz / (3 * area)];
}
export function footprintCorners(position: Position, rotation: number | undefined, size: Position): Point[] {
  const [w, , d] = size;
  const angle = MathUtils.degToRad(rotation || 0);
  const cos = Math.cos(angle); const sin = Math.sin(angle);
  return [[-w / 2, -d / 2], [w / 2, -d / 2], [w / 2, d / 2], [-w / 2, d / 2]]
    .map(([x, z]) => [position[0] + x * cos + z * sin, position[2] - x * sin + z * cos]);
}

export function gridInside(outline: Point[], axis: 0 | 1, value: number) {
  // Tramos de la recta x=value (axis 0) o z=value (axis 1) dentro del contorno.
  const other = 1 - axis;
  const hits = [];
  for (const [a, b] of edgesOf(outline)) {
    if ((a[axis] <= value) !== (b[axis] <= value)) {
      hits.push(a[other] + ((value - a[axis]) * (b[other] - a[other])) / (b[axis] - a[axis]));
    }
  }
  hits.sort((x, y) => x - y);
  const spans = [];
  for (let i = 0; i + 1 < hits.length; i += 2) spans.push([hits[i], hits[i + 1]]);
  return spans;
}
