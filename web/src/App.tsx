import { Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/AppShell'
import { useAuth } from './lib/auth'
import { Login } from './pages/Login'
import { Overview } from './pages/Overview'
import { Portfolio } from './pages/Portfolio'
import { AssetDetail } from './pages/AssetDetail'
import { Trades } from './pages/Trades'
import { Physical } from './pages/Physical'
import { PhysicalDetail } from './pages/PhysicalDetail'
import { Accounts } from './pages/Accounts'
import { Buchungen } from './pages/Buchungen'
import { Budgets } from './pages/Budgets'
import { Alerts } from './pages/Alerts'
import { Export } from './pages/Export'
import { More } from './pages/More'
import { Settings } from './pages/Settings'

export default function App() {
  const { isAuthenticated } = useAuth()

  if (!isAuthenticated) {
    return (
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="*" element={<Login />} />
      </Routes>
    )
  }

  return (
    <AppShell>
      <Routes>
        <Route path="/" element={<Overview />} />
        <Route path="/portfolio" element={<Portfolio />} />
        <Route path="/portfolio/trades" element={<Trades />} />
        <Route path="/portfolio/asset/:symbol" element={<AssetDetail />} />
        <Route path="/sachwerte" element={<Physical />} />
        <Route path="/sachwerte/:metal" element={<PhysicalDetail />} />
        <Route path="/konten" element={<Accounts />} />
        <Route path="/konten/buchungen" element={<Buchungen />} />
        <Route path="/budgets" element={<Budgets />} />
        <Route path="/alerts" element={<Alerts />} />
        <Route path="/export" element={<Export />} />
        <Route path="/mehr" element={<More />} />
        <Route path="/einstellungen" element={<Settings />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppShell>
  )
}
