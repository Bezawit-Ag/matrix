import {
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
} from 'recharts';

const SLICE_COLORS = ['#4f46e5', '#0ea5e9', '#10b981', '#f59e0b', '#8b5cf6'];

function CustomTooltip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const item = payload[0];

  return (
    <div className="rounded-lg border border-slate-200 bg-white/95 px-3 py-2 text-xs shadow-md">
      <p className="font-semibold text-slate-900">{item.name}</p>
      <p className="text-slate-600 tabular-nums">
        Share: <span className="font-semibold text-slate-900">{item.value}%</span>
      </p>
      {item.payload?.lines && (
        <p className="text-slate-500 tabular-nums">
          {item.payload.lines.toLocaleString()} lines
        </p>
      )}
    </div>
  );
}

export function DistributionPieChart({
  data = [],
  dataKey = 'value',
  nameKey = 'name',
}) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <PieChart>
        <Pie
          data={data}
          dataKey={dataKey}
          nameKey={nameKey}
          cx="50%"
          cy="46%"
          innerRadius={56}
          outerRadius={84}
          paddingAngle={3}
        >
          {data.map((entry, idx) => (
            <Cell
              key={entry[nameKey] || idx}
              fill={SLICE_COLORS[idx % SLICE_COLORS.length]}
              stroke="none"
            />
          ))}
        </Pie>
        <Tooltip content={<CustomTooltip />} />
        <Legend
          iconType="circle"
          iconSize={8}
          wrapperStyle={{ fontSize: 12 }}
        />
      </PieChart>
    </ResponsiveContainer>
  );
}
