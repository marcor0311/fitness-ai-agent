-- Gráfica interactiva de frecuencia cardíaca de cada entrenamiento, servida en /hr/{token}.
-- El token es aleatorio (256 bits) y es la única llave de lectura: quien tiene el enlace ve la página.
CREATE TABLE charts (
  token TEXT PRIMARY KEY,
  workout_id TEXT NOT NULL UNIQUE,
  html TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
);
