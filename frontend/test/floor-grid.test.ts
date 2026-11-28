import assert from 'node:assert/strict';
import test from 'node:test';
import { autoDoors, cellAt, deriveLayout, EMPTY, newGrid, outsideOf, setCell } from '../gym/space/floor-grid.ts';

test('an erased interior cell becomes walls without changing the outer outline', () => {
  const grid = newGrid(5, 5);
  setCell(grid, 2, 2, EMPTY);
  const { layout } = deriveLayout(grid);
  assert.deepEqual(layout?.outline, [[0, 0], [5, 0], [5, 5], [0, 5]]);
  assert.deepEqual(layout?.walls?.map(wall => [wall.from, wall.to]), [
    [[2, 2], [2, 3]], [[3, 2], [3, 3]], [[2, 2], [3, 2]], [[2, 3], [3, 3]],
  ]);
});

test('a walled reception gets a doorway that survives recomputation', () => {
  const grid = newGrid(5, 5);
  grid.rooms.push({ key: 'b', name: 'Recepción', walled: true });
  for (let r = 1; r <= 2; r++) for (let c = 1; c <= 2; c++) setCell(grid, c, r, 'b');
  const outside = outsideOf(grid, (c, r) => cellAt(grid, c, r) !== EMPTY);
  autoDoors(grid, outside);
  autoDoors(grid, outside);
  const { layout } = deriveLayout(grid);
  assert.equal(grid.doors.length, 1);
  assert.equal(layout?.sections?.length, 2);
  assert.deepEqual(layout?.walls?.flatMap(wall => wall.doors ?? []).map(door => door.width), [1]);
});
