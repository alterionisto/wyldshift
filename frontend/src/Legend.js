import React from 'react';
import chroma from 'chroma-js';
import './Legend.css';

const Legend = ({ firstObservedAt, lastObservedAt, loading }) => {
  if (loading) {
    return null;
  }

  if (!firstObservedAt || !lastObservedAt) {
    return null;
  }

  const colorScale = chroma.scale(['#0066cc', '#ff3333']).mode('lab');
  const colors = [0, 0.25, 0.5, 0.75, 1.0].map((v) => colorScale(v).hex());

  const formatDate = (dateString) => {
    const date = new Date(dateString);
    return date.toLocaleDateString('en-US', { year: 'numeric', month: 'short' });
  };

  return (
    <div className="legend-container">
      <div className="legend-header">Observation Timeline</div>
      <div className="legend-content">
        <div className="legend-dates">
          <div className="legend-date-label">
            {formatDate(firstObservedAt)}
          </div>
          <div className="legend-date-label">
            {formatDate(lastObservedAt)}
          </div>
        </div>
        <div className="legend-gradient">
          {colors.map((color, idx) => (
            <div
              key={idx}
              className="legend-color-box"
              style={{ backgroundColor: color }}
              title={`${Math.round(idx * 25)}% recency`}
            />
          ))}
        </div>
        <div className="legend-label-row">
          <span className="legend-label">Older</span>
          <span className="legend-label">Recent</span>
        </div>
      </div>
    </div>
  );
};

export default Legend;
