import { useEffect, useState } from 'react'
import Layout from './components/Layout'
import PurchasePlanner from './components/PurchasePlanner'
import Overview from './components/Overview'
import {
  SalesAndCustomers,
  InventoryPage,
  ForecastPage,
  AskSmartStock,
  DataUploadPage,
} from './components/SecondaryPages'

export default function App() {
  const [activePage, setActivePage] = useState('planner')
  const [darkMode, setDarkMode] = useState(() => {
    try {
      return localStorage.getItem('smartstock-theme') === 'dark'
    } catch {
      return false
    }
  })

  useEffect(() => {
    const root = document.documentElement
    if (darkMode) {
      root.classList.add('dark')
    } else {
      root.classList.remove('dark')
    }
    try {
      localStorage.setItem('smartstock-theme', darkMode ? 'dark' : 'light')
    } catch {
      // ignore storage restrictions
    }
  }, [darkMode])

  const renderPage = () => {
    switch (activePage) {
      case 'overview':
        return <Overview onNavigate={setActivePage} />
      case 'sales':
        return <SalesAndCustomers />
      case 'inventory':
        return <InventoryPage />
      case 'forecast':
        return <ForecastPage />
      case 'ask':
        return <AskSmartStock />
      case 'data':
        return <DataUploadPage />
      case 'planner':
      default:
        return <PurchasePlanner />
    }
  }

  return (
    <Layout
      activePage={activePage}
      onNavigate={setActivePage}
      darkMode={darkMode}
      onToggleDark={() => setDarkMode((d) => !d)}
    >
      {renderPage()}
    </Layout>
  )
}

