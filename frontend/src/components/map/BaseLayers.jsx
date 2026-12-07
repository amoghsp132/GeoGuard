import React, { useRef, useState } from 'react';
import { TileLayer } from 'react-leaflet';
import { BASEMAPS, FALLBACK_ORDER } from './basemaps';

/**
 * Tile layers for the map canvas. Put className `gg-map-${mode}` on the MapContainer.
 * If a provider fails (blocked network, outage), the next basemap in
 * FALLBACK_ORDER is used automatically so the map is never left blank.
 */
export default function BaseLayers({ mode = 'satellite' }) {
  const [failed, setFailed] = useState([]);
  const stats = useRef({ errors: 0, loads: 0 });

  const order = [mode, ...FALLBACK_ORDER.filter(m => m !== mode)];
  const active = order.find(m => !failed.includes(m)) || 'streets';
  const base = BASEMAPS[active];

  const handlers = {
    tileload: () => { stats.current.loads += 1; },
    tileerror: () => {
      stats.current.errors += 1;
      if (stats.current.errors >= 6 && stats.current.loads === 0 && active !== 'streets') {
        stats.current = { errors: 0, loads: 0 };
        setFailed(prev => [...prev, active]);
      }
    },
  };

  return (
    <>
      <TileLayer key={`base-${active}`} url={base.url} attribution={base.attribution}
        maxZoom={base.maxZoom} className={`gg-base-tiles gg-tiles-${active}`} eventHandlers={handlers} />
      {active === 'satellite' && base.roads && (
        <TileLayer key="roads" url={base.roads} maxZoom={base.maxZoom} className="gg-road-tiles" />
      )}
    </>
  );
}
