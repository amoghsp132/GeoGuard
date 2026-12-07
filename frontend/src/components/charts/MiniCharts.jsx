import React, { useMemo, useRef, useState } from 'react';

function hourLabel(iso) {
  try {
    return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  } catch {
    return '';
  }
}

/**
 * Small single-series bar chart (no axes) for stat tiles.
 * 2px gaps, rounded data-ends anchored to the baseline, per-bar hover title.
 */
export function SparkBars({ values = [], labels = [], color = '#d4ee55', height = 34, unit = '' }) {
  const max = Math.max(1, ...values);
  const n = values.length || 1;
  const gap = 2;
  const width = 120;
  const barW = Math.max(2, (width - gap * (n - 1)) / n);
  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="w-full" style={{ height }} role="img"
      aria-label={`Hourly values, max ${max}${unit}`}>
      {values.map((v, i) => {
        const h = v === 0 ? 2 : Math.max(3, (v / max) * (height - 2));
        return (
          <rect key={i} x={i * (barW + gap)} y={height - h} width={barW} height={h} rx={1.5}
            fill={v === 0 ? 'rgba(235,236,238,0.12)' : color}>
            <title>{`${labels[i] ? hourLabel(labels[i]) + ': ' : ''}${v}${unit}`}</title>
          </rect>
        );
      })}
    </svg>
  );
}

/** Single-series line/area chart with crosshair + tooltip on hover. */
export function LineChart({ values = [], labels = [], height = 120, color = '#d4ee55', valueLabel = 'value' }) {
  const ref = useRef(null);
  const [hover, setHover] = useState(null);
  const width = 300;
  const pad = { top: 10, right: 6, bottom: 18, left: 24 };
  const max = Math.max(1, ...values);
  const niceMax = useMemo(() => {
    const step = Math.pow(10, Math.floor(Math.log10(max)));
    return Math.ceil(max / step) * step;
  }, [max]);
  const innerW = width - pad.left - pad.right;
  const innerH = height - pad.top - pad.bottom;
  const x = (i) => pad.left + (values.length <= 1 ? 0 : (i / (values.length - 1)) * innerW);
  const y = (v) => pad.top + innerH - (v / niceMax) * innerH;
  const points = values.map((v, i) => `${x(i)},${y(v)}`).join(' ');
  const areaPath = values.length
    ? `M${x(0)},${pad.top + innerH} L${values.map((v, i) => `${x(i)},${y(v)}`).join(' L')} L${x(values.length - 1)},${pad.top + innerH} Z`
    : '';

  const onMove = (e) => {
    const rect = ref.current?.getBoundingClientRect();
    if (!rect || !values.length) return;
    const px = ((e.clientX - rect.left) / rect.width) * width;
    const i = Math.round(((px - pad.left) / innerW) * (values.length - 1));
    setHover(Math.min(values.length - 1, Math.max(0, i)));
  };

  return (
    <div className="relative">
      <svg ref={ref} viewBox={`0 0 ${width} ${height}`} className="w-full" style={{ height }}
        onMouseMove={onMove} onMouseLeave={() => setHover(null)} role="img"
        aria-label={`${valueLabel} per hour over the last ${values.length} hours, peak ${max}`}>
        <defs>
          <linearGradient id="gg-area" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity="0.22" />
            <stop offset="100%" stopColor={color} stopOpacity="0" />
          </linearGradient>
        </defs>
        {[0, 0.5, 1].map((t) => (
          <g key={t}>
            <line x1={pad.left} x2={width - pad.right} y1={pad.top + innerH * (1 - t)} y2={pad.top + innerH * (1 - t)}
              stroke="rgba(235,236,238,0.07)" strokeWidth="1" />
            <text x={pad.left - 5} y={pad.top + innerH * (1 - t) + 3} textAnchor="end" fontSize="8"
              fill="#7d7e79">{Math.round(niceMax * t)}</text>
          </g>
        ))}
        {labels.map((l, i) => (i % 6 === 0 || i === labels.length - 1) && (
          <text key={i} x={x(i)} y={height - 4} textAnchor={i === 0 ? 'start' : i === labels.length - 1 ? 'end' : 'middle'}
            fontSize="8" fill="#7d7e79">{i === labels.length - 1 ? 'now' : hourLabel(l)}</text>
        ))}
        {areaPath && <path d={areaPath} fill="url(#gg-area)" />}
        {values.length > 1 && (
          <polyline points={points} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
        )}
        {hover !== null && (
          <g>
            <line x1={x(hover)} x2={x(hover)} y1={pad.top} y2={pad.top + innerH} stroke="rgba(212,238,85,0.45)" strokeWidth="1" />
            <circle cx={x(hover)} cy={y(values[hover])} r="4" fill={color} stroke="#0c0d0d" strokeWidth="2" />
          </g>
        )}
      </svg>
      {hover !== null && (
        <div className="pointer-events-none absolute top-0 rounded-lg border border-white/10 bg-black/90 px-2 py-1 text-[10px] text-neutral-200 shadow-lg"
          style={{ left: `${Math.min(78, Math.max(0, (x(hover) / width) * 100 - 10))}%` }}>
          <span className="text-neutral-400">{hourLabel(labels[hover])}</span>{' '}
          <span className="font-semibold text-white tabular">{values[hover]}</span> {valueLabel}
        </div>
      )}
    </div>
  );
}
