import { useState } from 'react'
import {
  ShoppingCart,
  LayoutGrid,
  BarChart3,
  Package,
  Activity,
  MessageSquare,
  Upload,
  Sun,
  Moon,
  Menu,
  X,
} from 'lucide-react'

export const NAV_ITEMS = [
  { id: 'planner', label: 'Purchase Planner', shortLabel: 'Plan', group: 'Operations', icon: ShoppingCart },
  { id: 'overview', label: 'Overview', shortLabel: 'Home', group: 'Operations', icon: LayoutGrid },
  { id: 'inventory', label: 'Inventory', shortLabel: 'Stock', group: 'Operations', icon: Package },
  { id: 'sales', label: 'Sales & Customers', shortLabel: 'Sales', group: 'Insights', icon: BarChart3 },
  { id: 'forecast', label: 'Forecast', shortLabel: 'Forecast', group: 'Insights', icon: Activity },
  { id: 'ask', label: 'Ask SmartStock', shortLabel: 'Ask', group: 'Workspace', icon: MessageSquare },
  { id: 'data', label: 'Data Upload', shortLabel: 'Data', group: 'Workspace', icon: Upload },
]

const NAV_GROUPS = ['Operations', 'Insights', 'Workspace']

function BrandMark() {
  return (
    <div className="flex items-center gap-2">
      <svg
        width="18"
        height="18"
        viewBox="0 0 18 18"
        fill="none"
        aria-hidden="true"
        className="shrink-0"
      >
        <rect x="1.5" y="1.5" width="6.5" height="6.5" rx="1" className="fill-ink dark:fill-[#F2EADF]" />
        <rect x="10" y="1.5" width="6.5" height="6.5" rx="1" className="fill-accent dark:fill-[#C89B6E]" />
        <rect x="1.5" y="10" width="6.5" height="6.5" rx="1" className="fill-line-strong dark:fill-[#5A4839]" />
        <rect x="10" y="10" width="6.5" height="6.5" rx="1" className="fill-ink dark:fill-[#F2EADF]" />
      </svg>
      <div className="leading-none">
        <span className="text-[14px] font-semibold tracking-[-0.015em] text-ink dark:text-[#F2EADF]">
          SmartStock
        </span>
        <span className="ml-1 text-[11px] font-medium text-ink-muted dark:text-[#A6947E]">AI</span>
      </div>
    </div>
  )
}

function SidebarNavList({ activePage, onSelect }) {
  return (
    <div className="flex-1 overflow-y-auto px-2.5 py-3 space-y-5">
      {NAV_GROUPS.map((group) => {
        const items = NAV_ITEMS.filter((i) => i.group === group)
        return (
          <div key={group}>
            <p className="px-2.5 mb-1.5 text-[10.5px] font-medium uppercase tracking-[0.06em] text-ink-muted dark:text-[#95826D]">
              {group}
            </p>
            <ul className="space-y-0.5">
              {items.map((item) => {
                const Icon = item.icon
                const isActive = activePage === item.id
                return (
                  <li key={item.id}>
                    <button
                      type="button"
                      onClick={() => onSelect(item.id)}
                      className={`relative w-full flex items-center gap-2.5 rounded-[5px] px-2.5 py-1.5 text-[13px] transition-colors cursor-pointer ${
                        isActive
                          ? 'bg-accent-soft text-accent font-medium dark:bg-[#36271A] dark:text-[#D8B185]'
                          : 'text-ink-secondary hover:bg-well hover:text-ink font-normal dark:text-[#CFC0AD] dark:hover:bg-[#2E241C] dark:hover:text-[#F2EADF]'
                      }`}
                    >
                      {isActive && (
                        <span
                          aria-hidden="true"
                          className="absolute left-0 top-1.5 bottom-1.5 w-[2px] rounded-r bg-accent dark:bg-[#C89B6E]"
                        />
                      )}
                      <Icon
                        className={`h-[14px] w-[14px] shrink-0 stroke-[1.75] ${
                          isActive
                            ? 'text-accent dark:text-[#D8B185]'
                            : 'text-ink-muted dark:text-[#95826D]'
                        }`}
                      />
                      <span className="truncate">{item.label}</span>
                    </button>
                  </li>
                )
              })}
            </ul>
          </div>
        )
      })}
    </div>
  )
}

export default function Layout({ activePage, onNavigate, darkMode, onToggleDark, children }) {
  const [drawerOpen, setDrawerOpen] = useState(false)

  const handleNav = (id) => {
    onNavigate(id)
    setDrawerOpen(false)
  }

  return (
    <div className="min-h-screen bg-canvas text-ink transition-colors duration-150 dark:bg-[#17120E] dark:text-[#F2EADF]">
      {/* Desktop Fixed Quiet Sidebar */}
      <aside
        className="hidden lg:fixed lg:inset-y-0 lg:left-0 lg:z-30 lg:flex lg:w-[228px] lg:flex-col bg-surface border-r border-line dark:bg-[#1C1611] dark:border-[#352A21]"
        aria-label="Primary navigation"
      >
        <div className="flex h-13 items-center px-4 border-b border-line dark:border-[#352A21]">
          <BrandMark />
        </div>

        <SidebarNavList activePage={activePage} onSelect={handleNav} />

        <div className="border-t border-line px-3.5 py-3 space-y-2.5 dark:border-[#352A21]">
          <div className="flex items-start gap-2 text-[11px] leading-snug text-ink-muted dark:text-[#A6947E]">
            <span className="mt-1 h-1.5 w-1.5 rounded-full bg-warn shrink-0" />
            <span>Simulated demo data loaded. Import billing CSVs in Data Upload.</span>
          </div>

          <button
            type="button"
            onClick={onToggleDark}
            className="w-full flex items-center justify-between rounded-[5px] border border-line bg-canvas px-2.5 py-1.5 text-[12px] font-medium text-ink-secondary hover:text-ink hover:border-line-strong transition-colors cursor-pointer dark:border-[#3A2E24] dark:bg-[#261E18] dark:text-[#CFC0AD] dark:hover:text-[#F2EADF]"
          >
            <span>{darkMode ? 'Light appearance' : 'Dark appearance'}</span>
            {darkMode ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
          </button>
        </div>
      </aside>

      {/* Mobile Compact Header */}
      <header className="sticky top-0 z-30 flex h-12 items-center justify-between border-b border-line bg-surface px-3.5 lg:hidden dark:border-[#352A21] dark:bg-[#1C1611]">
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={() => setDrawerOpen(true)}
            aria-label="Open menu"
            className="rounded-[5px] p-1 text-ink-secondary hover:bg-well cursor-pointer dark:text-[#CFC0AD] dark:hover:bg-[#2E241C]"
          >
            <Menu className="h-[18px] w-[18px]" />
          </button>
          <BrandMark />
        </div>
        <div className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1 rounded-[4px] border border-line bg-well px-1.5 py-0.5 text-[10px] font-medium text-ink-secondary dark:border-[#3A2E24] dark:bg-[#2E241C] dark:text-[#CFC0AD]">
            <span className="h-1.5 w-1.5 rounded-full bg-warn" />
            Demo
          </span>
          <button
            type="button"
            onClick={onToggleDark}
            aria-label={darkMode ? 'Switch to light mode' : 'Switch to dark mode'}
            className="rounded-[5px] p-1.5 text-ink-secondary hover:bg-well cursor-pointer dark:text-[#CFC0AD] dark:hover:bg-[#2E241C]"
          >
            {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
        </div>
      </header>

      {/* Mobile Slide-Out Drawer */}
      {drawerOpen && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div
            className="fixed inset-0 bg-black/35"
            onClick={() => setDrawerOpen(false)}
          />
          <aside className="fixed inset-y-0 left-0 flex w-64 max-w-[82vw] flex-col bg-surface border-r border-line shadow-lg dark:bg-[#1C1611] dark:border-[#352A21]">
            <div className="flex h-12 items-center justify-between px-4 border-b border-line dark:border-[#352A21]">
              <BrandMark />
              <button
                type="button"
                onClick={() => setDrawerOpen(false)}
                aria-label="Close menu"
                className="rounded-[5px] p-1 text-ink-secondary hover:bg-well cursor-pointer dark:text-[#CFC0AD] dark:hover:bg-[#2E241C]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <SidebarNavList activePage={activePage} onSelect={handleNav} />
          </aside>
        </div>
      )}

      {/* Main Content Workspace */}
      <main className="lg:pl-[228px] pb-18 lg:pb-10">
        <div className="mx-auto max-w-[1160px] px-4 py-5 sm:px-6 lg:px-8 lg:py-6">
          {children}
        </div>
      </main>

      {/* Mobile Bottom Navigation */}
      <nav
        aria-label="Quick navigation"
        className="fixed inset-x-0 bottom-0 z-30 flex items-center justify-around border-t border-line bg-surface px-1 py-1.5 lg:hidden dark:border-[#352A21] dark:bg-[#1C1611]"
      >
        {NAV_ITEMS.slice(0, 5).map((item) => {
          const Icon = item.icon
          const isActive = activePage === item.id
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => handleNav(item.id)}
              className={`flex flex-col items-center gap-0.5 rounded-[5px] px-2.5 py-1 text-[10.5px] cursor-pointer ${
                isActive
                  ? 'text-accent font-medium dark:text-[#D8B185]'
                  : 'text-ink-muted dark:text-[#A6947E]'
              }`}
            >
              <Icon className="h-4 w-4 stroke-[1.75]" />
              <span>{item.shortLabel}</span>
            </button>
          )
        })}
      </nav>
    </div>
  )
}
