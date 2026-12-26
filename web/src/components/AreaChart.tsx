import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import { MONTHS_SHORT_DE } from '../lib/format'

export type ChartPoint = { date: string; value: number }

type Props = {
  data: ChartPoint[]
  height?: number
  color?: string
  colorSoft?: string
  formatValue: (v: number) => string
  /** Optionale horizontale Markierung (z. B. eigener Einstandspreis). */
  refLine?: { value: number; label?: string }
  /** Optionale Kauf/Verkauf-Punkte. x = naechstgelegenes Datum; y = `value`
   *  (gezahlter/erzielter Preis je Einheit), damit die Ø-Einstand-Linie bei
   *  einem einzelnen Kauf genau durch den Punkt laeuft. Ohne `value` faellt der
   *  Punkt auf die Kurs-Kurve zurueck. */
  markers?: { date: string; kind?: 'BUY' | 'SELL'; value?: number }[]
}

// Catmull-Rom -> kubische Bezier fuer eine weiche Kurve
function smoothPath(pts: Array<{ x: number; y: number }>): string {
  if (pts.length === 0) return ''
  if (pts.length === 1) return `M ${pts[0].x} ${pts[0].y}`
  let d = `M ${pts[0].x} ${pts[0].y}`
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[i - 1] ?? pts[i]
    const p1 = pts[i]
    const p2 = pts[i + 1]
    const p3 = pts[i + 2] ?? p2
    const t = 0.16
    const c1x = p1.x + (p2.x - p0.x) * t
    const c1y = p1.y + (p2.y - p0.y) * t
    const c2x = p2.x - (p3.x - p1.x) * t
    const c2y = p2.y - (p3.y - p1.y) * t
    d += ` C ${c1x} ${c1y}, ${c2x} ${c2y}, ${p2.x} ${p2.y}`
  }
  return d
}

export function AreaChart({
  data,
  height = 210,
  color = '#35E0A1',
  colorSoft = '#5CEFC0',
  formatValue,
  refLine,
  markers,
}: Props) {
  const wrapRef = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  const [hover, setHover] = useState<number | null>(null)
  const gradId = useRef(`area-grad-${Math.random().toString(36).slice(2, 9)}`).current
  const lineGradId = `${gradId}-line`

  useLayoutEffect(() => {
    if (!wrapRef.current) return
    const el = wrapRef.current
    const ro = new ResizeObserver((entries) => {
      setWidth(entries[0].contentRect.width)
    })
    ro.observe(el)
    setWidth(el.clientWidth)
    return () => ro.disconnect()
  }, [])

  const padTop = 14
  const padBottom = 24
  const padX = 6

  const geo = useMemo(() => {
    if (width === 0 || data.length === 0) return null
    const values = data.map((d) => d.value)
    // Einstands-Linie in die Skala einbeziehen, damit sie immer sichtbar ist.
    if (refLine && Number.isFinite(refLine.value)) values.push(refLine.value)
    // Marker-Preise (Kauf/Verkauf) einbeziehen, damit kein Punkt abgeschnitten wird.
    if (markers) {
      for (const m of markers) {
        if (m.value != null && Number.isFinite(m.value)) values.push(m.value)
      }
    }
    let min = Math.min(...values)
    let max = Math.max(...values)
    let pad = (max - min) * 0.14
    if (pad === 0) pad = Math.abs(max) * 0.04 || 10
    min -= pad
    max += pad
    const range = max - min || 1
    const innerW = width - padX * 2
    const innerH = height - padTop - padBottom
    const n = data.length
    const stepX = n > 1 ? innerW / (n - 1) : 0

    const pts = data.map((d, i) => ({
      x: padX + (n > 1 ? i * stepX : innerW / 2),
      y: padTop + innerH - ((d.value - min) / range) * innerH,
    }))
    return { pts, min, max, innerH, stepX }
  }, [width, data, height, refLine, markers])

  if (!geo) {
    return <div ref={wrapRef} style={{ height }} className="w-full" />
  }

  const { pts } = geo
  const line = smoothPath(pts)

  // Kauf/Verkauf-Marker: jeweils am naechstgelegenen Datenpunkt platzieren.
  const markerPts =
    markers && markers.length > 0 && data.length > 0
      ? markers
          .map((m) => {
            const t = new Date(m.date).getTime()
            if (Number.isNaN(t)) return null
            let nearest = 0
            let best = Infinity
            for (let i = 0; i < data.length; i++) {
              const dx = Math.abs(new Date(data[i].date).getTime() - t)
              if (dx < best) {
                best = dx
                nearest = i
              }
            }
            // y aus dem gezahlten/erzielten Preis (value); sonst auf die Kurve fallen.
            const y =
              m.value != null && Number.isFinite(m.value)
                ? padTop + geo.innerH - ((m.value - geo.min) / (geo.max - geo.min || 1)) * geo.innerH
                : pts[nearest].y
            return { x: pts[nearest].x, y, kind: m.kind ?? 'BUY' }
          })
          .filter((p): p is { x: number; y: number; kind: 'BUY' | 'SELL' } => p != null)
      : []

  // Y-Position der optionalen Einstands-Linie
  const refY =
    refLine && Number.isFinite(refLine.value)
      ? padTop + geo.innerH - ((refLine.value - geo.min) / (geo.max - geo.min || 1)) * geo.innerH
      : null
  const areaPath =
    line +
    ` L ${pts[pts.length - 1].x} ${height - padBottom}` +
    ` L ${pts[0].x} ${height - padBottom} Z`

  const handleMove = (e: React.MouseEvent<SVGSVGElement> | React.TouchEvent<SVGSVGElement>) => {
    const rect = (e.currentTarget as SVGSVGElement).getBoundingClientRect()
    const clientX = 'touches' in e ? e.touches[0].clientX : e.clientX
    const x = clientX - rect.left
    let nearest = 0
    let best = Infinity
    for (let i = 0; i < pts.length; i++) {
      const dx = Math.abs(pts[i].x - x)
      if (dx < best) {
        best = dx
        nearest = i
      }
    }
    setHover(nearest)
  }

  const hoverPt = hover != null ? pts[hover] : null
  const hoverData = hover != null ? data[hover] : null

  // Achsen-Labels: bei Mehrjahres-Spannen Jahreszahlen, sonst Monate –
  // jeweils mit Mindestabstand ausgeduennt, damit nichts ueberlappt.
  const monthLabels: Array<{ x: number; text: string }> = []
  const firstYear = data[0]?.date.slice(0, 4)
  const lastYear = data[data.length - 1]?.date.slice(0, 4)
  const multiYear = firstYear !== lastYear
  let prevKey = ''
  let lastLabelX = -Infinity
  data.forEach((d, i) => {
    const m = Number(d.date.slice(5, 7)) - 1
    if (m < 0 || m > 11) return
    if (multiYear) {
      const y = d.date.slice(0, 4)
      if (y === prevKey) return
      prevKey = y
      if (pts[i].x - lastLabelX < 46) return
      monthLabels.push({ x: pts[i].x, text: y })
      lastLabelX = pts[i].x
    } else {
      const key = String(m)
      if (key === prevKey) return
      prevKey = key
      if (pts[i].x - lastLabelX < 40) return
      monthLabels.push({ x: pts[i].x, text: MONTHS_SHORT_DE[m] })
      lastLabelX = pts[i].x
    }
  })

  // Tooltip-Position (bleibt im sichtbaren Bereich)
  const tipW = 132
  let tipX = hoverPt ? hoverPt.x - tipW / 2 : 0
  if (hoverPt) tipX = Math.max(padX, Math.min(width - tipW - padX, tipX))

  return (
    <div ref={wrapRef} className="relative w-full select-none" style={{ height }}>
      <svg
        width={width}
        height={height}
        onMouseMove={handleMove}
        onMouseLeave={() => setHover(null)}
        onTouchStart={handleMove}
        onTouchMove={handleMove}
        onTouchEnd={() => setHover(null)}
        className="block touch-none"
      >
        <defs>
          <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity="0.30" />
            <stop offset="100%" stopColor={color} stopOpacity="0" />
          </linearGradient>
          <linearGradient id={lineGradId} x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor={colorSoft} />
            <stop offset="100%" stopColor={color} />
          </linearGradient>
        </defs>

        <path d={areaPath} fill={`url(#${gradId})`} />
        <path d={line} fill="none" stroke={`url(#${lineGradId})`} strokeWidth={3} strokeLinecap="round" strokeLinejoin="round" />

        {refY != null && (
          <g>
            <line
              x1={padX}
              y1={refY}
              x2={width - padX}
              y2={refY}
              stroke="#98A29D"
              strokeWidth={1}
              strokeDasharray="4 4"
              opacity={0.7}
            />
            {refLine?.label && (
              <text x={width - padX} y={refY - 4} textAnchor="end" fontSize="9.5" fontWeight="700" fill="#98A29D">
                {refLine.label}
              </text>
            )}
          </g>
        )}

        {markerPts.map((m, i) => (
          <circle
            key={`mk-${i}`}
            cx={m.x}
            cy={m.y}
            r={4.5}
            fill="#0E1512"
            stroke={m.kind === 'SELL' ? '#FF6B6B' : '#63A9FF'}
            strokeWidth={2.5}
          />
        ))}

        {monthLabels.map((m, i) => (
          <text
            key={i}
            x={m.x}
            y={height - 6}
            textAnchor="middle"
            fontSize="10"
            fontWeight="600"
            fill="#616B66"
          >
            {m.text}
          </text>
        ))}

        {hoverPt && (
          <g>
            <line
              x1={hoverPt.x}
              y1={padTop - 4}
              x2={hoverPt.x}
              y2={height - padBottom}
              stroke={color}
              strokeWidth={1}
              strokeDasharray="3 3"
              opacity={0.6}
            />
            <circle cx={hoverPt.x} cy={hoverPt.y} r={5} fill={color} stroke="#0A0C0D" strokeWidth={2.5} />
          </g>
        )}
      </svg>

      {hoverPt && hoverData && (
        <div
          className="pointer-events-none absolute top-0 rounded-md border border-border bg-surface-high px-3 py-2 text-center shadow-card-lg"
          style={{ left: tipX, width: tipW }}
        >
          <div className="text-[11px] font-medium text-text-muted">{formatDateLabel(hoverData.date)}</div>
          <div className="tnum text-[13.5px] font-bold text-text-primary">{formatValue(hoverData.value)}</div>
        </div>
      )}
    </div>
  )
}

function formatDateLabel(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleDateString('de-DE', { day: '2-digit', month: 'short', year: 'numeric' })
}
