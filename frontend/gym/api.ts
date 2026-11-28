export type Point = [number, number];
export type Position = [number, number, number];
export type Door = { offset: number; width: number };
export type Wall = { id: string; from: Point; to: Point; doors?: Door[] };
export type Section = {
  id: string; name: string; outline: Point[]; walled?: boolean; room?: string;
  doors?: (Door & { edge: number })[];
};
export type Room = { key: string; name: string; walled?: boolean; preset?: string };
export type Grid = { cell: number; cols: number; rows: number; cells: string[]; rooms: Room[]; doors: string[] };
export type Layout = { outline: Point[]; sections?: Section[]; walls?: Wall[]; grid?: Grid };
export type Station = {
  id: string;
  name: string;
  model?: string;
  zone?: string | null;
  type?: string | null;
  accessories?: string[];
  notes?: string;
  busy?: number | null;
  position?: Position | null;
  rotation_deg?: number;
  size?: Position;
  exercise_template_ids: string[];
};

export type Inventory = {
  format: number;
  gyms: {
    id: string;
    name: string;
    zones: string[];
    stations: Station[];
    nearby: [string, string][];
    settings?: { floor?: Point; near_meters?: number; vertical_weight?: number };
    layout?: Layout;
  }[];
};

export type CatalogEntry = {
  id: string;
  title: string | null;
  model: string;
  equipment: string | null;
  primary_muscle_group: string | null;
  thumbnail_url: string | null;
  is_custom: boolean | null;
};

export type MachineModel = { id: string; name: string; category: string; size: Position };

export type EditorState = {
  inventory: Inventory;
  source: 'nuevo' | 'archivo';
  catalog: CatalogEntry[];
  models: MachineModel[];
  categories: string[];
  routines: { id: string; title: string; exercise_template_ids: string[] }[];
};

export type RouteStep = {
  station_id: string;
  station: string;
  title: string | null;
  exercise_template_id: string;
  block: number;
  busy: number | null;
  leg_m: number;
  path?: Point[];
};

export type Route = { steps: RouteStep[]; walk_m: number; moved: number; score: number };
export type RouteStation = {
  id: string; name: string; model: string; position: Position | null;
  rotation_deg: number; size: Position; busy: number | null;
};
export type SeparatedPair = { a: string; b: string; straight_m: number; walking_m: number | null };

export type PathState = {
  format: number;
  busy_labels: Record<number, string>;
  gyms: {
    id: string;
    name: string;
    floor: Point;
    outline: Point[] | null;
    walls: { id: string | null; pieces: [Point, Point][]; doors: Door[] }[];
    stations: RouteStation[];
    busy_unknown: string[];
    separated: SeparatedPair[];
    graph: {
      names: Record<string, string>;
      placed: string[];
      unplaced: string[];
      outside: string[];
      walking: boolean;
      near_meters: number;
      clusters: string[][];
      edges: { a: string; b: string; meters: number; path?: Point[] }[];
    };
    routines: {
      routine_id: string; title: string; current: Route | null; proposal: Route | null;
      note: string | null; missing: (string | null)[]; fixed_order: boolean;
    }[];
  }[];
};

export function createGymApi(signal: AbortSignal) {
  const token = new URLSearchParams(location.hash.slice(1)).get('token') ?? '';

  function request(path: '/api/state'): Promise<EditorState>;
  function request(path: '/api/path'): Promise<PathState>;
  function request(path: '/api/save', body: { inventory: Inventory }): Promise<{ saved_at: string }>;
  async function request(path: string, body?: { inventory: Inventory }) {
    const headers = new Headers({ 'X-Editor-Token': token });
    if (body) headers.set('Content-Type', 'application/json');
    const response = await fetch(path, {
      method: body ? 'POST' : 'GET',
      headers,
      body: body ? JSON.stringify(body) : undefined,
      signal,
    });
    const data = await response.json().catch(() => null);
    if (!response.ok || data === null) {
      throw Object.assign(new Error(data?.error ?? `Respuesta inválida (${response.status}).`),
        { status: response.status });
    }
    return data;
  }
  return request;
}
