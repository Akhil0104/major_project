import { motion } from 'framer-motion'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { MenuProfitability, SalesSummary } from '../../../api/types'
import { BIZMIND_EASE } from '../../../components/motionConfig'
import { EmptyState } from '../../../components/ui'

function formatCurrency(value: number, currency: string) {
  return `${currency} ${value.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`
}

export function RevenueComparisonChart({
  current,
  previous,
}: {
  current: SalesSummary
  previous: SalesSummary
}) {
  const currentHasSales = current.sales_line_count > 0
  const previousHasSales = previous.sales_line_count > 0

  if (!currentHasSales && !previousHasSales) {
    return (
      <EmptyState
        description="Record or import sales to see revenue comparisons."
        title="No sales in either period"
      />
    )
  }

  const data = [
    { period: 'Previous period', revenue: Number(previous.revenue) },
    { period: 'Selected period', revenue: Number(current.revenue) },
  ]

  return (
    <motion.div
      animate={{ opacity: 1, y: 0 }}
      initial={{ opacity: 0, y: 8 }}
      transition={{ duration: 0.25, ease: BIZMIND_EASE }}
    >
      <div aria-label="Revenue comparison chart" className="h-64 w-full" role="img">
        <ResponsiveContainer height="100%" width="100%">
          <LineChart data={data} margin={{ top: 12, right: 12, bottom: 4, left: 8 }}>
            <CartesianGrid stroke="#e8edf4" strokeDasharray="3 3" vertical={false} />
            <XAxis axisLine={false} dataKey="period" tick={{ fill: '#64748b', fontSize: 11 }} tickLine={false} />
            <YAxis
              axisLine={false}
              tick={{ fill: '#64748b', fontSize: 11 }}
              tickFormatter={(value: number) => value.toLocaleString()}
              tickLine={false}
              width={56}
            />
            <Tooltip
              formatter={(value) => [formatCurrency(Number(value), current.currency), 'Revenue']}
              contentStyle={{ border: '1px solid #e2e8f0', borderRadius: 12, fontSize: 12 }}
            />
            <Line
              activeDot={{ r: 5, fill: '#2563eb' }}
              animationDuration={450}
              dataKey="revenue"
              dot={{ r: 4, fill: '#2563eb', strokeWidth: 0 }}
              name="Revenue"
              stroke="#2563eb"
              strokeWidth={3}
              type="monotone"
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <ul aria-label="Revenue comparison data" className="sr-only">
        <li>Previous period: {formatCurrency(Number(previous.revenue), current.currency)}</li>
        <li>Selected period: {formatCurrency(Number(current.revenue), current.currency)}</li>
      </ul>
    </motion.div>
  )
}

export function TopSellingItemsChart({ profitability }: { profitability: MenuProfitability }) {
  const items = profitability.items
    .filter((item) => Number(item.units_sold) > 0)
    .sort((left, right) => Number(right.units_sold) - Number(left.units_sold))
    .slice(0, 5)
    .reverse()
    .map((item) => ({ name: item.name, units: Number(item.units_sold) }))

  if (items.length === 0) {
    return (
      <EmptyState
        description="Sales must match a configured menu item name before it can appear here."
        title="No menu item sales to rank"
      />
    )
  }

  return (
    <motion.div
      animate={{ opacity: 1, y: 0 }}
      initial={{ opacity: 0, y: 8 }}
      transition={{ duration: 0.25, ease: BIZMIND_EASE }}
    >
      <div aria-label="Top-selling menu items chart" className="h-64 w-full" role="img">
        <ResponsiveContainer height="100%" width="100%">
          <BarChart data={items} layout="vertical" margin={{ top: 4, right: 16, bottom: 4, left: 8 }}>
            <CartesianGrid stroke="#e8edf4" strokeDasharray="3 3" horizontal={false} />
            <XAxis
              axisLine={false}
              tick={{ fill: '#64748b', fontSize: 11 }}
              tickLine={false}
              type="number"
            />
            <YAxis
              axisLine={false}
              dataKey="name"
              tick={{ fill: '#475569', fontSize: 11 }}
              tickLine={false}
              type="category"
              width={110}
            />
            <Tooltip
              formatter={(value) => [Number(value).toLocaleString(), 'Units sold']}
              contentStyle={{ border: '1px solid #e2e8f0', borderRadius: 12, fontSize: 12 }}
            />
            <Bar animationDuration={450} dataKey="units" fill="#2563eb" radius={[0, 5, 5, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <ul aria-label="Top-selling menu item data" className="sr-only">
        {items
          .slice()
          .reverse()
          .map((item) => (
            <li key={item.name}>
              {item.name}: {item.units.toLocaleString()} units sold
            </li>
          ))}
      </ul>
    </motion.div>
  )
}
