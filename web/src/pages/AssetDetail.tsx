import { ArrowLeft, Bitcoin, Pencil, Plus, Trash2, TrendingUp } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { AddTradeSheet } from '../components/AddTradeSheet'
import { AreaChart } from '../components/AreaChart'
import { Modal } from '../components/Modal'
import { RangeSelector, type Range } from '../components/RangeSelector'
import {
  Card,
  EmptyState,
  FadeIn,
  Overline,
  PerformancePill,
  SectionHeader,
  Skeleton,
  Spinner,
} from '../components/ui'
import { useToast } from '../components/Toast'
import { api, type Holding, type HistoryPoint, type Trade } from '../lib/api'
import { cn } from '../lib/cn'
import { EditTradeModal } from './Portfolio'
import {
  formatDate,
  formatEUR,
  formatEURSigned,
  formatHoldingDuration,
  formatPercent,
  formatPrice,
  formatQuantity,
} from '../lib/format'

export function AssetDetail() {
  const { symbol = '' } = useParams()
  const sym = decodeURIComponent(symbol).toUpperCase()
  const navigate = useNavigate()
  const toast = useToast()

  const [holding, setHolding] = useState<Holding | null>(null)
  const [totalValue, setTotalValue] = useState(0)
  const [trades, setTrades] = useState<Trade[]>([])
  const [loading, setLoading] = useState(true)
  const [range, setRange] = useState<Range>('1J')
  const [history, setHistory] = useState<HistoryPoint[]>([])
  const [histLoading, setHistLoading] = useState(true)
  const [addOpen, setAddOpen] = useState(false)
  const [addType, setAddType] = useState<'BUY' | 'SELL'>('BUY')
  const [editTrade, setEditTrade] = useState<Trade | null>(null)
  const [confirmDelete, setConfirmDelete] = useState<Trade | null>(null)
  const [deleting, setDeleting] = useState(false)

  const loadBase = useCallback(async () => {
    try {
      const [s, t] = await Promise.all([api.portfolioSummary(), api.getTrades()])
      setTotalValue(s.total_value)
      setHolding(s.holdings.find((h) => h.symbol === sym) ?? null)
      setTrades(t.filter((x) => x.symbol === sym))
    } catch {
      setHolding(null)
    } finally {
      setLoading(false)
    }
  }, [sym])

  const assetType = holding?.asset_type ?? trades[0]?.asset_type ?? 'stock'
  const coinId = trades.find((t) => t.coin_id)?.coin_id ?? null

  const loadHistory = useCallback(async () => {
    setHistLoading(true)
    try {
      const r = await api.assetHistory(sym, assetType, range, coinId)
      setHistory(r.points ?? [])
    } catch {
      setHistory([])
    } finally {
      setHistLoading(false)
    }
  }, [sym, assetType, range, coinId])

  useEffect(() => {
    loadBase()
  }, [loadBase])
  useEffect(() => {
    if (!loading) loadHistory()
  }, [loadHistory, loading])

  const del = async (id: number) => {
    setDeleting(true)
    try {
      await api.deleteTrade(id)
      toast.success('Trade gelöscht.')
      await loadBase()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'Löschen fehlgeschlagen.')
    } finally {
      setDeleting(false)
      setConfirmDelete(null)
    }
  }

  if (loading) {
    return (
      <div className="flex flex-col gap-6">
        <Skeleton className="h-8 w-40 rounded-md" />
        <Skeleton className="h-[240px] rounded-lg" />
        <Skeleton className="h-[220px] rounded-lg" />
      </div>
    )
  }

  if (!holding) {
    return (
      <div className="flex flex-col gap-6">
        <BackHeader title={sym} onBack={() => navigate('/portfolio')} />
        <EmptyState
          icon={TrendingUp}
          title="Position nicht gefunden"
          hint="Zu diesem Asset gibt es keine offene Position (mehr)."
        />
      </div>
    )
  }

  const up = holding.unrealized_pnl >= 0
  const isStock = holding.asset_type === 'stock'
  const anteil = totalValue > 0 ? (holding.current_value / totalValue) * 100 : 0
  const todayPct =
    history.length >= 2 && history[history.length - 2].value > 0
      ? (history[history.length - 1].value / history[history.length - 2].value - 1) * 100
      : null

  const sortedTrades = [...trades].sort((a, b) => new Date(b.date).getTime() - new Date(a.date).getTime())

  return (
    <div className="flex flex-col gap-6">
      <BackHeader title={sym} subtitle={holding.asset_name} onBack={() => navigate('/portfolio')} icon={isStock} />

      {/* Wert + die drei Kennzahlen direkt darunter */}
      <FadeIn>
        <Card gradient className="p-6">
          <div className="flex items-center justify-between">
            <Overline>Aktueller Wert</Overline>
            <PerformancePill text={formatPercent(holding.unrealized_pnl_pct)} positive={up} />
          </div>
          <div className="mt-2.5 tnum text-[32px] font-extrabold leading-none tracking-[-0.03em] text-text-primary">
            {formatEUR(holding.current_value)}
          </div>
          <div className="mt-4 grid grid-cols-3 gap-2.5">
            <StatChip label="Heute" value={todayPct == null ? '–' : formatPercent(todayPct)} color={todayPct == null ? undefined : todayPct >= 0 ? 'text-mint' : 'text-negative'} />
            <StatChip label="Unreal. G/V" value={formatEURSigned(holding.unrealized_pnl)} color={up ? 'text-mint' : 'text-negative'} />
            <StatChip label="Realisiert" value={formatEURSigned(holding.realized_pnl)} color={holding.realized_pnl >= 0 ? 'text-mint' : 'text-negative'} />
          </div>
          <div className="mt-4 grid grid-cols-2 gap-x-6 gap-y-3.5 border-t border-border pt-4">
            <Field label="Menge" value={formatQuantity(holding.quantity)} />
            <Field label="Ø Einstand" value={formatPrice(holding.avg_buy_in)} />
            <Field label="Aktueller Kurs" value={formatPrice(holding.current_price)} />
            <Field label="Investiert" value={formatEUR(holding.invested)} />
            <Field label="Anteil Depot" value={formatPercent(anteil, false)} />
          </div>
        </Card>
      </FadeIn>

      {/* Wertentwicklung */}
      <FadeIn delay={0.05}>
        <Card className="p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <Overline>Wertentwicklung</Overline>
            <RangeSelector value={range} onChange={setRange} />
          </div>
          <div className="mt-3">
            {histLoading ? (
              <div className="flex h-[230px] items-center justify-center">
                <Spinner />
              </div>
            ) : history.length > 1 ? (
              <AreaChart
                data={history}
                formatValue={formatPrice}
                height={230}
                refLine={holding.avg_buy_in > 0 ? { value: holding.avg_buy_in, label: 'Ø Einstand' } : undefined}
                markers={sortedTrades.map((t) => ({
                  date: t.date,
                  kind: t.trade_type,
                  value: t.price_per_unit,
                }))}
              />
            ) : (
              <div className="flex h-[230px] items-center justify-center text-center text-[13px] text-text-muted">
                Für diesen Zeitraum liegt kein Kursverlauf vor.
              </div>
            )}
          </div>
          <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-text-muted">
            <LegendDot color="#63A9FF" label="Kauf" />
            <LegendDot color="#FF6B6B" label="Verkauf" />
            <span className="inline-flex items-center gap-1.5">
              <span className="inline-block h-0 w-3 border-t-2 border-dashed" style={{ borderColor: '#98A29D' }} /> Ø Einstand
            </span>
          </div>
        </Card>
      </FadeIn>

      {/* Buchungen (Trades dieses Assets) */}
      <FadeIn delay={0.08}>
        <div className="flex flex-col gap-3">
          <SectionHeader title="Buchungen" trailing={<span className="chip">{trades.length}</span>} />
          <div className="flex flex-col gap-3">
            {sortedTrades.map((t) => {
              const isBuy = t.trade_type === 'BUY'
              const total = t.quantity * t.price_per_unit
              const sinceAbs = (holding.current_price - t.price_per_unit) * t.quantity
              const sincePct = t.price_per_unit > 0 ? (holding.current_price / t.price_per_unit - 1) * 100 : 0
              const sinceUp = sinceAbs >= 0
              return (
                <Card key={t.id} className="p-4">
                  <div className="flex items-center gap-3">
                    <span
                      className={cn(
                        'flex h-10 w-10 shrink-0 items-center justify-center rounded-sm text-[13px] font-extrabold',
                        isBuy ? 'bg-mint/15 text-mint' : 'bg-negative/15 text-negative',
                      )}
                    >
                      {isBuy ? 'K' : 'V'}
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="text-[14px] font-bold text-text-primary">
                        {isBuy ? 'Kauf' : 'Verkauf'} · {formatQuantity(t.quantity)} {sym}
                      </div>
                      <div className="truncate text-[11.5px] text-text-muted">
                        × {formatPrice(t.price_per_unit)} · {formatDate(t.date)} ·{' '}
                        {isBuy ? `seit ${formatHoldingDuration(t.date)}` : 'realisiert'}
                      </div>
                    </div>
                    <div className="text-right">
                      <div className="tnum text-[13.5px] font-bold text-text-primary">{formatEUR(total)}</div>
                      {isBuy && (
                        <div className={cn('tnum text-[11.5px] font-semibold', sinceUp ? 'text-mint' : 'text-negative')}>
                          {formatEURSigned(sinceAbs)} ({formatPercent(sincePct)})
                        </div>
                      )}
                    </div>
                    <div className="flex shrink-0 flex-col gap-1.5">
                      <button
                        onClick={() => setEditTrade(t)}
                        className="flex h-8 w-8 items-center justify-center rounded-sm text-text-muted transition-colors hover:bg-surface-high hover:text-info"
                      >
                        <Pencil size={15} />
                      </button>
                      <button
                        onClick={() => setConfirmDelete(t)}
                        className="flex h-8 w-8 items-center justify-center rounded-sm text-text-muted transition-colors hover:bg-surface-high hover:text-negative"
                      >
                        <Trash2 size={15} />
                      </button>
                    </div>
                  </div>
                </Card>
              )
            })}
          </div>
        </div>
      </FadeIn>

      {/* Aktionen */}
      <div className="flex gap-2.5">
        <button
          onClick={() => {
            setAddType('BUY')
            setAddOpen(true)
          }}
          className="btn-primary flex-1 justify-center"
        >
          <Plus size={17} strokeWidth={2.6} /> Nachkaufen
        </button>
        <button
          onClick={() => {
            setAddType('SELL')
            setAddOpen(true)
          }}
          className="flex-1 justify-center rounded-md border border-border bg-surface py-3 text-[14px] font-bold text-text-secondary transition-colors hover:border-border-strong hover:text-text-primary"
        >
          Verkaufen
        </button>
      </div>

      <AddTradeSheet
        open={addOpen}
        onClose={() => setAddOpen(false)}
        onSaved={() => {
          loadBase()
          loadHistory()
        }}
        presetAsset={{ symbol: sym, name: holding.asset_name, asset_type: holding.asset_type, coin_id: coinId }}
        presetTradeType={addType}
      />
      <EditTradeModal
        trade={editTrade}
        onClose={() => setEditTrade(null)}
        onSaved={() => {
          loadBase()
          loadHistory()
        }}
      />

      <Modal open={!!confirmDelete} onClose={() => setConfirmDelete(null)} title="Trade löschen?">
        <div className="flex flex-col gap-4">
          <p className="text-[13.5px] leading-relaxed text-text-secondary">
            {confirmDelete?.symbol} wirklich löschen? Das lässt sich nicht rückgängig machen.
          </p>
          <div className="flex gap-2.5">
            <button onClick={() => setConfirmDelete(null)} className="btn-ghost flex-1 justify-center">
              Abbrechen
            </button>
            <button
              onClick={() => confirmDelete && del(confirmDelete.id)}
              disabled={deleting}
              className="flex-1 justify-center rounded-md bg-negative/15 py-3 text-[14px] font-bold text-negative transition-colors hover:bg-negative/25"
            >
              {deleting ? <Spinner size={16} /> : 'Löschen'}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  )
}

function BackHeader({
  title,
  subtitle,
  onBack,
  icon,
}: {
  title: string
  subtitle?: string
  onBack: () => void
  icon?: boolean
}) {
  return (
    <div className="flex items-center gap-3">
      <button
        onClick={onBack}
        className="flex h-9 w-9 items-center justify-center rounded-md border border-border bg-surface text-text-secondary transition-colors hover:text-text-primary"
      >
        <ArrowLeft size={18} />
      </button>
      {icon != null && (
        <span
          className={cn(
            'flex h-10 w-10 items-center justify-center rounded-sm border',
            icon ? 'border-info/25 bg-info/15 text-info' : 'border-warning/25 bg-warning/15 text-warning',
          )}
        >
          {icon ? <TrendingUp size={20} /> : <Bitcoin size={20} />}
        </span>
      )}
      <div className="min-w-0">
        <h1 className="truncate text-[22px] font-extrabold tracking-tight text-text-primary">{title}</h1>
        {subtitle && <div className="truncate text-[12px] text-text-muted">{subtitle}</div>}
      </div>
    </div>
  )
}

function StatChip({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <div className="rounded-md bg-surface-high/60 px-3 py-2.5">
      <div className="text-[10px] font-medium uppercase tracking-wide text-text-muted">{label}</div>
      <div className={cn('mt-1 truncate tnum text-[13px] font-bold', color ?? 'text-text-primary')}>{value}</div>
    </div>
  )
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <div className="text-[10.5px] font-medium uppercase tracking-wide text-text-muted">{label}</div>
      <div className="mt-0.5 truncate tnum text-[13.5px] font-semibold text-text-secondary">{value}</div>
    </div>
  )
}

function LegendDot({ color, label }: { color: string; label: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className="inline-block h-2 w-2 rounded-full border-2" style={{ borderColor: color }} /> {label}
    </span>
  )
}
