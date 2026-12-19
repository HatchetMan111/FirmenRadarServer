export const PALETTE = ['#38bdf8', '#818cf8', '#34d399', '#f59e0b', '#fb7185', '#a78bfa', '#2dd4bf', '#f472b6', '#60a5fa', '#fbbf24']

const axisColor = (dark) => (dark ? '#94a3b8' : '#64748b')
const gridColor = (dark) => (dark ? 'rgba(148,163,184,0.14)' : 'rgba(100,116,139,0.18)')

function tooltip(dark) {
  return {
    trigger: 'axis',
    backgroundColor: dark ? '#0f172a' : '#ffffff',
    borderColor: dark ? 'rgba(148,163,184,0.25)' : '#e2e8f0',
    textStyle: { color: dark ? '#e2e8f0' : '#0f172a', fontSize: 12 },
    axisPointer: { type: 'line', lineStyle: { color: dark ? '#475569' : '#cbd5e1' } },
    confine: true,
  }
}

function legend(dark) {
  return {
    top: 0,
    left: 0,
    icon: 'roundRect',
    itemWidth: 10,
    itemHeight: 10,
    itemGap: 14,
    textStyle: { color: axisColor(dark), fontSize: 11 },
    type: 'scroll',
  }
}

export function trendOption(series, dark) {
  const dates = series.map((d) => {
    const [, m, day] = d.date.split('-')
    return `${day}.${m}.`
  })
  const live = series.map((d) => d.live_searches)
  const cached = series.map((d) => Math.max(0, d.searches - d.live_searches))
  return {
    animationDuration: 500,
    grid: { left: 6, right: 10, top: 42, bottom: 4, containLabel: true },
    legend: legend(dark),
    tooltip: { ...tooltip(dark), formatter: (params) => {
      const idx = params[0]?.dataIndex ?? 0
      const item = params[idx]?.dataIndex !== undefined ? series[params[idx].dataIndex] : series[params[0]?.dataIndex]
      const date = item ? new Date(`${item.date}T00:00:00`).toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' }) : ''
      const rows = params.map((p) => `<div style="display:flex;justify-content:space-between;gap:14px"><span>${p.marker}${p.seriesName}</span><b>${p.value}</b></div>`).join('')
      return `<div style="min-width:150px"><div style="margin-bottom:4px;opacity:.8">${date}</div>${rows}</div>`
    } },
    xAxis: {
      type: 'category',
      data: dates,
      axisLine: { lineStyle: { color: gridColor(dark) } },
      axisTick: { show: false },
      axisLabel: { color: axisColor(dark), fontSize: 10, interval: Math.max(0, Math.ceil(dates.length / 8) - 1) },
    },
    yAxis: {
      type: 'value',
      minInterval: 1,
      splitLine: { lineStyle: { color: gridColor(dark) } },
      axisLabel: { color: axisColor(dark), fontSize: 10 },
    },
    series: [
      { name: 'Live-Suchen', type: 'bar', stack: 'suchen', data: live, itemStyle: { color: '#38bdf8', borderRadius: [0, 0, 4, 4] }, barMaxWidth: 18 },
      { name: 'Cache-Treffer', type: 'bar', stack: 'suchen', data: cached, itemStyle: { color: '#818cf8', borderRadius: [4, 4, 0, 0] }, barMaxWidth: 18 },
      { name: 'Neue Unternehmen', type: 'line', data: series.map((d) => d.companies_new), smooth: true, symbol: 'circle', symbolSize: 5, lineStyle: { width: 2, color: '#34d399' }, itemStyle: { color: '#34d399' } },
      { name: 'Änderungen', type: 'line', data: series.map((d) => d.changes), smooth: true, symbol: 'circle', symbolSize: 5, lineStyle: { width: 2, color: '#f59e0b' }, itemStyle: { color: '#f59e0b' } },
    ],
  }
}

export function hbarOption(items, dark, color = '#38bdf8', maxLabel = 24) {
  const data = [...(items || [])].slice().reverse()
  return {
    animationDuration: 450,
    grid: { left: 6, right: 28, top: 6, bottom: 4, containLabel: true },
    tooltip: {
      ...tooltip(dark),
      trigger: 'item',
      formatter: (p) => `${p.name}<br/><b>${p.value}</b> Unternehmen`,
    },
    xAxis: {
      type: 'value',
      minInterval: 1,
      splitLine: { lineStyle: { color: gridColor(dark) } },
      axisLabel: { color: axisColor(dark), fontSize: 10 },
    },
    yAxis: {
      type: 'category',
      data: data.map((d) => {
        const s = String(d.label)
        return s.length > maxLabel ? `${s.slice(0, maxLabel - 1)}…` : s
      }),
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { color: axisColor(dark), fontSize: 11 },
    },
    series: [
      {
        type: 'bar',
        data: data.map((d) => d.value),
        barMaxWidth: 20,
        itemStyle: {
          color: typeof color === 'function' ? color : color,
          borderRadius: [0, 6, 6, 0],
        },
        label: { show: true, position: 'right', color: axisColor(dark), fontSize: 11 },
      },
    ],
  }
}

export function donutOption(items, dark) {
  const list = [...(items || [])]
  const top = list.slice(0, 6)
  const rest = list.slice(6).reduce((sum, i) => sum + i.value, 0)
  const data = rest > 0 ? [...top, { label: 'Weitere', value: rest }] : top
  return {
    animationDuration: 450,
    color: PALETTE,
    tooltip: {
      ...tooltip(dark),
      trigger: 'item',
      formatter: (p) => `${p.marker}${p.name}<br/><b>${p.value}</b> (${p.percent}%)`,
    },
    legend: {
      bottom: 0,
      left: 'center',
      icon: 'circle',
      itemWidth: 9,
      itemHeight: 9,
      itemGap: 12,
      type: 'scroll',
      textStyle: { color: axisColor(dark), fontSize: 11 },
    },
    series: [
      {
        type: 'pie',
        radius: ['46%', '70%'],
        center: ['50%', '43%'],
        avoidLabelOverlap: true,
        padAngle: 2,
        itemStyle: { borderRadius: 5, borderColor: dark ? '#0f1a2e' : '#ffffff', borderWidth: 2 },
        label: { show: false },
        emphasis: { scale: true, scaleSize: 5 },
        data: data.map((d) => ({ name: d.label, value: d.value })),
      },
    ],
  }
}

export function gaugeOption(quota, dark) {
  const limit = quota?.limit || 20
  const used = quota?.used || 0
  const remaining = Math.max(0, limit - used)
  const color = remaining === 0 ? '#fb7185' : remaining <= limit * 0.25 ? '#f59e0b' : '#38bdf8'
  return {
    series: [
      {
        type: 'gauge',
        startAngle: 210,
        endAngle: -30,
        min: 0,
        max: limit,
        progress: { show: true, width: 12, roundCap: true, itemStyle: { color } },
        axisLine: { roundCap: true, lineStyle: { width: 12, color: [[1, dark ? 'rgba(148,163,184,0.16)' : '#e2e8f0']] } },
        axisTick: { show: false },
        splitLine: { show: false },
        axisLabel: { show: false },
        pointer: { show: false },
        anchor: { show: false },
        title: { show: false },
        detail: {
          valueAnimation: true,
          offsetCenter: [0, '-6%'],
          formatter: `{a|${used}}{b| / ${limit}}`,
          rich: {
            a: { fontSize: 30, fontWeight: 700, color: dark ? '#f8fafc' : '#0f172a' },
            b: { fontSize: 15, color: axisColor(dark) },
          },
        },
        data: [{ value: used }],
      },
    ],
  }
}
