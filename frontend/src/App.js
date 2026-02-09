import React, { useEffect, useState } from 'react';
import { MapContainer, TileLayer } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import Map from './Map';
import TaxonDropdown from './TaxonDropdown';
import Legend from './Legend';
import { getTaxons, getReducedObservations } from './api';
import './App.css';

const App = () => {
  const [taxons, setTaxons] = useState([]);
  const [selectedTaxonId, setSelectedTaxonId] = useState(null);
  const [observations, setObservations] = useState([]);
  const [firstObservedAt, setFirstObservedAt] = useState(null);
  const [lastObservedAt, setLastObservedAt] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  // Load taxons on mount
  useEffect(() => {
    const loadTaxons = async () => {
      try {
        setLoading(true);
        const data = await getTaxons();
        setTaxons(data);
      } catch (err) {
        setError(`Failed to load species: ${err.message}`);
        console.error(err);
      } finally {
        setLoading(false);
      }
    };

    loadTaxons();
  }, []);

  // Load observations when taxon is selected
  useEffect(() => {
    if (!selectedTaxonId) {
      setObservations([]);
      setFirstObservedAt(null);
      setLastObservedAt(null);
      return;
    }

    const loadObservations = async () => {
      try {
        setLoading(true);
        setError(null);
        const data = await getReducedObservations(selectedTaxonId);
        setObservations(data.reduced_observations || []);
        setFirstObservedAt(data.first_observed_at);
        setLastObservedAt(data.last_observed_at);
      } catch (err) {
        setError(`Failed to load observations: ${err.message}`);
        console.error(err);
        setObservations([]);
      } finally {
        setLoading(false);
      }
    };

    loadObservations();
  }, [selectedTaxonId]);

  return (
    <div className="app">
      <MapContainer
        center={[48.5, 30.2]}
        zoom={6}
        className="map-container"
      >
        <TileLayer
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        />
        <Map observations={observations} loading={loading} />
      </MapContainer>
      <TaxonDropdown
        taxons={taxons}
        selectedTaxonId={selectedTaxonId}
        onSelect={setSelectedTaxonId}
        loading={loading}
      />
      <Legend
        firstObservedAt={firstObservedAt}
        lastObservedAt={lastObservedAt}
        loading={!selectedTaxonId || loading}
      />
      {error && <div className="error-banner">{error}</div>}
    </div>
  );
};

export default App;
