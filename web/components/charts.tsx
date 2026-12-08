"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export function LanguageChart({ data }: { data: { label: string; count: number }[] }) {
  return (
    <ResponsiveContainer width="100%" height={240}>
      <BarChart data={data} layout="vertical" margin={{ left: 40 }}>
        <CartesianGrid strokeDasharray="3 3" horizontal={false} />
        <XAxis type="number" />
        <YAxis type="category" dataKey="label" width={130} />
        <Tooltip />
        <Bar dataKey="count" fill="#2563eb" name="Reviews" />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function WeeklyChart({ data }: { data: { week: string; count: number }[] }) {
  return (
    <ResponsiveContainer width="100%" height={240}>
      <LineChart data={data}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis dataKey="week" tick={{ fontSize: 11 }} />
        <YAxis />
        <Tooltip />
        <Line type="monotone" dataKey="count" stroke="#dc2626" name="Complaints and requests" dot={data.length < 8} />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function VersionChart({ data }: { data: { version: string; rate: number }[] }) {
  return (
    <ResponsiveContainer width="100%" height={260}>
      <BarChart data={data}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis dataKey="version" tick={{ fontSize: 11 }} />
        <YAxis tickFormatter={(v) => `${Math.round(v * 100)}%`} />
        <Tooltip formatter={(v) => `${(Number(v) * 100).toFixed(1)}%`} />
        <Legend />
        <Bar dataKey="rate" fill="#dc2626" name="Share of reviews in this theme" />
      </BarChart>
    </ResponsiveContainer>
  );
}
