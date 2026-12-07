import React, { useEffect, useState } from 'react';
import { AlertTriangle, ExternalLink } from 'lucide-react';
import { ALERT_PAGE_URL, createPublicAlertWebSocket, fetchPublicActiveBroadcasts, playAlertTone } from '../api';

const LEVEL_STYLE = {
  CRITICAL: 'bg-red-600 text-[#ffffff]',
  WARNING: 'bg-amber-400 text-black',
  INFO: 'bg-sky-400 text-black',
};

/** Public one-to-many alerts on the landing page (no account, no GPS). */
export default function LiveBroadcastBanner() {
  const [broadcasts, setBroadcasts] = useState([]);

  useEffect(() => {
    let socket = null;
    let stopped = false;
    let retry = 1000;
    let timer = null;

    const upsert = (b) => setBroadcasts(prev => [b, ...prev.filter(x => x.id !== b.id)]);
    const remove = (b) => setBroadcasts(prev => prev.filter(x => x.id !== b.id));

    const connect = () => {
      socket = createPublicAlertWebSocket(
        (msg) => {
          if (msg.type === 'SNAPSHOT') setBroadcasts(msg.broadcasts || []);
          else if (msg.type === 'BROADCAST') { upsert(msg.data); playAlertTone(msg.data.level === 'CRITICAL' ? 'violation' : 'warning'); }
          else if (msg.type === 'BROADCAST_ENDED') remove(msg.data);
        },
        () => { retry = 1000; },
        () => {},
        () => {
          if (stopped) return;
          timer = setTimeout(connect, retry);
          retry = Math.min(retry * 2, 15000);
        },
      );
    };

    fetchPublicActiveBroadcasts().then(data => setBroadcasts(data.broadcasts || [])).catch(() => {});
    connect();
    return () => {
      stopped = true;
      clearTimeout(timer);
      if (socket) socket.close();
    };
  }, []);

  // Expired alerts are removed by the server's BROADCAST_ENDED event.
  const live = broadcasts;
  if (!live.length) return null;

  return (
    <div className="w-full" role="alert" aria-live="assertive">
      {live.map(b => (
        <div key={b.id} className={`${LEVEL_STYLE[b.level] || LEVEL_STYLE.WARNING} px-4 py-3`}>
          <div className="max-w-7xl mx-auto flex flex-col sm:flex-row sm:items-center gap-2">
            <AlertTriangle className="w-5 h-5 shrink-0" />
            <div className="flex-1 min-w-0">
              <p className="text-sm font-black">{b.title}{b.zone_name ? ` · ${b.zone_name}` : ''}</p>
              <p className="text-xs opacity-90">{b.message}</p>
            </div>
            <a href={ALERT_PAGE_URL} className="text-xs font-bold underline underline-offset-2 inline-flex items-center gap-1 shrink-0">
              Live alert page <ExternalLink className="w-3 h-3" />
            </a>
          </div>
        </div>
      ))}
    </div>
  );
}
