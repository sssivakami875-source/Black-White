import { useState } from 'react'
import { Send, Upload, Check } from 'lucide-react'
import {
  DATASET_META,
  PRODUCTS,
  CATEGORIES,
  CHANNELS,
  FORECAST_7D_SERIES,
  EXAMPLE_QUESTIONS,
} from '../data/mockData'
import { enrichInventory, formatINR, formatINRShort } from '../utils/planner'

export function SalesAndCustomers() {
  return (
    <div className="space-y-6">
      <div className="border-b border-line pb-4 dark:border-[#352A21]">
        <h1 className="text-[22px] font-semibold tracking-[-0.02em] text-ink dark:text-[#F2EADF]">
          Sales &amp; Customers
        </h1>
        <p className="mt-0.5 text-[13px] text-ink-secondary dark:text-[#B6A48E]">
          Transaction-level revenue after discounts, channels, and basket patterns ·{' '}
          <span className="text-warn dark:text-[#E5A952]">Simulated demo data</span>
        </p>
      </div>

      {/* Summary strip */}
      <section className="surface-card grid grid-cols-1 sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x divide-line dark:divide-[#3A2E24]">
        <div className="p-4 sm:p-5">
          <p className="text-[11px] font-medium uppercase tracking-[0.05em] text-ink-muted dark:text-[#A6947E]">
            Net Sales (After Discounts)
          </p>
          <p className="mt-1.5 text-[21px] font-semibold tabular-nums text-ink dark:text-[#F2EADF]">
            {formatINR(DATASET_META.netSales)}
          </p>
          <p className="mt-0.5 text-[12px] text-ink-muted tabular-nums dark:text-[#95826D]">
            Discounts: {formatINR(DATASET_META.totalDiscounts)}
          </p>
        </div>

        <div className="p-4 sm:p-5">
          <p className="text-[11px] font-medium uppercase tracking-[0.05em] text-ink-muted dark:text-[#A6947E]">
            Identified Customers
          </p>
          <p className="mt-1.5 text-[21px] font-semibold tabular-nums text-ink dark:text-[#F2EADF]">
            {DATASET_META.identifiedCustomers}
          </p>
          <p className="mt-0.5 text-[12px] text-ink-muted dark:text-[#95826D]">
            Anonymous IDs only — no personal data stored
          </p>
        </div>

        <div className="p-4 sm:p-5">
          <p className="text-[11px] font-medium uppercase tracking-[0.05em] text-ink-muted dark:text-[#A6947E]">
            Supplier Fill Rate
          </p>
          <p className="mt-1.5 text-[21px] font-semibold tabular-nums text-ink dark:text-[#F2EADF]">
            {DATASET_META.fillRatePct}%
          </p>
          <p className="mt-0.5 text-[12px] text-ink-muted tabular-nums dark:text-[#95826D]">
            {DATASET_META.purchaseOrders} POs · {formatINRShort(DATASET_META.receivedSpend)} received
          </p>
        </div>
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Category Ledger */}
        <section className="surface-card lg:col-span-7 overflow-hidden">
          <div className="px-4 py-3 border-b border-line dark:border-[#3A2E24]">
            <h2 className="text-[14.5px] font-medium text-ink dark:text-[#F2EADF]">
              Sales by Category
            </h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-well/60 border-b border-line text-[11px] font-medium uppercase tracking-[0.04em] text-ink-muted dark:bg-[#292019] dark:border-[#3A2E24] dark:text-[#A6947E]">
                  <th className="py-2 pl-4 pr-3">Category</th>
                  <th className="py-2 px-3 w-36 hidden sm:table-cell">Share</th>
                  <th className="py-2 px-3 text-right">%</th>
                  <th className="py-2 pl-3 pr-4 text-right">Net Sales</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line dark:divide-[#352A21]">
                {CATEGORIES.map((cat) => (
                  <tr key={cat.name} className="hover:bg-canvas/70 dark:hover:bg-[#292019]">
                    <td className="py-3 pl-4 pr-3 text-[13px] font-medium text-ink dark:text-[#F2EADF]">
                      {cat.name}
                    </td>
                    <td className="py-3 px-3 hidden sm:table-cell">
                      <div className="h-1.5 w-full rounded-full bg-well dark:bg-[#2E241C]">
                        <div
                          className="h-full rounded-full bg-accent dark:bg-[#C89B6E]"
                          style={{ width: `${Math.min(100, cat.share * 2)}%` }}
                        />
                      </div>
                    </td>
                    <td className="py-3 px-3 text-right text-[12.5px] text-ink-secondary tabular-nums dark:text-[#B6A48E]">
                      {cat.share.toFixed(1)}%
                    </td>
                    <td className="py-3 pl-3 pr-4 text-right text-[13px] font-medium text-ink tabular-nums dark:text-[#F2EADF]">
                      {formatINRShort(cat.sales)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {/* Channel Split + Top Basket Pair */}
        <div className="lg:col-span-5 space-y-6">
          <section className="surface-card overflow-hidden">
            <div className="px-4 py-3 border-b border-line dark:border-[#3A2E24]">
              <h2 className="text-[14.5px] font-medium text-ink dark:text-[#F2EADF]">
                Channel Breakdown
              </h2>
            </div>
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-well/60 border-b border-line text-[11px] font-medium uppercase tracking-[0.04em] text-ink-muted dark:bg-[#292019] dark:border-[#3A2E24] dark:text-[#A6947E]">
                  <th className="py-2 pl-4 pr-2">Channel</th>
                  <th className="py-2 px-2 text-right">Share</th>
                  <th className="py-2 px-2 text-right">Bills</th>
                  <th className="py-2 pl-2 pr-4 text-right">Avg Bill</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line dark:divide-[#352A21]">
                {CHANNELS.map((ch) => (
                  <tr key={ch.name}>
                    <td className="py-3 pl-4 pr-2 text-[13px] font-medium text-ink dark:text-[#F2EADF]">
                      {ch.name}
                    </td>
                    <td className="py-3 px-2 text-right text-[13px] tabular-nums text-ink-secondary dark:text-[#CFC0AD]">
                      {ch.share}%
                    </td>
                    <td className="py-3 px-2 text-right text-[13px] tabular-nums text-ink-secondary dark:text-[#CFC0AD]">
                      {ch.bills}
                    </td>
                    <td className="py-3 pl-2 pr-4 text-right text-[13px] font-medium tabular-nums text-ink dark:text-[#F2EADF]">
                      {formatINRShort(ch.avgBill)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          <section className="surface-card p-4 border-l-[3px] border-l-accent">
            <p className="text-[11px] font-medium uppercase tracking-[0.05em] text-ink-muted dark:text-[#A6947E]">
              Top Bought-Together Pair
            </p>
            <p className="mt-1 text-[14.5px] font-semibold text-ink dark:text-[#F2EADF]">
              {DATASET_META.topBasketPair}
            </p>
            <p className="mt-1 text-[12.5px] text-ink-secondary dark:text-[#B6A48E]">
              Purchased together in <span className="font-medium text-ink tabular-nums dark:text-[#F2EADF]">{DATASET_META.topBasketCount}</span> bills. Keeping Atta in stock protects Salt sales as well.
            </p>
          </section>
        </div>
      </div>
    </div>
  )
}

export function InventoryPage() {
  const [filter, setFilter] = useState('All')
  const [query, setQuery] = useState('')
  const enriched = enrichInventory(PRODUCTS)
  const visible = enriched.filter((p) => {
    const matchStatus = filter === 'All' ? true : p.status === filter
    const matchQuery =
      !query.trim() ||
      p.name.toLowerCase().includes(query.toLowerCase()) ||
      p.category.toLowerCase().includes(query.toLowerCase()) ||
      p.id.toLowerCase().includes(query.toLowerCase())
    return matchStatus && matchQuery
  })

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between border-b border-line pb-4 dark:border-[#352A21]">
        <div>
          <h1 className="text-[22px] font-semibold tracking-[-0.02em] text-ink dark:text-[#F2EADF]">
            Inventory
          </h1>
          <p className="mt-0.5 text-[13px] text-ink-secondary dark:text-[#B6A48E]">
            Stock as of <span className="tabular-nums">{DATASET_META.asOfDate}</span> · Stockout risk = cover ≤ lead time · Slow-moving &gt; 30 days
          </p>
        </div>
      </div>

      {/* Filter Toolbar */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap gap-1 border-b border-line sm:border-0 pb-2 sm:pb-0 dark:border-[#352A21]">
          {['All', 'Stockout Risk', 'Healthy', 'Slow-Moving'].map((tab) => {
            const count =
              tab === 'All' ? enriched.length : enriched.filter((p) => p.status === tab).length
            const active = filter === tab
            return (
              <button
                key={tab}
                type="button"
                onClick={() => setFilter(tab)}
                className={`rounded-[5px] px-2.5 py-1 text-[12.5px] font-medium transition-colors cursor-pointer ${
                  active
                    ? 'bg-ink text-white dark:bg-[#9C6B3F]'
                    : 'text-ink-secondary hover:bg-well hover:text-ink dark:text-[#B6A48E] dark:hover:bg-[#2E241C] dark:hover:text-[#F2EADF]'
                }`}
              >
                {tab} <span className="opacity-70 tabular-nums ml-0.5">{count}</span>
              </button>
            )
          })}
        </div>

        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Filter by name, SKU, or category..."
          className="w-full sm:w-64 rounded-[5px] border border-line-strong bg-surface px-3 py-1.5 text-[12.5px] text-ink placeholder:text-ink-muted focus:border-accent dark:border-[#4D3E31] dark:bg-[#211A14] dark:text-[#F2EADF]"
        />
      </div>

      {/* Operational Stock Table */}
      <section className="surface-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-well/70 border-b border-line text-[11px] font-medium uppercase tracking-[0.04em] text-ink-muted dark:bg-[#292019] dark:border-[#3A2E24] dark:text-[#A6947E]">
                <th className="py-2.5 pl-4 pr-2">SKU</th>
                <th className="py-2.5 px-2">Product</th>
                <th className="py-2.5 px-2 hidden md:table-cell">Category</th>
                <th className="py-2.5 px-2 text-right">Stock</th>
                <th className="py-2.5 px-2 text-right hidden sm:table-cell">Demand/d</th>
                <th className="py-2.5 px-2 text-right hidden sm:table-cell">LT (d)</th>
                <th className="py-2.5 px-2 text-right">Cover</th>
                <th className="py-2.5 pl-2 pr-4">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line dark:divide-[#352A21]">
              {visible.map((p) => {
                const barPct = Math.min(100, Math.round((Math.min(p.cover, 40) / 40) * 100))
                const barColor = p.stockoutRisk
                  ? 'bg-danger'
                  : p.slowMoving
                    ? 'bg-warn'
                    : 'bg-accent dark:bg-[#C89B6E]'
                const dotColor = p.stockoutRisk
                  ? 'bg-danger'
                  : p.slowMoving
                    ? 'bg-warn'
                    : 'bg-accent dark:bg-[#C89B6E]'
                const statusColor = p.stockoutRisk
                  ? 'text-danger dark:text-[#F97066]'
                  : p.slowMoving
                    ? 'text-warn dark:text-[#E5A952]'
                    : 'text-ink-secondary dark:text-[#CFC0AD]'
                return (
                  <tr key={p.id} className="hover:bg-canvas/70 transition-colors dark:hover:bg-[#292019]">
                    <td className="py-2.5 pl-4 pr-2 font-mono text-[11.5px] text-ink-muted dark:text-[#95826D]">
                      {p.id}
                    </td>
                    <td className="py-2.5 px-2 text-[13px] font-medium text-ink dark:text-[#F2EADF]">
                      {p.name}
                    </td>
                    <td className="py-2.5 px-2 text-[12.5px] text-ink-secondary hidden md:table-cell dark:text-[#B6A48E]">
                      {p.category}
                    </td>
                    <td className="py-2.5 px-2 text-right text-[13px] font-semibold text-ink tabular-nums dark:text-[#F2EADF]">
                      {p.stock}
                    </td>
                    <td className="py-2.5 px-2 text-right text-[12.5px] text-ink-secondary tabular-nums hidden sm:table-cell dark:text-[#B6A48E]">
                      {p.dailyDemand.toFixed(2)}
                    </td>
                    <td className="py-2.5 px-2 text-right text-[12.5px] text-ink-secondary tabular-nums hidden sm:table-cell dark:text-[#B6A48E]">
                      {p.leadTimeDays}
                    </td>
                    <td className="py-2.5 px-2 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-2 justify-end">
                        <span className="hidden lg:inline-block h-1.5 w-12 rounded-full bg-well overflow-hidden dark:bg-[#2E241C]">
                          <span className={`block h-full ${barColor}`} style={{ width: `${barPct}%` }} />
                        </span>
                        <span className="text-[12.5px] tabular-nums text-ink dark:text-[#F2EADF]">
                          {p.cover.toFixed(1)} d
                        </span>
                      </div>
                    </td>
                    <td className="py-2.5 pl-2 pr-4 whitespace-nowrap">
                      <span className={`inline-flex items-center gap-1.5 text-[12px] font-medium ${statusColor}`}>
                        <span className={`h-1.5 w-1.5 rounded-full ${dotColor}`} />
                        {p.status}
                      </span>
                    </td>
                  </tr>
                )
              })}
              {visible.length === 0 && (
                <tr>
                  <td colSpan={8} className="py-8 text-center text-[13px] text-ink-muted">
                    No products match your filter.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}

export function ForecastPage() {
  const maxVal = Math.max(...FORECAST_7D_SERIES.flatMap((d) => [d.actual, d.forecast]))
  return (
    <div className="space-y-6">
      <div className="border-b border-line pb-4 dark:border-[#352A21]">
        <h1 className="text-[22px] font-semibold tracking-[-0.02em] text-ink dark:text-[#F2EADF]">
          Forecast
        </h1>
        <p className="mt-0.5 text-[13px] text-ink-secondary dark:text-[#B6A48E]">
          Next 7 days using the same-weekday average of the last 4 weeks (missing days = 0). All forecast values are estimates.
        </p>
      </div>

      {/* Summary Bar */}
      <section className="surface-card grid grid-cols-1 sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x divide-line dark:divide-[#3A2E24]">
        <div className="p-4 sm:p-5">
          <p className="text-[11px] font-medium uppercase tracking-[0.05em] text-ink-muted dark:text-[#A6947E]">
            Next 7-Day Units (Est.)
          </p>
          <p className="mt-1.5 text-[22px] font-semibold tabular-nums text-ink dark:text-[#F2EADF]">
            {DATASET_META.forecast7dUnits}
          </p>
        </div>
        <div className="p-4 sm:p-5">
          <p className="text-[11px] font-medium uppercase tracking-[0.05em] text-ink-muted dark:text-[#A6947E]">
            Est. 7-Day Revenue
          </p>
          <p className="mt-1.5 text-[22px] font-semibold tabular-nums text-ink dark:text-[#F2EADF]">
            {formatINR(DATASET_META.forecast7dRevenue)}
          </p>
        </div>
        <div className="p-4 sm:p-5">
          <p className="text-[11px] font-medium uppercase tracking-[0.05em] text-ink-muted dark:text-[#A6947E]">
            Advanced Selection Models
          </p>
          <p className="mt-1.5 text-[15px] font-medium text-ink dark:text-[#F2EADF]">
            MA7 · 4-Wk Weekday · Ridge
          </p>
          <p className="mt-0.5 text-[11.5px] text-ink-muted dark:text-[#95826D]">
            Final 7 days held out; 5% simplicity tie-breaker
          </p>
        </div>
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section className="surface-card lg:col-span-7 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-4 border-b border-line dark:border-[#3A2E24]">
            <h2 className="text-[14.5px] font-medium text-ink dark:text-[#F2EADF]">
              Last 7 Days — Actual vs Predicted
            </h2>
            <div className="flex items-center gap-4 text-[11.5px] text-ink-secondary dark:text-[#B6A48E]">
              <span className="flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-[2px] bg-[#CBBBA6] dark:bg-[#6E5A47]" /> Actual
              </span>
              <span className="flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-[2px] bg-accent dark:bg-[#C89B6E]" /> Predicted
              </span>
            </div>
          </div>

          <div className="relative mt-5 h-52">
            <div className="pointer-events-none absolute inset-x-0 top-0 border-t border-dashed border-line dark:border-[#3A2E24]" />
            <div className="pointer-events-none absolute inset-x-0 top-1/2 border-t border-dashed border-line dark:border-[#3A2E24]" />
            <div className="pointer-events-none absolute inset-x-0 bottom-6 border-t border-line dark:border-[#3A2E24]" />

            <div className="relative grid grid-cols-7 gap-2 sm:gap-4 h-full items-end pb-6">
              {FORECAST_7D_SERIES.map((d) => (
                <div key={d.day} className="flex items-end justify-center gap-1 h-full">
                  <div
                    title={`Actual: ${d.actual}`}
                    style={{ height: `${Math.round((d.actual / maxVal) * 100)}%` }}
                    className="w-3.5 sm:w-5 rounded-t-[2px] bg-[#CBBBA6] dark:bg-[#6E5A47]"
                  />
                  <div
                    title={`Predicted: ${d.forecast}`}
                    style={{ height: `${Math.round((d.forecast / maxVal) * 100)}%` }}
                    className="w-3.5 sm:w-5 rounded-t-[2px] bg-accent dark:bg-[#C89B6E]"
                  />
                </div>
              ))}
            </div>
            <div className="grid grid-cols-7 gap-2 sm:gap-4 -mt-5">
              {FORECAST_7D_SERIES.map((d) => (
                <span key={d.day} className="text-center text-[11px] text-ink-muted dark:text-[#A6947E]">
                  {d.day}
                </span>
              ))}
            </div>
          </div>
        </section>

        <section className="surface-card lg:col-span-5 overflow-hidden">
          <div className="px-4 py-3 border-b border-line dark:border-[#3A2E24]">
            <h2 className="text-[14.5px] font-medium text-ink dark:text-[#F2EADF]">
              Daily Comparison
            </h2>
          </div>
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-well/60 border-b border-line text-[11px] font-medium uppercase tracking-[0.04em] text-ink-muted dark:bg-[#292019] dark:border-[#3A2E24] dark:text-[#A6947E]">
                <th className="py-2 pl-4 pr-2">Day</th>
                <th className="py-2 px-2 text-right">Actual</th>
                <th className="py-2 px-2 text-right">Pred.</th>
                <th className="py-2 pl-2 pr-4 text-right">Diff</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line text-[12.5px] tabular-nums dark:divide-[#352A21]">
              {FORECAST_7D_SERIES.map((d) => {
                const diff = d.forecast - d.actual
                return (
                  <tr key={d.day}>
                    <td className="py-2.5 pl-4 pr-2 font-medium text-ink dark:text-[#F2EADF]">{d.day}</td>
                    <td className="py-2.5 px-2 text-right text-ink-secondary dark:text-[#B6A48E]">{d.actual}</td>
                    <td className="py-2.5 px-2 text-right text-ink dark:text-[#F2EADF]">{d.forecast}</td>
                    <td
                      className={`py-2.5 pl-2 pr-4 text-right font-medium ${
                        diff === 0 ? 'text-ink-muted' : 'text-accent dark:text-[#D8B185]'
                      }`}
                    >
                      {diff > 0 ? `+${diff}` : diff}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </section>
      </div>
    </div>
  )
}

function replyOffline(question) {
  const q = question.toLowerCase()
  if (q.includes('sales') || q.includes('report')) {
    return `Net sales: ${formatINR(DATASET_META.netSales)} across ${DATASET_META.totalBills} bills (${DATASET_META.totalUnits} units). Discounts: ${formatINR(DATASET_META.totalDiscounts)}. (Simulated demo data)`
  }
  if (q.includes('low') || q.includes('stock') || q.includes('available')) {
    return 'Stockout risk as of 2026-12-28: Aashirvaad Atta (5kg) has 8 units (1.3 d cover vs 2 d lead time). 4 items are slow-moving (>30 d cover). (Simulated demo data)'
  }
  if (q.includes('reorder') || q.includes('order')) {
    return 'With ₹10,000 cash: buy 46 Aashirvaad Atta (₹9,841.24) + 3 Amul Toned Milk (₹145.98) = ₹9,987.22 spent, ₹12.78 remaining. Open Purchase Planner to copy the order.'
  }
  if (q.includes('forecast') || q.includes('predict') || q.includes('7 days')) {
    return `Estimated next 7-day demand: ${DATASET_META.forecast7dUnits} units (${formatINR(DATASET_META.forecast7dRevenue)} est. revenue). Estimates based on simulated demo data.`
  }
  if (q.includes('marketing') || q.includes('bundle') || q.includes('idea')) {
    return 'Ideas to try (not guaranteed): bundle slow-moving Masala Papad Pack (82 units) with Tata Salt, and keep Aashirvaad Atta stocked to protect Atta + Salt combo bills (287 baskets).'
  }
  return 'I match keywords locally (no external AI). Try: sales report, low stock, reorder plan, next 7 days forecast, or marketing ideas.'
}

export function AskSmartStock() {
  const [input, setInput] = useState('')
  const [messages, setMessages] = useState([
    {
      role: 'assistant',
      text: 'Ask about your sales report, stock availability, reorders, 7-day estimates, or marketing ideas. Runs locally from loaded data with no external AI or API keys.',
    },
  ])

  const send = (text) => {
    const q = text.trim()
    if (!q) return
    setMessages((prev) => [...prev, { role: 'user', text: q }, { role: 'assistant', text: replyOffline(q) }])
    setInput('')
  }

  return (
    <div className="space-y-5">
      <div className="border-b border-line pb-4 dark:border-[#352A21]">
        <h1 className="text-[22px] font-semibold tracking-[-0.02em] text-ink dark:text-[#F2EADF]">
          Ask SmartStock
        </h1>
        <p className="mt-0.5 text-[13px] text-ink-secondary dark:text-[#B6A48E]">
          Offline keyword and product-name lookup against loaded store data.
        </p>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {EXAMPLE_QUESTIONS.map((q) => (
          <button
            key={q}
            type="button"
            onClick={() => send(q)}
            className="rounded-[5px] border border-line-strong bg-surface px-2.5 py-1 text-[12px] text-ink-secondary hover:border-accent hover:text-accent transition-colors cursor-pointer dark:border-[#4D3E31] dark:bg-[#211A14] dark:text-[#CFC0AD] dark:hover:border-[#C89B6E] dark:hover:text-[#D8B185]"
          >
            {q}
          </button>
        ))}
      </div>

      <section className="surface-card flex flex-col h-[420px] overflow-hidden">
        <div className="flex-1 overflow-y-auto divide-y divide-line dark:divide-[#352A21]">
          {messages.map((m, i) => (
            <div
              key={i}
              className={`px-4 py-3.5 ${
                m.role === 'user' ? 'bg-well/40 dark:bg-[#261E18]' : 'bg-surface dark:bg-[#211A14]'
              }`}
            >
              <p className="text-[11px] font-medium uppercase tracking-[0.05em] text-ink-muted mb-1 dark:text-[#95826D]">
                {m.role === 'user' ? 'You' : 'SmartStock'}
              </p>
              <p className="text-[13.5px] leading-relaxed text-ink dark:text-[#F2EADF]">{m.text}</p>
            </div>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault()
            send(input)
          }}
          className="border-t border-line bg-well/40 p-2.5 flex gap-2 dark:border-[#3A2E24] dark:bg-[#261E18]"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask a question about sales, stock, reorders, or forecast..."
            className="flex-1 rounded-[5px] border border-line-strong bg-surface px-3 py-1.5 text-[13px] text-ink placeholder:text-ink-muted focus:border-accent dark:border-[#4D3E31] dark:bg-[#17120E] dark:text-[#F2EADF]"
          />
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 rounded-[5px] bg-accent px-3.5 py-1.5 text-[12.5px] font-medium text-white hover:bg-accent-hover transition-colors cursor-pointer dark:bg-[#9C6B3F]"
          >
            <Send className="h-3.5 w-3.5" />
            <span>Ask</span>
          </button>
        </form>
      </section>
    </div>
  )
}

export function DataUploadPage() {
  const [selected, setSelected] = useState({})
  const datasets = [
    {
      id: 'products',
      title: 'Product & Inventory Master',
      cols: 'product_id, product_name, category, current_stock, selling_price, purchase_cost, lead_time_days, supplier_id',
      required: true,
    },
    {
      id: 'transactions',
      title: 'Sales Transactions',
      cols: 'transaction_id, date, customer_id, product_id, quantity, unit_price, discount, payment_method, sales_channel',
      required: true,
    },
    {
      id: 'customers',
      title: 'Customer Master (Anonymous)',
      cols: 'customer_id, registration_date, customer_type, broad_location, preferred_channel',
      required: false,
    },
    {
      id: 'purchases',
      title: 'Supplier Purchase Records',
      cols: 'purchase_id, date, supplier_id, product_id, ordered_quantity, received_quantity, purchase_cost, expected_delivery_date, purchase_status',
      required: false,
    },
  ]

  return (
    <div className="space-y-5">
      <div className="border-b border-line pb-4 dark:border-[#352A21]">
        <h1 className="text-[22px] font-semibold tracking-[-0.02em] text-ink dark:text-[#F2EADF]">
          Data Upload
        </h1>
        <p className="mt-0.5 text-[13px] text-ink-secondary dark:text-[#B6A48E]">
          No automatic POS integration — export CSVs from your billing software and import them below. Uploaded real data is never mixed with simulated data.
        </p>
      </div>

      <section className="surface-card overflow-hidden">
        <div className="px-4 py-3 bg-well/60 border-b border-line dark:bg-[#292019] dark:border-[#3A2E24]">
          <h2 className="text-[14px] font-medium text-ink dark:text-[#F2EADF]">
            4-Table MSME CSV Checklist
          </h2>
        </div>

        <ul className="divide-y divide-line dark:divide-[#352A21]">
          {datasets.map((ds, idx) => {
            const picked = selected[ds.id]
            return (
              <li
                key={ds.id}
                className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between px-4 py-4 hover:bg-canvas/60 dark:hover:bg-[#292019]"
              >
                <div className="flex items-start gap-3">
                  <span className="font-mono text-[11.5px] text-ink-muted mt-0.5 dark:text-[#95826D]">
                    0{idx + 1}
                  </span>
                  <div>
                    <div className="flex items-center gap-2">
                      <p className="text-[13.5px] font-medium text-ink dark:text-[#F2EADF]">
                        {ds.title}
                      </p>
                      <span className="text-[11px] text-ink-muted dark:text-[#95826D]">
                        {ds.required ? 'Required' : 'Optional'}
                      </span>
                    </div>
                    <p className="mt-1 font-mono text-[11px] text-ink-muted break-words dark:text-[#95826D]">
                      {ds.cols}
                    </p>
                  </div>
                </div>

                <label className="inline-flex items-center gap-1.5 rounded-[5px] border border-line-strong bg-surface px-3 py-1.5 text-[12.5px] font-medium text-ink hover:border-accent hover:text-accent transition-colors cursor-pointer shrink-0 self-start sm:self-center dark:border-[#4D3E31] dark:bg-[#211A14] dark:text-[#F2EADF] dark:hover:border-[#C89B6E]">
                  {picked ? <Check className="h-3.5 w-3.5 text-accent" /> : <Upload className="h-3.5 w-3.5" />}
                  <span className="max-w-[160px] truncate">{picked || 'Choose CSV'}</span>
                  <input
                    type="file"
                    accept=".csv"
                    className="sr-only"
                    onChange={(e) => {
                      const file = e.target.files?.[0]
                      if (file) setSelected((prev) => ({ ...prev, [ds.id]: file.name }))
                    }}
                  />
                </label>
              </li>
            )
          })}
        </ul>
      </section>
    </div>
  )
}
