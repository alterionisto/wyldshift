import React from 'react';
import './TaxonDropdown.css';

const TaxonDropdown = ({ taxons, selectedTaxonId, onSelect, loading }) => {
  return (
    <div className="taxon-dropdown-container">
      <label htmlFor="taxon-select">Select Species:</label>
      <select
        id="taxon-select"
        value={selectedTaxonId || ''}
        onChange={(e) => onSelect(parseInt(e.target.value))}
        disabled={loading}
        className="taxon-dropdown"
      >
        <option value="">-- Choose a species --</option>
        {taxons.map((taxon) => (
          <option key={taxon.taxon_id} value={taxon.taxon_id}>
            {taxon.name}
          </option>
        ))}
      </select>
    </div>
  );
};

export default TaxonDropdown;
