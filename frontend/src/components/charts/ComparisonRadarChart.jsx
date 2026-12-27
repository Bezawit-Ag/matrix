import {
  Legend,
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
} from 'recharts';

export function ComparisonRadarChart({
  data = [],
  baseLabel = 'Base Version',
  targetLabel = 'Target Version',
}) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <RadarChart cx="50%" cy="50%" outerRadius="72%" data={data}>
        <PolarGrid stroke="#e2e8f0" />
        <PolarAngleAxis
          dataKey="dimension"
          tick={{ fill: '#475569', fontSize: 12 }}
        />
        <PolarRadiusAxis
          angle={30}
          domain={[0, 100]}
          tick={{ fill: '#94a3b8', fontSize: 10 }}
        />
        <Tooltip
          contentStyle={{
            borderRadius: '0.5rem',
            borderColor: '#e2e8f0',
            fontSize: '12px',
          }}
        />
        <Radar
          name={baseLabel}
          dataKey="base"
          stroke="#94a3b8"
          fill="#94a3b8"
          fillOpacity={0.22}
          strokeWidth={2}
        />
        <Radar
          name={targetLabel}
          dataKey="target"
          stroke="#4f46e5"
          fill="#4f46e5"
          fillOpacity={0.28}
          strokeWidth={2}
        />
        <Legend wrapperStyle={{ fontSize: 12 }} />
      </RadarChart>
    </ResponsiveContainer>
  );
}
