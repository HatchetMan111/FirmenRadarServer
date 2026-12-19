import { useEffect, useRef } from 'react'
import * as echarts from 'echarts/core'
import { LineChart, BarChart, PieChart, GaugeChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'

echarts.use([LineChart, BarChart, PieChart, GaugeChart, GridComponent, TooltipComponent, LegendComponent, CanvasRenderer])

export default function Chart({ option, height = 260, label = 'Diagramm' }) {
  const ref = useRef(null)
  const chartRef = useRef(null)

  useEffect(() => {
    const el = ref.current
    if (!el) return undefined
    const chart = echarts.init(el, null, { renderer: 'canvas' })
    chartRef.current = chart
    const ro = new ResizeObserver(() => {
      try {
        chart.resize()
      } catch {
        /* ignoriert */
      }
    })
    ro.observe(el)
    return () => {
      ro.disconnect()
      chart.dispose()
      chartRef.current = null
    }
  }, [])

  useEffect(() => {
    if (chartRef.current && option) {
      chartRef.current.setOption(option, true)
    }
  }, [option])

  return <div ref={ref} className="chart" style={{ height }} role="img" aria-label={label} />
}
