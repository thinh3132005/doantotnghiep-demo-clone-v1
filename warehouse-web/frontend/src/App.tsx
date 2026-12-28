import { useEffect } from 'react'
import InternalApp from './InternalApp'
import './styles.css'
import './warehouse.css'

function App() {
  useEffect(() => {
    if (!/^\/(admin|warehouse|sales)(\/|$)/.test(window.location.pathname)) {
      window.history.replaceState({}, '', '/admin')
    }
  }, [])

  return <InternalApp />
}

export default App
