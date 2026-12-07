// Basemaps. Override with VITE_* variables for a licensed provider in production
// (Esri World Imagery is free for development/non-commercial use with attribution).
export const BASEMAPS = {
  satellite: {
    url: import.meta.env.VITE_SATELLITE_TILES
      || 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    attribution: import.meta.env.VITE_SATELLITE_ATTRIBUTION
      || 'Imagery &copy; Esri, Maxar, Earthstar Geographics',
    roads: import.meta.env.VITE_ROAD_OVERLAY_TILES
      || 'https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Transportation/MapServer/tile/{z}/{y}/{x}',
    maxZoom: 19,
  },
  dark: {
    // Key kept for compatibility. Light street map for the enterprise theme (no API key needed).
    url: import.meta.env.VITE_DARK_TILES
      || 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}',
    attribution: import.meta.env.VITE_DARK_ATTRIBUTION
      || 'Tiles &copy; Esri &mdash; Esri, HERE, Garmin, &copy; OpenStreetMap contributors',
    maxZoom: 19,
  },
  streets: {
    url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    maxZoom: 19,
  },
};

export const FALLBACK_ORDER = ['satellite', 'dark', 'streets'];
