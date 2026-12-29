import { ArrowRight } from 'lucide-react'
import { DATASET_META, PRODUCTS, WEEKLY_REVENUE_SERIES } from '../data/mockData'
import { enrichInventory, formatINR, formatINRShort } from '../utils/planner'

export default function Overview({ onNavigate }) {
  const enriched = enrichInventory(PRODUCTS)
  const riskCount = enriched.filter((p) => p.stockoutRisk).length
  const slowCount = enriched.filter((p) => p.slowMoving).length
  const healthyCount = enriched.length - riskCount - slowCount
  const totalCount = enriched.length

  const maxRev = Math.max(...WEEKLY_REVENUE_SERIES.map((d) => d.revenue))
  const minRev = Math.min(...WEEKLY_REVENUE_SERIES.map((d) => d.revenue))
  const avgWeekly =
    WEEKLY_REVENUE_SERIES.reduce((sum, w) => sum + w.revenue, 0) / WEEKLY_REVENUE_SERIES.length

  const topActions = [
    {
      index: '01',
      urgency: 'Urgent',
      category: 'Restock',
      product: 'Aashirvaad Atta (5kg)',
      problem: 'Cover is 1.3 days against a 2-day supplier lead time.',
      numbers: '8 in stock · 6.29/day · ₹213.94 latest cost',
      action: 'Allocate cash first in Purchase Planner',
      dot: 'bg-danger',
      textTone: 'text-danger dark:text-[#F97066]',
      goTo: 'planner',
    },
    {
      index: '02',
      urgency: 'High',
      category: 'Sales Drop',
      product: 'Amul Curd / Dahi (400g)',
      problem: 'Demand declined 34.5% across the recent period.',
      numbers: '60 in stock · 40.0 d cover · ₹6,010 net sales',
      action: 'Review pricing, freshness, and shelf placement',
      dot: 'bg-warn',
      textTone: 'text-warn dark:text-[#E5A952]',
      goTo: 'inventory',
    },
    {
      index: '03',
      urgency: 'Medium',
      category: 'Slow-Moving',
      product: 'Masala Papad Pack (200g)',
      problem: 'Over 30 days of cover ties up cash in slow stock.',
      numbers: '82 in stock · 178.3 d cover · 0.46/day',
      action: 'Model discount recovery in Purchase Planner',
      dot: 'bg-accent',
      textTone: 'text-accent dark:text-[#D8B185]',
      goTo: 'planner',
    },
  ]

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between border-b border-line pb-4 dark:border-[#352A21]">
        <div>
          <h1 className="text-[22px] font-semibold tracking-[-0.02em] text-ink dark:text-[#F2EADF]">
            Overview
          </h1>
          <p className="mt-0.5 text-[13px] text-ink-secondary dark:text-[#B6A48E]">
            {DATASET_META.dateRange} ·{' '}
            <span className="text-warn dark:text-[#E5A952]">Simulated demo data</span>
          </p>
        </div>

        <button
          type="button"
          onClick={() => onNavigate('planner')}
          className="inline-flex items-center justify-center gap-1.5 rounded-[5px] bg-ink px-3.5 py-2 text-[13px] font-medium text-white hover:bg-[#423326] transition-colors cursor-pointer shrink-0 dark:bg-[#9C6B3F] dark:hover:bg-[#845832]"
        >
          <span>Open Purchase Planner</span>
          <ArrowRight className="h-3.5 w-3.5" />
        </button>
      </div>

      {/* Unified hairline-divided KPI Strip */}
      <section className="surface-card grid grid-cols-2 lg:grid-cols-4 divide-y lg:divide-y-0 divide-x divide-line dark:divide-[#3A2E24]">
        <div className="p-4 sm:p-5">
          <p className="text-[11px] font-medium uppercase tracking-[0.05em] text-ink-muted dark:text-[#A6947E]">
            Net Sales (90d)
          </p>
          <p className="mt-2 text-[22px] font-semibold tracking-[-0.02em] text-ink tabular-nums dark:text-[#F2EADF]">
            {formatINR(DATASET_META.netSales)}
          </p>
          <p className="mt-1 text-[12px] text-ink-muted tabular-nums dark:text-[#95826D]">
            Gross {formatINRShort(DATASET_META.grossSales)} · Disc {formatINRShort(DATASET_META.totalDiscounts)}
          </p>
        </div>

        <div className="p-4 sm:p-5">
          <p className="text-[11px] font-medium uppercase tracking-[0.05em] text-ink-muted dark:text-[#A6947E]">
            Bills Issued
          </p>
          <p className="mt-2 text-[22px] font-semibold tracking-[-0.02em] text-ink tabular-nums dark:text-[#F2EADF]">
            {DATASET_META.totalBills.toLocaleString('en-IN')}
          </p>
          <p className="mt-1 text-[12px] text-ink-muted tabular-nums dark:text-[#95826D]">
            {DATASET_META.totalUnits.toLocaleString('en-IN')} units sold
          </p>
        </div>

        <div className="p-4 sm:p-5">
          <p className="text-[11px] font-medium uppercase tracking-[0.05em] text-ink-muted dark:text-[#A6947E]">
            Avg Daily Sales
          </p>
          <p className="mt-2 text-[22px] font-semibold tracking-[-0.02em] text-ink tabular-nums dark:text-[#F2EADF]">
            {formatINR(DATASET_META.avgDailyNet)}
          </p>
          <p className="mt-1 text-[12px] text-ink-muted tabular-nums dark:text-[#95826D]">
            Avg bill {formatINRShort(DATASET_META.netSales / DATASET_META.totalBills)}
          </p>
        </div>

        <div className="p-4 sm:p-5 bg-accent-soft/45 dark:bg-[#2F2217]">
          <p className="text-[11px] font-medium uppercase tracking-[0.05em] text-accent dark:text-[#D8B185]">
            7-Day Forecast (Est.)
          </p>
          <p className="mt-2 text-[22px] font-semibold tracking-[-0.02em] text-ink tabular-nums dark:text-[#F2EADF]">
            {DATASET_META.forecast7dUnits} units
          </p>
          <p className="mt-1 text-[12px] text-ink-secondary tabular-nums dark:text-[#B6A48E]">
            Est. {formatINR(DATASET_META.forecast7dRevenue)}
          </p>
        </div>
      </section>

      {/* Asymmetric Split: Revenue Trend + Inventory Breakdown */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section className="surface-card lg:col-span-8 p-5">
          <div className="flex flex-wrap items-baseline justify-between gap-2 pb-4 border-b border-line dark:border-[#3A2E24]">
            <div>
              <h2 className="text-[14.5px] font-medium text-ink dark:text-[#F2EADF]">
                Weekly Net Revenue
              </h2>
              <p className="text-[12px] text-ink-muted tabular-nums dark:text-[#A6947E]">
                13-week average {formatINRShort(avgWeekly)} · Peak {formatINRShort(maxRev)} · Low {formatINRShort(minRev)}
              </p>
            </div>
            <span className="text-[11px] font-medium uppercase tracking-[0.04em] text-ink-muted dark:text-[#A6947E]">
              INR (₹)
            </span>
          </div>

          <div className="relative mt-5 h-48">
            {/* Subtle horizontal reference lines */}
            <div className="pointer-events-none absolute inset-x-0 top-0 border-t border-dashed border-line dark:border-[#3A2E24]" />
            <div className="pointer-events-none absolute inset-x-0 top-1/2 border-t border-dashed border-line dark:border-[#3A2E24]" />
            <div className="pointer-events-none absolute inset-x-0 bottom-6 border-t border-line dark:border-[#3A2E24]" />

            <div className="relative flex h-full items-end gap-2 sm:gap-3 pb-6">
              {WEEKLY_REVENUE_SERIES.map((wk, idx) => {
                const pct = Math.max(10, Math.round((wk.revenue / maxRev) * 100))
                const isLatest = idx === WEEKLY_REVENUE_SERIES.length - 1
                const isPeak = wk.revenue === maxRev
                return (
                  <div
                    key={wk.label}
                    className="flex-1 flex flex-col items-center justify-end h-full group"
                  >
                    <div
                      title={`${wk.label}: ${formatINR(wk.revenue)}`}
                      style={{ height: `${pct}%` }}
                      className={`w-full max-w-[30px] rounded-t-[2px] transition-colors ${
                        isPeak
                          ? 'bg-accent dark:bg-[#C89B6E]'
                          : isLatest
                            ? 'bg-ink dark:bg-[#F2EADF]'
                            : 'bg-[#D6C6B2] group-hover:bg-accent/70 dark:bg-[#4D3D2F] dark:group-hover:bg-[#C89B6E]'
                      }`}
                    />
                  </div>
                )
              })}
            </div>

            <div className="flex gap-2 sm:gap-3 -mt-5">
              {WEEKLY_REVENUE_SERIES.map((wk) => (
                <span
                  key={wk.label}
                  className="flex-1 text-center text-[10px] text-ink-muted tabular-nums dark:text-[#95826D]"
                >
                  {wk.label.replace('Wk ', 'W')}
                </span>
              ))}
            </div>
          </div>
        </section>

        <section className="surface-card lg:col-span-4 flex flex-col justify-between p-5">
          <div>
            <div className="flex items-baseline justify-between pb-3 border-b border-line dark:border-[#3A2E24]">
              <h2 className="text-[14.5px] font-medium text-ink dark:text-[#F2EADF]">
                Inventory Health
              </h2>
              <span className="text-[12px] text-ink-muted tabular-nums dark:text-[#A6947E]">
                {totalCount} SKUs
              </span>
            </div>

            {/* Stacked proportion bar */}
            <div className="mt-4 flex h-2.5 w-full overflow-hidden rounded-[3px] bg-well dark:bg-[#2E241C]">
              <div
                style={{ width: `${(riskCount / totalCount) * 100}%` }}
                className="bg-danger"
                title={`Stockout risk: ${riskCount}`}
              />
              <div
                style={{ width: `${(healthyCount / totalCount) * 100}%` }}
                className="bg-accent dark:bg-[#C89B6E]"
                title={`Healthy: ${healthyCount}`}
              />
              <div
                style={{ width: `${(slowCount / totalCount) * 100}%` }}
                className="bg-warn/80"
                title={`Slow-moving: ${slowCount}`}
              />
            </div>

            <dl className="mt-4 divide-y divide-line text-[13px] dark:divide-[#352A21]">
              <div className="flex items-center justify-between py-2.5">
                <dt className="flex items-center gap-2 text-ink-secondary dark:text-[#CFC0AD]">
                  <span className="h-2 w-2 rounded-full bg-danger" />
                  Stockout risk
                </dt>
                <dd className="font-semibold text-ink tabular-nums dark:text-[#F2EADF]">{riskCount}</dd>
              </div>
              <div className="flex items-center justify-between py-2.5">
                <dt className="flex items-center gap-2 text-ink-secondary dark:text-[#CFC0AD]">
                  <span className="h-2 w-2 rounded-full bg-accent dark:bg-[#C89B6E]" />
                  Healthy cover
                </dt>
                <dd className="font-semibold text-ink tabular-nums dark:text-[#F2EADF]">{healthyCount}</dd>
              </div>
              <div className="flex items-center justify-between py-2.5">
                <dt className="flex items-center gap-2 text-ink-secondary dark:text-[#CFC0AD]">
                  <span className="h-2 w-2 rounded-full bg-warn" />
                  Slow-moving (&gt;30d)
                </dt>
                <dd className="font-semibold text-ink tabular-nums dark:text-[#F2EADF]">{slowCount}</dd>
              </div>
            </dl>
          </div>

          <button
            type="button"
            onClick={() => onNavigate('inventory')}
            className="mt-4 inline-flex items-center justify-between rounded-[5px] border border-line px-3 py-2 text-[12.5px] font-medium text-ink-secondary hover:border-line-strong hover:text-ink transition-colors cursor-pointer dark:border-[#3A2E24] dark:text-[#CFC0AD] dark:hover:text-[#F2EADF]"
          >
            <span>Inspect all stock levels</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </section>
      </div>

      {/* Top 3 Rule-Based Actions — Clean Numbered Ledger */}
      <section className="surface-card overflow-hidden">
        <div className="flex items-baseline justify-between px-4 py-3 bg-well/60 border-b border-line dark:bg-[#292019] dark:border-[#3A2E24]">
          <h2 className="text-[14.5px] font-medium text-ink dark:text-[#F2EADF]">
            Top 3 Priority Actions
          </h2>
          <span className="text-[11.5px] text-ink-muted dark:text-[#A6947E]">
            Rule-based from loaded data
          </span>
        </div>

        <ul className="divide-y divide-line dark:divide-[#352A21]">
          {topActions.map((act) => (
            <li
              key={act.product}
              className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between px-4 py-3.5 hover:bg-canvas/70 transition-colors dark:hover:bg-[#292019]"
            >
              <div className="flex items-start gap-3.5">
                <span className="font-mono text-[11.5px] text-ink-muted mt-0.5 tabular-nums dark:text-[#95826D]">
                  {act.index}
                </span>
                <div>
                  <div className="flex flex-wrap items-center gap-x-2.5 gap-y-0.5">
                    <span className="text-[13.5px] font-medium text-ink dark:text-[#F2EADF]">
                      {act.product}
                    </span>
                    <span className={`inline-flex items-center gap-1 text-[11.5px] font-medium ${act.textTone}`}>
                      <span className={`h-1.5 w-1.5 rounded-full ${act.dot}`} />
                      {act.urgency} · {act.category}
                    </span>
                  </div>
                  <p className="mt-0.5 text-[12.5px] text-ink-secondary dark:text-[#B6A48E]">
                    {act.problem}
                  </p>
                  <p className="mt-0.5 text-[11.5px] text-ink-muted tabular-nums dark:text-[#95826D]">
                    {act.numbers}
                  </p>
                </div>
              </div>

              <button
                type="button"
                onClick={() => onNavigate(act.goTo)}
                className="inline-flex items-center gap-1 text-[12.5px] font-medium text-accent hover:text-accent-hover transition-colors cursor-pointer shrink-0 pl-7 sm:pl-0 dark:text-[#D8B185] dark:hover:text-[#E5C7A4]"
              >
                <span>{act.action}</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}
