'use client'

import React from 'react'

export type FilterTab = 'data_cleanup' | 'duplicates' | 'auto_linked'

interface FilterTabsProps {
  activeTab: FilterTab
  counts: {
    data_cleanup: number
    duplicates: number
    auto_linked: number
  }
  onTabChange: (tab: FilterTab) => void
}

interface TabButtonProps {
  active: boolean
  onClick: () => void
  icon: string
  label: string
  description: string
  count: number
}

function TabButton({ active, onClick, icon, label, description, count }: TabButtonProps) {
  return (
    <button
      onClick={onClick}
      title={description}
      className={`
        flex items-center gap-2 px-4 py-2 rounded-t-lg border-b-2 transition-colors
        ${active
          ? 'border-blue-500 bg-blue-50 text-blue-700 font-medium'
          : 'border-transparent hover:bg-gray-100 text-gray-600'
        }
      `}
    >
      <span className="text-lg">{icon}</span>
      <span>{label}</span>
      <span
        className={`
          ml-1 px-2 py-0.5 rounded-full text-xs font-medium
          ${active ? 'bg-blue-200 text-blue-800' : 'bg-gray-200 text-gray-700'}
        `}
      >
        {count}
      </span>
    </button>
  )
}

export function FilterTabs({ activeTab, counts, onTabChange }: FilterTabsProps) {
  return (
    <div className="border-b border-gray-200 mb-6">
      <div className="flex flex-wrap gap-1">
        <TabButton
          active={activeTab === 'data_cleanup'}
          onClick={() => onTabChange('data_cleanup')}
          icon="🔧"
          label="Data Cleanup"
          description="Fix dirty product data — edit fields, then activate the product"
          count={counts.data_cleanup}
        />
        <TabButton
          active={activeTab === 'duplicates'}
          onClick={() => onTabChange('duplicates')}
          icon="👯"
          label="Duplicates"
          description="Suspected duplicate products — pick a winner and merge, or keep separate"
          count={counts.duplicates}
        />
        <TabButton
          active={activeTab === 'auto_linked'}
          onClick={() => onTabChange('auto_linked')}
          icon="⚡"
          label="Auto-Linked"
          description="Listings matched to an existing product automatically — spot-check these"
          count={counts.auto_linked}
        />
      </div>

      {/* Tab context hint */}
      <div className="px-1 pb-2 pt-1">
        {activeTab === 'data_cleanup' && (
          <p className="text-xs text-orange-600">
            These products were imported with dirty data. Edit the fields to fix them, then &quot;Save &amp; Activate&quot; to make them live. Or &quot;Delete&quot; if the data is garbage.
          </p>
        )}
        {activeTab === 'duplicates' && (
          <p className="text-xs text-purple-600">
            Suspected duplicate product pairs found by the scan. Pick the record to <strong>keep</strong> (winner), then Merge — prices, reviews, and watchlists consolidate under it. Or &quot;Not Duplicates&quot; to keep both permanently.
          </p>
        )}
        {activeTab === 'auto_linked' && (
          <p className="text-xs text-purple-600">
            These store listings were matched to an existing product automatically. If one is wrong, &quot;Separate&quot; gives it a product of its own and keeps it apart in later scrapes.
          </p>
        )}
      </div>
    </div>
  )
}

// Tab filter configurations — sent as query params to the pending flags API
export const TAB_FILTERS: Record<FilterTab, any> = {
  data_cleanup: { flag_type: 'data_cleanup' },
  duplicates: { flag_type: 'duplicate_pair', sort_by: 'confidence', sort_order: 'desc' },
  auto_linked: { status: 'auto_merged' },
}
