import type { MachineModel } from '../api';

export type MachineCard = {
  model: MachineModel;
  preview?: string;
  exerciseCount: number;
  inRoutine: boolean;
  placed: number;
  match: string;
  add: () => void;
};
export type CatalogView = {
  categories: { name: string; machines: MachineCard[] }[];
  pending: { modelId: string; name: string; preview?: string; exercises: string; place: () => void }[];
};

export function PendingMachines({ machines }: { machines: CatalogView['pending'] }) {
  if (!machines.length) return null;
  return <>
    <h2>Sin ubicar de tus rutinas</h2>
    <p className="muted small">Estaciones del inventario. Al ubicarlas se unen las que usan la misma máquina.</p>
    {machines.map(machine => (
      <button className="machine" type="button" key={machine.modelId} onClick={machine.place}>
        {machine.preview ? <img src={machine.preview} alt="" /> : null}
        <div><div className="name">{machine.name}</div><div className="match">{machine.exercises}</div></div>
      </button>
    ))}
  </>;
}

export function MachineCatalog({ categories }: { categories: CatalogView['categories'] }) {
  if (!categories.length) return <p className="muted">Ninguna máquina coincide con la búsqueda.</p>;
  return categories.map(({ name, machines }) => (
    <details className="category" open key={name}>
      <summary>{name} ({machines.length})</summary>
      {machines.map(({ model, preview, exerciseCount, inRoutine, placed, match, add }) => (
        <button className="machine" type="button" title={`Agregar ${model.name} al plano`} key={model.id} onClick={add}>
          {preview ? <img src={preview} alt="" /> : null}
          <div>
            <div className="name">{model.name}</div>
            <div className="meta">
              {exerciseCount} {exerciseCount === 1 ? 'ejercicio' : 'ejercicios'} de Hevy
              {inRoutine ? <span className={placed ? 'tag mine' : 'tag missing'}>
                {placed ? 'en tus rutinas' : 'falta ubicar'}
              </span> : null}
              {placed ? <span className="tag">×{placed}</span> : null}
            </div>
            {match ? <div className="match">{match}</div> : null}
          </div>
        </button>
      ))}
    </details>
  ));
}
