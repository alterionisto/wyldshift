import React from 'react';
import { useMap } from 'react-leaflet';
import L from 'leaflet';
import chroma from 'chroma-js';
import './Map.css';

// Fix Leaflet default icon issue
delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: require('leaflet/dist/images/marker-icon-2x.png'),
  iconUrl: require('leaflet/dist/images/marker-icon.png'),
  shadowUrl: require('leaflet/dist/images/marker-shadow.png'),
});

const MapContent = ({ observations, loading }) => {
  const map = useMap();
  const markersRef = React.useRef([]);

  React.useEffect(() => {
    // Clear existing markers
    markersRef.current.forEach((marker) => map.removeLayer(marker));
    markersRef.current = [];

    if (!observations || observations.length === 0) {
      return;
    }

    const colorScale = chroma.scale(['#0066cc', '#ff3333']).mode('lab');

    observations.forEach((obs) => {
      const [lat, lon] = obs.coords;
      const recency = obs.recency;
      const color = colorScale(recency).hex();

      const circleMarker = L.circleMarker([lat, lon], {
        radius: 6,
        fillColor: color,
        color: '#fff',
        weight: 1,
        opacity: 1,
        fillOpacity: 0.7,
      });

      circleMarker.bindPopup(
        `<div style="font-size: 12px;">Recency: ${(recency * 100).toFixed(1)}%</div>`
      );

      circleMarker.on('mouseover', () => {
        circleMarker.setStyle({
          radius: 8,
          weight: 2,
          fillOpacity: 0.9,
        });
      });

      circleMarker.on('mouseout', () => {
        circleMarker.setStyle({
          radius: 6,
          weight: 1,
          fillOpacity: 0.7,
        });
      });

      circleMarker.addTo(map);
      markersRef.current.push(circleMarker);
    });
  }, [observations, map]);

  return null;
};

const Map = ({ observations, loading }) => {
  return (
    <>
      <MapContent observations={observations} loading={loading} />
      {loading && <div className="map-loading">Loading observations...</div>}
    </>
  );
};

export default Map;

