import React from 'react'
import ReactDOM from 'react-dom/client'
import './index.css'
import App from './App'
// Removed unused BrowserRouter import to fix TS6133

// Bootstrap React application and render root component
ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
)