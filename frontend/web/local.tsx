import React from 'react';
import { createRoot } from 'react-dom/client';
import type { Report } from '../src/model';
import { ThemedReport } from './ThemedReport';

const { report, chartHtml }: { report: Report; chartHtml?: string } =
  JSON.parse(document.getElementById('report-data')!.textContent!);

createRoot(document.getElementById('root')!).render(<ThemedReport report={report} chartHtml={chartHtml}/>);
