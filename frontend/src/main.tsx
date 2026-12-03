import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import './index.css'

if (window.location.pathname === '/' && !new URLSearchParams(window.location.search).has('workspace')) {
  window.location.replace('/demo/selection.html' + window.location.hash)
} else {
  ReactDOM.createRoot(document.getElementById('root')!).render(
    <React.StrictMode>
      <App />
    </React.StrictMode>,
  )
}
