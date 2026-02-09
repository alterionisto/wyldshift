# Wyldshift Frontend

React.js single-page application for visualizing iNaturalist observations with temporal distribution on a map.

## Features

- Interactive Leaflet map showing Ukraine with observation points
- Taxon (species) dropdown menu to filter observations
- Color-coded circle markers indicating temporal recency (blue = older, red = recent)
- Interactive legend showing date range and recency scale
- Real-time API integration with FastAPI backend

## Setup

### Prerequisites

- Node.js 16+ and npm
- API backend running (see parent README)

### Installation

1. Copy `.env.example` to `.env.local`:
   ```bash
   cp .env.example .env.local
   ```

2. If API is not on localhost:8000, update `.env.local`:
   ```
   REACT_APP_API_URL=https://your-api-domain.com
   ```

3. Install dependencies:
   ```bash
   npm install
   ```

### Local Development

Start the development server:
```bash
npm start
```

Open http://localhost:3000 in your browser.

### Build for Production

Build optimized bundle:
```bash
npm run build
```

Output will be in the `build/` directory.

### Deployment

Built bundle can be deployed to S3 + CloudFront via Terraform:

1. Build the app: `npm run build`
2. Upload to S3: The Terraform pipeline handles this
3. CloudFront automatically caches and serves the build

## Architecture

- **Map.js**: Google Maps integration and marker rendering
- **TaxonDropdown.js**: Species selector dropdown
- **Legend.js**: Temporal recency color scale legend
- **api.js**: API client for backend communication
- **App.js**: Main app component orchestrating state and data flow
