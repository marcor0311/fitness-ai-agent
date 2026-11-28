import React from 'react';
import { createRoot } from 'react-dom/client';
import type { Report } from '../src/model';
import { ThemedReport } from './ThemedReport';

const root = createRoot(document.getElementById('root')!);
root.render(<p className="report-status" role="status">Opening workout report…</p>);

async function openReport() {
  if (location.pathname === '/report') {
    const token = location.hash.slice(1);
    history.replaceState(null, '', '/report');
    const session = await fetch('/report/session', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token }),
    });
    if (!session.ok) throw new Error('Invalid report link');
    const { path } = await session.json();
    location.replace(path);
    return;
  }

  const response = await fetch(location.pathname + '/data');
  if (!response.ok) throw new Error('Report unavailable');
  const report: Report = await response.json();
  root.render(<ThemedReport report={report} chartUrl={location.pathname + '/chart?appearance=report'}/>);
}

void openReport().catch(() => {
  root.render(<p className="report-status" role="alert">This workout report is unavailable. Open a valid report link to try again.</p>);
});
