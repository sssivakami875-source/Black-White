// Integer-paise purchase allocation mirroring modules/purchase_planner.py.
// Guarantees spending NEVER exceeds available cash.

export const BUFFER_DAYS = 7
export const SLOW_MOVING_THRESHOLD = 30

export function formatINR(value) {
  const num = Number(value || 0)
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(num)
}

export function formatINRShort(value) {
  const num = Number(value || 0)
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(num)
}

function toPaise(amount) {
  return Math.round(Math.max(0, Number(amount) || 0) * 100)
}

function fromPaise(paise) {
  return Math.round(paise) / 100
}

function ceilNonNeg(val) {
  if (val <= 1e-9) return 0
  return Math.ceil(val - 1e-9)
}

export function enrichInventory(products) {
  return products.map((p) => {
    const cover = p.dailyDemand > 0 ? p.stock / p.dailyDemand : p.stock > 0 ? Infinity : 0
    const stockoutRisk = p.dailyDemand > 0 && cover <= p.leadTimeDays + 1e-9
    const slowMoving = cover > SLOW_MOVING_THRESHOLD
    const status = stockoutRisk ? 'Stockout Risk' : slowMoving ? 'Slow-Moving' : 'Healthy'
    return { ...p, cover, stockoutRisk, slowMoving, status }
  })
}

export function computeStuckRecovery(enrichedProducts, recoveryInputs) {
  const slowItems = enrichedProducts.filter((p) => p.slowMoving)
  let totalRecoveredPaise = 0
  let totalPnlPaise = 0

  const rows = slowItems.map((p) => {
    const input = recoveryInputs[p.id] || { units: 0, discount: 0 }
    const units = Math.min(Math.max(0, Math.floor(Number(input.units) || 0)), p.stock)
    const discount = Math.min(Math.max(0, Number(input.discount) || 0), 100)
    const effSell = p.sellingPrice * (1 - discount / 100)
    const recPaise = toPaise(units * effSell)
    const costPaise = toPaise(units * p.purchaseCost)
    const pnlPaise = recPaise - costPaise
    totalRecoveredPaise += recPaise
    totalPnlPaise += pnlPaise
    return {
      ...p,
      unitsToSell: units,
      discountPct: discount,
      effSellPrice: effSell,
      recoveredCash: fromPaise(recPaise),
      estCost: fromPaise(costPaise),
      profitOrLoss: fromPaise(pnlPaise),
    }
  })

  return {
    rows,
    totalRecovered: fromPaise(totalRecoveredPaise),
    totalPnl: fromPaise(totalPnlPaise),
  }
}

export function buildPurchasePlan({
  products,
  cashBudget,
  customCosts = {},
  recoveredCash = 0,
  includeRecovered = false,
  isSimulated = true,
  asOfDate = '2026-12-28',
}) {
  const enriched = enrichInventory(products)
  const basePaise = toPaise(cashBudget)
  const recPaise = includeRecovered ? toPaise(recoveredCash) : 0
  const effectivePaise = basePaise + recPaise

  const items = enriched.map((p) => {
    const rawCost = customCosts[p.id] !== undefined ? Number(customCosts[p.id]) : p.purchaseCost
    const validCost = Number.isFinite(rawCost) && rawCost > 0
    const pricePaise = validCost ? toPaise(rawCost) : 0
    const ltNeed = p.slowMoving ? 0 : ceilNonNeg(p.dailyDemand * p.leadTimeDays - p.stock)
    const totalNeed = p.slowMoving
      ? 0
      : ceilNonNeg(p.dailyDemand * (p.leadTimeDays + BUFFER_DAYS) - p.stock)
    return {
      ...p,
      pricePaise,
      purchaseCostUsed: validCost ? fromPaise(pricePaise) : null,
      costMissing: !validCost,
      ltNeed: Math.min(ltNeed, totalNeed),
      unitsNeeded: totalNeed,
      buyP1: 0,
      buyP2: 0,
    }
  })

  let remaining = effectivePaise

  // Pass 1: Urgent (cover <= lead time), lowest cover first, up to lead-time gap
  items
    .filter((d) => !d.slowMoving && !d.costMissing && d.stockoutRisk && d.ltNeed > 0)
    .sort((a, b) => a.cover - b.cover || a.name.localeCompare(b.name))
    .forEach((d) => {
      const affordable = Math.floor(remaining / d.pricePaise)
      const qty = Math.min(d.ltNeed, Math.max(0, affordable))
      d.buyP1 = qty
      remaining -= qty * d.pricePaise
    })

  // Pass 2: Remaining needs, lowest cover first
  items
    .filter((d) => !d.slowMoving && !d.costMissing && d.unitsNeeded - d.buyP1 > 0)
    .sort((a, b) => a.cover - b.cover || a.name.localeCompare(b.name))
    .forEach((d) => {
      const needLeft = d.unitsNeeded - d.buyP1
      const affordable = Math.floor(remaining / d.pricePaise)
      const qty = Math.min(needLeft, Math.max(0, affordable))
      d.buyP2 = qty
      remaining -= qty * d.pricePaise
    })

  let totalNeededPaise = 0
  let totalSpentPaise = 0

  const rows = items.map((d) => {
    const buyQty = d.buyP1 + d.buyP2
    const waitingQty = d.unitsNeeded - buyQty
    const spendPaise = buyQty * d.pricePaise
    const waitPaise = waitingQty * d.pricePaise
    const needPaise = d.unitsNeeded * d.pricePaise
    totalNeededPaise += needPaise
    totalSpentPaise += spendPaise

    const coverStr = Number.isFinite(d.cover) ? `${d.cover.toFixed(1)} d` : '∞'
    let priority = 'No Need'
    let reason = `Stock covers lead time + ${BUFFER_DAYS} d (${coverStr}).`

    if (d.slowMoving) {
      priority = 'Skipped'
      reason = `Slow-moving (${coverStr} cover > 30 d) — skipped to avoid tying up cash.`
    } else if (d.costMissing) {
      priority = 'Missing Cost'
      reason = 'Enter actual supplier cost before allocating budget.'
    } else if (d.unitsNeeded === 0) {
      priority = 'No Need'
    } else if (d.stockoutRisk && waitingQty === 0) {
      priority = 'Urgent'
      reason = `Cover ${coverStr} ≤ ${d.leadTimeDays} d LT — fully funded up to LT + ${BUFFER_DAYS} d.`
    } else if (d.stockoutRisk && buyQty > 0) {
      priority = 'Urgent (Partial)'
      reason =
        d.buyP1 < d.ltNeed
          ? `Cover ${coverStr} ≤ ${d.leadTimeDays} d LT — max affordable toward LT gap; ${waitingQty} wait.`
          : `Cover ${coverStr} ≤ ${d.leadTimeDays} d LT — covered LT gap first; ${waitingQty} buffer units wait.`
    } else if (d.stockoutRisk) {
      priority = 'Urgent (Unfunded)'
      reason = `Cover ${coverStr} ≤ ${d.leadTimeDays} d LT — budget below 1 unit (${formatINR(d.purchaseCostUsed)}).`
    } else if (waitingQty === 0) {
      priority = 'Next'
      reason = `Below LT + ${BUFFER_DAYS} d target (${coverStr} cover) — fully funded.`
    } else if (buyQty > 0) {
      priority = 'Next (Partial)'
      reason = `Funded ${buyQty} of ${d.unitsNeeded} needed with remaining cash; ${waitingQty} wait.`
    } else {
      priority = 'Waiting'
      reason = `Waits — cash used on lower-cover items (needs ${formatINR(fromPaise(waitPaise))}).`
    }

    return {
      ...d,
      coverStr,
      buyQty,
      waitingQty,
      spend: fromPaise(spendPaise),
      waitingCost: fromPaise(waitPaise),
      priority,
      reason,
    }
  })

  const buyingList = rows.filter((r) => r.buyQty > 0).sort((a, b) => a.cover - b.cover)
  const waitingList = rows.filter((r) => r.waitingQty > 0).sort((a, b) => a.cover - b.cover)
  const skippedList = rows.filter((r) => r.slowMoving).sort((a, b) => b.cover - a.cover)
  const cashLeftPaise = effectivePaise - totalSpentPaise
  const shortfallPaise = Math.max(0, totalNeededPaise - effectivePaise)

  const orderLines = [
    `SmartStock AI — Draft Supplier Order${isSimulated ? ' [SIMULATED DEMO DATA]' : ''}`,
    `Stock as of: ${asOfDate} (Recommended plan based on estimates)`,
    '------------------------------------------------------------',
    ...(buyingList.length === 0
      ? ['No items fit in the current budget.']
      : buyingList.map(
          (r, i) =>
            `${i + 1}. ${r.name} — Qty: ${r.buyQty} | Cost: ${formatINR(r.purchaseCostUsed)} | Total: ${formatINR(r.spend)}`
        )),
    '------------------------------------------------------------',
    `Total Units: ${buyingList.reduce((acc, r) => acc + r.buyQty, 0)}`,
    `Order Total: ${formatINR(fromPaise(totalSpentPaise))}`,
    `Cash Left  : ${formatINR(fromPaise(cashLeftPaise))}`,
  ]

  return {
    effectiveBudget: fromPaise(effectivePaise),
    baseBudget: fromPaise(basePaise),
    recoveredCash: fromPaise(recPaise),
    totalNeeded: fromPaise(totalNeededPaise),
    shortfall: fromPaise(shortfallPaise),
    amountSpent: fromPaise(totalSpentPaise),
    cashLeft: fromPaise(cashLeftPaise),
    buyingList,
    waitingList,
    skippedList,
    supplierOrderText: orderLines.join('\n'),
  }
}

