import React from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.jsx'
import './styles.css'

// maplibre-gl's stylesheet used to be imported here, which pulled ~63 kB of map CSS into
// the render-blocking bundle for every visitor. It now ships inside the map chunk
// (src/viz/map.jsx) and loads only when a map is actually drawn.

createRoot(document.getElementById('root')).render(<App />)
