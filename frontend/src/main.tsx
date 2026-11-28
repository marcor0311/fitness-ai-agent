import React from 'react';
import { createRoot } from 'react-dom/client';
import { WorkoutReport } from './WorkoutReport';
import type { Report } from './model';
import fixture from './fixture.json';
// Local preview only. Never ship fixture or preview entry point in production.
createRoot(document.getElementById('root')!).render(<WorkoutReport report={fixture as Report}/>);
