import React, { useEffect, useRef, useState } from 'react';
import { WorkoutReport } from '../src/WorkoutReport';
import type { Report } from '../src/model';
import './shell.css';

type Theme = 'dark' | 'light';
const themeKey = 'lift-intelligence:theme:v1';

function savedTheme(): Theme {
  try {
    return localStorage.getItem(themeKey) === 'light' ? 'light' : 'dark';
  } catch {
    return 'dark';
  }
}

const initialTheme = savedTheme();
document.documentElement.dataset.theme = initialTheme;

export function ThemedReport({ report, chartUrl, chartHtml }: {
  report: Report; chartUrl?: string; chartHtml?: string;
}) {
  const [theme, setTheme] = useState(initialTheme);
  const [chartLayout, setChartLayout] = useState<{top: number; height: number} | null>(null);
  const chart = useRef<HTMLIFrameElement>(null);

  useEffect(() => {
    function positionSummary(event: MessageEvent) {
      const frame = chart.current;
      if (!frame || event.source !== frame.contentWindow || event.origin !== 'null') return;
      const { type, top, height } = event.data ?? {};
      if (type === 'lift-intelligence:summary-position' && typeof top === 'number' &&
          typeof height === 'number' && top >= 0 && height > top && height <= 1600) {
        setChartLayout(current => current?.top === top && current.height === height ? current : {top, height});
      }
    }
    window.addEventListener('message', positionSummary);
    return () => window.removeEventListener('message', positionSummary);
  }, []);

  function syncChart(next: Theme) {
    // The sandbox gives the iframe an opaque origin. The message contains only a color preference.
    chart.current?.contentWindow?.postMessage({ type: 'lift-intelligence:theme', theme: next }, '*');
  }

  function toggleTheme() {
    const next = theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    setTheme(next);
    syncChart(next);
    try {
      localStorage.setItem(themeKey, next);
    } catch {
      // The current page can still change theme when storage is unavailable.
    }
  }

  return <WorkoutReport report={report} originalHeartRateChart={
    report.cardio?.originalChartAvailable
      ? <div className="report-chart-frame">
          <iframe ref={chart} className="report-original-chart" title="Interactive workout heart rate"
            src={chartUrl} srcDoc={chartHtml} sandbox="allow-scripts" style={{height: chartLayout?.height}}
            referrerPolicy="no-referrer" onLoad={() => syncChart(theme)}/>
          {chartLayout ? <h3 className="li-eyebrow li-session-title" style={{top: chartLayout.top}}>Heart rate summary</h3> : null}
        </div>
      : null
  } headerAction={
    <button className="report-theme-toggle" type="button" onClick={toggleTheme}
      aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
      title={theme === 'dark' ? 'Light mode' : 'Dark mode'}>
      <svg viewBox="0 0 24 24" width={24} height={24} fill="none" stroke="currentColor" strokeWidth={1.8}
        strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        {theme === 'dark'
          ? <><circle cx={12} cy={12} r={4.2}/><path d="M12 2v2.4M12 19.6V22M2 12h2.4M19.6 12H22M4.93 4.93l1.7 1.7M17.37 17.37l1.7 1.7M4.93 19.07l1.7-1.7M17.37 6.63l1.7-1.7"/></>
          : <path d="M20.8 14.1A9 9 0 0 1 9.9 3.2 9 9 0 1 0 20.8 14.1Z"/>}
      </svg>
    </button>
  }/>;
}
