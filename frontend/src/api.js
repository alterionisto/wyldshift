import axios from 'axios';

let API_URL = process.env.REACT_APP_API_URL;

// If not set via env vars, try to load from runtime config
if (!API_URL) {
  try {
    const config = window.__WYLDSHIFT_CONFIG__;
    if (config && config.apiUrl) {
      API_URL = config.apiUrl;
    }
  } catch (e) {
    // Silently ignore if config doesn't exist
  }
}

// Final fallback to localhost
if (!API_URL) {
  API_URL = 'http://localhost:8000';
}

const api = axios.create({
  baseURL: API_URL,
  timeout: 10000,
});

export const getTaxons = async () => {
  const response = await api.get('/taxons');
  return response.data;
};

export const getReducedObservations = async (taxonId) => {
  const response = await api.get('/reduced_observations', {
    params: { taxon_id: taxonId },
  });
  return response.data;
};

export default api;
