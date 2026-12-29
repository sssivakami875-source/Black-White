import { useMemo, useState } from 'react'
import { Copy, Check, Download } from 'lucide-react'
import { PRODUCTS, DATASET_META } from '../data/mockData'
import {
  enrichInventory,
  computeStuckRecovery,
  buildPurchasePlan,
  formatINR,
  formatINRShort,
} from '../utils/planner'

const PRESET_BUDGETS = [0, 1000, 10000, 15000, 25000]

function StatusDot({ priority }) {
  if (priority.startsWith('Urgent')) {
    return (
      <span className="inline-flex items-center gap-1.5 text-[11.5px] font-medium text-danger dark:text-[#F97066] whitespace-nowrap">
        <span className="h-1.5 w-1.5 rounded-full bg-danger dark:bg-[#F97066]" />
        {priority}
      </span>
    )
  }
  if (priority.startsWith('Next')) {
    return (
      <span className="inline-flex items-center gap-1.5 text-[11.5px] font-medium text-accent dark:text-[#D8B185] whitespace-nowrap">
        <span className="h-1.5 w-1.5 rounded-full bg-accent dark:bg-[#D8B185]" />
        {priority}
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1.5 text-[11.5px] font-medium text-ink-muted dark:text-[#A6947E] whitespace-nowrap">
      <span className="h-1.5 w-1.5 rounded-full bg-line-strong dark:bg-[#6E5A47]" />
      {priority}
    </span>
  )
}

export default function PurchasePlanner() {
  const [cashBudget, setCashBudget] = useState(10000)
  const [recoveryInputs, setRecoveryInputs] = useState({})
  const [includeRecovered, setIncludeRecovered] = useState(false)
  const [customCosts, setCustomCosts] = useState({})
  const [copied, setCopied] = useState(false)

  const enriched = useMemo(() => enrichInventory(PRODUCTS), [])

  const recovery = useMemo(
    () => computeStuckRecovery(enriched, recoveryInputs),
    [enriched, recoveryInputs]
  )

  const plan = useMemo(
    () =>
      buildPurchasePlan({
        products: PRODUCTS,
        cashBudget,
        customCosts,
        recoveredCash: recovery.totalRecovered,
        includeRecovered,
        isSimulated: DATASET_META.isSimulated,
        asOfDate: DATASET_META.asOfDate,
      }),
    [cashBudget, customCosts, recovery.totalRecovered, includeRecovered]
  )

  const handleCopyOrder = async () => {
    try {
      await navigator.clipboard.writeText(plan.supplierOrderText)
      setCopied(true)
      setTimeout(() => setCopied(false), 2200)
    } catch {
      const textarea = document.createElement('textarea')
      textarea.value = plan.supplierOrderText
      document.body.appendChild(textarea)
      textarea.select()
      document.execCommand('copy')
      document.body.removeChild(textarea)
      setCopied(true)
      setTimeout(() => setCopied(false), 2200)
    }
  }

  const handleDownloadOrder = () => {
    const blob = new Blob([plan.supplierOrderText], { type: 'text/plain;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'smartstock_supplier_order.txt'
    a.click()
    URL.revokeObjectURL(url)
  }

  const updateRecovery = (id, field, val) => {
    setRecoveryInputs((prev) => ({
      ...prev,
      [id]: { ...(prev[id] || { units: 0, discount: 0 }), [field]: val },
    }))
  }

  const spendPct =
    plan.effectiveBudget > 0
      ? Math.min(100, Math.round((plan.amountSpent / plan.effectiveBudget) * 100))
      : 0
  const totalBuyUnits = plan.buyingList.reduce((acc, r) => acc + r.buyQty, 0)
  const poRef = `PO-DRAFT-${DATASET_META.asOfDate.replaceAll('-', '')}`

  return (
    <div className="space-y-6">
      {/* Page Title Bar — restrained, practical */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between border-b border-line pb-4 dark:border-[#352A21]">
        <div>
          <h1 className="text-[22px] font-semibold tracking-[-0.02em] text-ink dark:text-[#F2EADF]">
            Smart Purchase Planner
          </h1>
          <p className="mt-0.5 text-[13px] text-ink-secondary dark:text-[#B6A48E]">
            Recommended plan based on estimates (not optimal guaranteed) · Stock as of{' '}
            <span className="tabular-nums">{DATASET_META.asOfDate}</span> ·{' '}
            <span className="text-warn dark:text-[#E5A952]">Simulated demo data</span>
          </p>
        </div>

        <button
          type="button"
          onClick={handleCopyOrder}
          className="inline-flex items-center justify-center gap-2 rounded-[5px] bg-accent px-3.5 py-2 text-[13px] font-medium text-white hover:bg-accent-hover transition-colors cursor-pointer shrink-0 dark:bg-[#9C6B3F] dark:hover:bg-[#845832]"
        >
          {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
          <span>{copied ? 'Order copied' : 'Copy supplier order'}</span>
        </button>
      </div>

      {/* Budget Overview Ledger Strip — clean white surface with hairline columns */}
      <section className="surface-card overflow-hidden">
        <div className="grid grid-cols-1 lg:grid-cols-12 divide-y lg:divide-y-0 lg:divide-x divide-line dark:divide-[#3A2E24]">
          {/* Input side */}
          <div className="lg:col-span-4 p-4 sm:px-5 bg-well/40 dark:bg-[#261E18]">
            <label
              htmlFor="cash-budget-input"
              className="block text-[11px] font-medium uppercase tracking-[0.05em] text-ink-muted dark:text-[#A6947E]"
            >
              Available Cash Budget
            </label>
            <div className="mt-2 relative flex items-center">
              <span className="pointer-events-none absolute left-3 text-[15px] font-medium text-ink-muted dark:text-[#A6947E]">
                ₹
              </span>
              <input
                id="cash-budget-input"
                type="number"
                min="0"
                step="500"
                value={cashBudget}
                onChange={(e) => setCashBudget(Math.max(0, Number(e.target.value) || 0))}
                className="w-full rounded-[5px] border border-line-strong bg-surface py-1.5 pl-7 pr-3 text-[18px] font-semibold text-ink tabular-nums focus:border-accent dark:border-[#4D3E31] dark:bg-[#17120E] dark:text-[#F2EADF]"
              />
            </div>
            <div className="mt-2.5 flex flex-wrap gap-1.5">
              {PRESET_BUDGETS.map((amt) => {
                const active = Number(cashBudget) === amt
                return (
                  <button
                    key={amt}
                    type="button"
                    onClick={() => setCashBudget(amt)}
                    className={`rounded-[4px] border px-2 py-0.5 text-[11px] font-medium tabular-nums transition-colors cursor-pointer ${
                      active
                        ? 'border-accent bg-accent-soft text-accent dark:border-[#C89B6E] dark:bg-[#36271A] dark:text-[#D8B185]'
                        : 'border-line bg-surface text-ink-secondary hover:border-line-strong hover:text-ink dark:border-[#3A2E24] dark:bg-[#211A14] dark:text-[#B6A48E] dark:hover:text-[#F2EADF]'
                    }`}
                  >
                    {formatINRShort(amt)}
                  </button>
                )
              })}
            </div>
          </div>

          {/* 4 hairline numeric cells */}
          <div className="lg:col-span-8 flex flex-col justify-between">
            <div className="grid grid-cols-2 sm:grid-cols-4 divide-y sm:divide-y-0 divide-x divide-line dark:divide-[#3A2E24] flex-1">
              <div className="p-4 sm:px-5">
                <p className="text-[11px] font-medium uppercase tracking-[0.05em] text-ink-muted dark:text-[#A6947E]">
                  Total Needed
                </p>
                <p className="mt-1.5 text-[19px] font-semibold tracking-[-0.015em] text-ink tabular-nums dark:text-[#F2EADF]">
                  {formatINRShort(plan.totalNeeded)}
                </p>
                <p className="mt-0.5 text-[11.5px] text-ink-muted dark:text-[#95826D]">
                  LT + 7d demand
                </p>
              </div>

              <div className="p-4 sm:px-5">
                <p className="text-[11px] font-medium uppercase tracking-[0.05em] text-ink-muted dark:text-[#A6947E]">
                  Shortfall
                </p>
                <p
                  className={`mt-1.5 text-[19px] font-semibold tracking-[-0.015em] tabular-nums ${
                    plan.shortfall > 0
                      ? 'text-danger dark:text-[#F97066]'
                      : 'text-ink dark:text-[#F2EADF]'
                  }`}
                >
                  {formatINRShort(plan.shortfall)}
                </p>
                <p className="mt-0.5 text-[11.5px] text-ink-muted dark:text-[#95826D]">
                  {plan.waitingList.length} item(s) waiting
                </p>
              </div>

              <div className="p-4 sm:px-5">
                <p className="text-[11px] font-medium uppercase tracking-[0.05em] text-ink-muted dark:text-[#A6947E]">
                  Allocated
                </p>
                <p className="mt-1.5 text-[19px] font-semibold tracking-[-0.015em] text-accent tabular-nums dark:text-[#D8B185]">
                  {formatINR(plan.amountSpent)}
                </p>
                <p className="mt-0.5 text-[11.5px] text-ink-muted tabular-nums dark:text-[#95826D]">
                  {totalBuyUnits} unit(s) · {spendPct}%
                </p>
              </div>

              <div className="p-4 sm:px-5">
                <p className="text-[11px] font-medium uppercase tracking-[0.05em] text-ink-muted dark:text-[#A6947E]">
                  Cash Left
                </p>
                <p className="mt-1.5 text-[19px] font-semibold tracking-[-0.015em] text-ink tabular-nums dark:text-[#F2EADF]">
                  {formatINR(plan.cashLeft)}
                </p>
                <p className="mt-0.5 text-[11.5px] text-ink-muted tabular-nums dark:text-[#95826D]">
                  Cap {formatINR(plan.effectiveBudget)}
                </p>
              </div>
            </div>

            {/* Thin utilization rule */}
            <div className="h-[3px] w-full bg-well dark:bg-[#2E241C]">
              <div
                className="h-full bg-accent transition-all duration-200 dark:bg-[#C89B6E]"
                style={{ width: `${spendPct}%` }}
              />
            </div>
          </div>
        </div>
      </section>

      {/* Main Split: Operational Ledgers (left) + Business PO Document (right) */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12 items-start">
        <div className="xl:col-span-7 space-y-6">
          {/* BUY FIRST — Real Procurement Order Table */}
          <section className="surface-card overflow-hidden">
            <div className="flex items-baseline justify-between px-4 py-3 border-b border-line dark:border-[#3A2E24]">
              <div className="flex items-baseline gap-2.5">
                <h2 className="text-[14.5px] font-medium text-ink dark:text-[#F2EADF]">
                  Buy First
                </h2>
                <span className="text-[12px] text-ink-muted tabular-nums dark:text-[#A6947E]">
                  {plan.buyingList.length} item(s)
                </span>
              </div>
              <span className="text-[11.5px] text-ink-muted dark:text-[#A6947E]">
                Ordered by lowest days of cover
              </span>
            </div>

            {plan.buyingList.length === 0 ? (
              <div className="px-4 py-8 text-center text-[13px] text-ink-secondary dark:text-[#B6A48E]">
                No whole units fit within {formatINR(plan.effectiveBudget)}. Raise the budget or add recovered cash below.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="bg-well/70 border-b border-line text-[11px] font-medium uppercase tracking-[0.04em] text-ink-muted dark:bg-[#292019] dark:border-[#3A2E24] dark:text-[#A6947E]">
                      <th className="py-2 pl-4 pr-3">Product &amp; Reason</th>
                      <th className="py-2 px-2 text-right">Cover</th>
                      <th className="py-2 px-2 text-right">Qty</th>
                      <th className="py-2 px-2 text-right">Cost / unit</th>
                      <th className="py-2 pl-2 pr-4 text-right">Line Total</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line dark:divide-[#352A21]">
                    {plan.buyingList.map((item) => (
                      <tr
                        key={item.id}
                        className="hover:bg-canvas/80 transition-colors dark:hover:bg-[#292019]"
                      >
                        <td className="py-3 pl-4 pr-3 align-top">
                          <div className="flex flex-wrap items-center gap-x-2.5 gap-y-0.5">
                            <span className="text-[13.5px] font-medium text-ink dark:text-[#F2EADF]">
                              {item.name}
                            </span>
                            <StatusDot priority={item.priority} />
                          </div>
                          <p className="mt-0.5 text-[12px] text-ink-secondary dark:text-[#B6A48E]">
                            {item.reason}
                          </p>
                          <p className="mt-0.5 text-[11px] text-ink-muted tabular-nums dark:text-[#95826D]">
                            {item.id} · Stock {item.stock} · LT {item.leadTimeDays}d · {item.costSource}
                          </p>
                        </td>
                        <td className="py-3 px-2 text-right align-top text-[12.5px] text-ink-secondary tabular-nums whitespace-nowrap dark:text-[#CFC0AD]">
                          {item.coverStr}
                        </td>
                        <td className="py-3 px-2 text-right align-top text-[13.5px] font-semibold text-accent tabular-nums whitespace-nowrap dark:text-[#D8B185]">
                          {item.buyQty}
                        </td>
                        <td className="py-3 px-2 text-right align-top">
                          <input
                            type="number"
                            min="1"
                            step="0.5"
                            value={customCosts[item.id] ?? item.purchaseCost}
                            onChange={(e) =>
                              setCustomCosts((prev) => ({ ...prev, [item.id]: e.target.value }))
                            }
                            aria-label={`Purchase cost for ${item.name}`}
                            className="w-[82px] rounded-[4px] border border-line-strong bg-surface px-1.5 py-0.5 text-right text-[12.5px] text-ink tabular-nums focus:border-accent dark:border-[#4D3E31] dark:bg-[#17120E] dark:text-[#F2EADF]"
                          />
                        </td>
                        <td className="py-3 pl-2 pr-4 text-right align-top text-[13px] font-medium text-ink tabular-nums whitespace-nowrap dark:text-[#F2EADF]">
                          {formatINR(item.spend)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                  <tfoot>
                    <tr className="bg-well/50 border-t border-line text-[12.5px] dark:bg-[#292019] dark:border-[#3A2E24]">
                      <td colSpan={2} className="py-2.5 pl-4 pr-3 font-medium text-ink-secondary dark:text-[#B6A48E]">
                        Allocated subtotal
                      </td>
                      <td className="py-2.5 px-2 text-right font-semibold text-ink tabular-nums dark:text-[#F2EADF]">
                        {totalBuyUnits}
                      </td>
                      <td />
                      <td className="py-2.5 pl-2 pr-4 text-right font-semibold text-ink tabular-nums dark:text-[#F2EADF]">
                        {formatINR(plan.amountSpent)}
                      </td>
                    </tr>
                  </tfoot>
                </table>
              </div>
            )}
          </section>

          {/* WHAT MUST WAIT — Compact Deferred Queue */}
          <section className="surface-card overflow-hidden">
            <div className="flex items-baseline justify-between px-4 py-3 border-b border-line dark:border-[#3A2E24]">
              <div className="flex items-baseline gap-2.5">
                <h2 className="text-[14.5px] font-medium text-ink dark:text-[#F2EADF]">
                  What Must Wait
                </h2>
                <span className="text-[12px] text-ink-muted tabular-nums dark:text-[#A6947E]">
                  {plan.waitingList.length} deferred
                </span>
              </div>
              <span className="text-[11.5px] text-ink-muted tabular-nums dark:text-[#A6947E]">
                Shortfall: {formatINR(plan.shortfall)}
              </span>
            </div>

            {plan.waitingList.length === 0 ? (
              <div className="px-4 py-5 text-[13px] text-accent dark:text-[#D8B185]">
                All non-slow-moving items are fully funded in the current plan.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="bg-well/50 border-b border-line text-[11px] font-medium uppercase tracking-[0.04em] text-ink-muted dark:bg-[#292019] dark:border-[#3A2E24] dark:text-[#A6947E]">
                      <th className="py-2 pl-4 pr-3">Product</th>
                      <th className="py-2 px-2 text-right">Need</th>
                      <th className="py-2 px-2 text-right">Waiting</th>
                      <th className="py-2 pl-2 pr-4 text-right">Cost Needed</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line dark:divide-[#352A21]">
                    {plan.waitingList.map((item) => (
                      <tr key={item.id} className="hover:bg-canvas/70 dark:hover:bg-[#292019]">
                        <td className="py-2.5 pl-4 pr-3">
                          <p className="text-[13px] font-medium text-ink dark:text-[#F2EADF]">
                            {item.name}
                          </p>
                          <p className="text-[11.5px] text-ink-muted dark:text-[#A6947E]">
                            {item.reason}
                          </p>
                        </td>
                        <td className="py-2.5 px-2 text-right text-[12.5px] text-ink-secondary tabular-nums dark:text-[#B6A48E]">
                          {item.unitsNeeded}
                        </td>
                        <td className="py-2.5 px-2 text-right text-[12.5px] font-medium text-ink tabular-nums dark:text-[#F2EADF]">
                          {item.waitingQty}
                        </td>
                        <td className="py-2.5 pl-2 pr-4 text-right text-[12.5px] font-medium text-ink-secondary tabular-nums whitespace-nowrap dark:text-[#CFC0AD]">
                          {formatINR(item.waitingCost)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>

        {/* Right Column: Authentic Business Purchase Order Document */}
        <aside className="xl:col-span-5 xl:sticky xl:top-6">
          <div className="surface-card overflow-hidden">
            {/* Document toolbar */}
            <div className="flex items-center justify-between px-4 py-2.5 bg-well/70 border-b border-line dark:bg-[#292019] dark:border-[#3A2E24]">
              <span className="text-[11.5px] font-medium uppercase tracking-[0.05em] text-ink-secondary dark:text-[#CFC0AD]">
                Supplier Order Preview
              </span>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={handleCopyOrder}
                  className="inline-flex items-center gap-1.5 rounded-[4px] border border-line-strong bg-surface px-2.5 py-1 text-[12px] font-medium text-ink hover:border-accent hover:text-accent transition-colors cursor-pointer dark:border-[#4D3E31] dark:bg-[#211A14] dark:text-[#F2EADF] dark:hover:border-[#C89B6E] dark:hover:text-[#D8B185]"
                >
                  {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                  <span>{copied ? 'Copied' : 'Copy'}</span>
                </button>
                <button
                  type="button"
                  onClick={handleDownloadOrder}
                  className="inline-flex items-center gap-1.5 rounded-[4px] border border-line-strong bg-surface px-2.5 py-1 text-[12px] font-medium text-ink hover:border-line-strong hover:bg-well transition-colors cursor-pointer dark:border-[#4D3E31] dark:bg-[#211A14] dark:text-[#F2EADF] dark:hover:bg-[#2E241C]"
                >
                  <Download className="h-3.5 w-3.5" />
                  <span>.txt</span>
                </button>
              </div>
            </div>

            {/* Paper PO Body */}
            <div className="p-5 font-sans">
              <div className="flex items-start justify-between gap-4 pb-3 border-b-2 border-ink dark:border-[#F2EADF]">
                <div>
                  <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-ink-muted dark:text-[#A6947E]">
                    Draft Purchase Order
                  </p>
                  <p className="mt-0.5 text-[15px] font-semibold text-ink dark:text-[#F2EADF]">
                    SmartStock AI
                  </p>
                </div>
                <div className="text-right text-[11.5px] font-mono text-ink-secondary tabular-nums dark:text-[#B6A48E]">
                  <p className="font-medium text-ink dark:text-[#F2EADF]">{poRef}</p>
                  <p>As of {DATASET_META.asOfDate}</p>
                </div>
              </div>

              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[11.5px] text-ink-muted dark:text-[#A6947E]">
                <span>Status: <strong className="font-medium text-ink dark:text-[#F2EADF]">Draft (Estimated)</strong></span>
                {DATASET_META.isSimulated && (
                  <span className="text-warn dark:text-[#E5A952]">Simulated demo data</span>
                )}
              </div>

              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-left border-collapse font-mono text-[11.5px]">
                  <thead>
                    <tr className="border-y border-line text-[10.5px] uppercase tracking-[0.04em] text-ink-muted dark:border-[#3A2E24] dark:text-[#A6947E]">
                      <th className="py-1.5 pr-2 font-medium">#</th>
                      <th className="py-1.5 pr-2 font-medium">Item</th>
                      <th className="py-1.5 px-2 text-right font-medium">Qty</th>
                      <th className="py-1.5 px-2 text-right font-medium">Rate</th>
                      <th className="py-1.5 pl-2 text-right font-medium">Amount</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line/70 dark:divide-[#352A21]">
                    {plan.buyingList.length === 0 ? (
                      <tr>
                        <td colSpan={5} className="py-6 text-center font-sans text-[12.5px] text-ink-muted">
                          No items allocated for the current budget.
                        </td>
                      </tr>
                    ) : (
                      plan.buyingList.map((item, idx) => (
                        <tr key={item.id}>
                          <td className="py-2 pr-2 text-ink-muted tabular-nums">{idx + 1}</td>
                          <td className="py-2 pr-2 text-ink dark:text-[#F2EADF] font-sans text-[12px]">
                            {item.name}
                          </td>
                          <td className="py-2 px-2 text-right tabular-nums text-ink dark:text-[#F2EADF]">
                            {item.buyQty}
                          </td>
                          <td className="py-2 px-2 text-right tabular-nums text-ink-secondary dark:text-[#B6A48E]">
                            {item.purchaseCostUsed.toFixed(2)}
                          </td>
                          <td className="py-2 pl-2 text-right tabular-nums font-medium text-ink dark:text-[#F2EADF]">
                            {item.spend.toFixed(2)}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>

              <div className="mt-4 pt-3 border-t border-ink/20 space-y-1.5 text-[12.5px] dark:border-[#4D3E31]">
                <div className="flex justify-between text-ink-secondary dark:text-[#B6A48E]">
                  <span>Total units</span>
                  <span className="font-mono tabular-nums">{totalBuyUnits}</span>
                </div>
                <div className="flex justify-between text-ink-secondary dark:text-[#B6A48E]">
                  <span>Budget cash remaining</span>
                  <span className="font-mono tabular-nums">{formatINR(plan.cashLeft)}</span>
                </div>
                <div className="flex justify-between pt-2 border-t border-line text-[14px] font-semibold text-ink dark:border-[#3A2E24] dark:text-[#F2EADF]">
                  <span>Estimated Order Total</span>
                  <span className="font-mono tabular-nums">{formatINR(plan.amountSpent)}</span>
                </div>
              </div>

              <p className="mt-4 pt-3 border-t border-dashed border-line text-[11px] leading-relaxed text-ink-muted dark:border-[#3A2E24] dark:text-[#95826D]">
                Confirm final supplier rates, GST, and batch availability before dispatching this order.
                Copy button copies a plain-text version suitable for WhatsApp or email.
              </p>
            </div>
          </div>
        </aside>
      </div>

      {/* Unlock Stuck Money — Practical Working-Capital Worksheet */}
      <section className="surface-card overflow-hidden">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between px-4 py-3 bg-well/60 border-b border-line dark:bg-[#292019] dark:border-[#3A2E24]">
          <div>
            <h2 className="text-[14.5px] font-medium text-ink dark:text-[#F2EADF]">
              Unlock Stuck Money — Slow-Moving Clearance Worksheet
            </h2>
            <p className="text-[12px] text-ink-secondary dark:text-[#B6A48E]">
              Items with over 30 days of cover are excluded from purchasing. Model cash recovered from discounts here.
            </p>
          </div>
          <div className="text-left sm:text-right shrink-0 tabular-nums">
            <span className="text-[11px] uppercase tracking-[0.04em] text-ink-muted block dark:text-[#A6947E]">
              Estimated Recovery
            </span>
            <span className="text-[16px] font-semibold text-ink dark:text-[#F2EADF]">
              {formatINR(recovery.totalRecovered)}
            </span>
            <span
              className={`ml-2 text-[12px] font-medium ${
                recovery.totalPnl < 0 ? 'text-danger dark:text-[#F97066]' : 'text-accent dark:text-[#D8B185]'
              }`}
            >
              (P/L {recovery.totalPnl >= 0 ? '+' : ''}
              {formatINR(recovery.totalPnl)})
            </span>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-line text-[11px] font-medium uppercase tracking-[0.04em] text-ink-muted dark:border-[#3A2E24] dark:text-[#A6947E]">
                <th className="py-2 pl-4 pr-3">Product</th>
                <th className="py-2 px-2 text-right">Stock</th>
                <th className="py-2 px-2 text-right">Cover</th>
                <th className="py-2 px-2 text-right">Sell (₹)</th>
                <th className="py-2 px-2 text-right">Units to Sell</th>
                <th className="py-2 px-2 text-right">Discount %</th>
                <th className="py-2 px-2 text-right">Est. Cash</th>
                <th className="py-2 pl-2 pr-4 text-right">Est. P/L</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line dark:divide-[#352A21]">
              {recovery.rows.map((item) => (
                <tr key={item.id} className="hover:bg-canvas/70 dark:hover:bg-[#292019]">
                  <td className="py-2.5 pl-4 pr-3 text-[13px] font-medium text-ink dark:text-[#F2EADF]">
                    {item.name}
                  </td>
                  <td className="py-2.5 px-2 text-right text-[12.5px] text-ink-secondary tabular-nums dark:text-[#B6A48E]">
                    {item.stock}
                  </td>
                  <td className="py-2.5 px-2 text-right text-[12.5px] text-warn tabular-nums whitespace-nowrap dark:text-[#E5A952]">
                    {item.cover.toFixed(0)} d
                  </td>
                  <td className="py-2.5 px-2 text-right text-[12.5px] text-ink-secondary tabular-nums dark:text-[#B6A48E]">
                    {item.sellingPrice.toFixed(2)}
                  </td>
                  <td className="py-2.5 px-2 text-right">
                    <input
                      type="number"
                      min="0"
                      max={item.stock}
                      value={recoveryInputs[item.id]?.units ?? 0}
                      onChange={(e) => updateRecovery(item.id, 'units', e.target.value)}
                      aria-label={`Units to sell for ${item.name}`}
                      className="w-[70px] rounded-[4px] border border-line-strong bg-surface px-1.5 py-0.5 text-right text-[12.5px] text-ink tabular-nums focus:border-accent dark:border-[#4D3E31] dark:bg-[#17120E] dark:text-[#F2EADF]"
                    />
                  </td>
                  <td className="py-2.5 px-2 text-right">
                    <input
                      type="number"
                      min="0"
                      max="100"
                      step="1"
                      value={recoveryInputs[item.id]?.discount ?? 0}
                      onChange={(e) => updateRecovery(item.id, 'discount', e.target.value)}
                      aria-label={`Discount percent for ${item.name}`}
                      className="w-[66px] rounded-[4px] border border-line-strong bg-surface px-1.5 py-0.5 text-right text-[12.5px] text-ink tabular-nums focus:border-accent dark:border-[#4D3E31] dark:bg-[#17120E] dark:text-[#F2EADF]"
                    />
                  </td>
                  <td className="py-2.5 px-2 text-right text-[12.5px] font-medium text-ink tabular-nums whitespace-nowrap dark:text-[#F2EADF]">
                    {formatINR(item.recoveredCash)}
                  </td>
                  <td
                    className={`py-2.5 pl-2 pr-4 text-right text-[12.5px] font-medium tabular-nums whitespace-nowrap ${
                      item.profitOrLoss < 0
                        ? 'text-danger dark:text-[#F97066]'
                        : item.profitOrLoss > 0
                          ? 'text-accent dark:text-[#D8B185]'
                          : 'text-ink-muted dark:text-[#A6947E]'
                    }`}
                  >
                    {item.profitOrLoss >= 0 ? '+' : ''}
                    {formatINR(item.profitOrLoss)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="px-4 py-3 border-t border-line bg-canvas/60 flex flex-wrap items-center justify-between gap-3 dark:border-[#3A2E24] dark:bg-[#261E18]">
          <label className="inline-flex items-center gap-2 text-[13px] text-ink cursor-pointer dark:text-[#F2EADF]">
            <input
              type="checkbox"
              checked={includeRecovered}
              onChange={(e) => setIncludeRecovered(e.target.checked)}
              className="h-3.5 w-3.5 rounded-[3px] accent-accent"
            />
            <span>
              Include recovered cash ({formatINR(recovery.totalRecovered)}) in available budget
            </span>
          </label>
          <span className="text-[11.5px] text-ink-muted dark:text-[#A6947E]">
            Formula: min(units, stock) × selling price × (1 − discount)
          </span>
        </div>
      </section>
    </div>
  )
}
