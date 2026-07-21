import React, { useEffect, useRef } from 'react'
import * as echarts from 'echarts'
import { GOLD, HOT, AMBER, STAGE_TEXT, STAGE_MUTED, STAGE_GRID, REDUCED, CHART_BASE, observeResize }
  from './palette'

// Own chunk: echarts is ~330 kB gzip, needed only for trend/bar answers.

// Monthly trend line on the stage.
export function TrendChart({ series = [] }) {
  const ref = useRef(null)
  useEffect(() => {
    if (!ref.current) return
    const el = ref.current
    const chart = echarts.init(el)
    const narrow = el.clientWidth < 560
    chart.setOption({
      ...CHART_BASE,
      grid: { left: narrow ? 8 : 52, right: narrow ? 12 : 26, top: 26, bottom: narrow ? 52 : 40,
        containLabel: narrow },
      xAxis: { type: 'category', data: series.map(s => s.month), boundaryGap: false,
        axisLine: { lineStyle: { color: STAGE_GRID } },
        axisLabel: { color: STAGE_MUTED, fontSize: narrow ? 10 : 12,
          hideOverlap: true, rotate: narrow ? 45 : 0 },
        axisTick: { show: false } },
      yAxis: { type: 'value', splitLine: { lineStyle: { color: STAGE_GRID } },
        axisLabel: { color: STAGE_MUTED, fontSize: narrow ? 10 : 12 }, axisLine: { show: false } },
      series: [{
        type: 'line', smooth: true, symbol: 'circle', symbolSize: narrow ? 3 : 5,
        data: series.map(s => s.count), animation: !REDUCED,
        lineStyle: { color: GOLD, width: 2.5 },
        itemStyle: { color: GOLD, borderColor: '#0b1220', borderWidth: 1.5 },
        areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color: 'rgba(217,164,65,.28)' }, { offset: 1, color: 'rgba(217,164,65,.02)' }]) },
      }],
    })
    const stop = observeResize(el, () => chart.resize())
    return () => { stop(); chart.dispose() }
  }, [JSON.stringify(series)])
  return <div className="stage-chart" ref={ref} />
}

// Horizontal bars (disposal funnel, resource load) on the stage.
export function BarChart({ items = [], valueKey = 'n', labelKey = 'outcome', colors }) {
  const ref = useRef(null)
  useEffect(() => {
    if (!ref.current) return
    const el = ref.current
    const chart = echarts.init(el)
    const palette = colors || [GOLD, HOT, AMBER, STAGE_MUTED, '#38c172']
    // A fixed 190 px gutter left ~130 px of bar on a 360 px phone. Scale the label
    // column to the container and truncate to match.
    const w = el.clientWidth || 900
    const labelW = Math.max(80, Math.min(190, Math.round(w * 0.38)))
    const narrow = w < 560
    chart.setOption({
      ...CHART_BASE,
      grid: { left: labelW, right: narrow ? 44 : 40, top: 22, bottom: 30 },
      xAxis: { type: 'value', splitLine: { lineStyle: { color: STAGE_GRID } },
        axisLabel: { color: STAGE_MUTED, fontSize: narrow ? 10 : 12, hideOverlap: true } },
      yAxis: { type: 'category', data: items.map(i => i[labelKey]).reverse(),
        axisLine: { lineStyle: { color: STAGE_GRID } },
        axisLabel: { color: STAGE_TEXT, fontSize: narrow ? 10.5 : 12,
          width: labelW - 12, overflow: 'truncate' } },
      series: [{
        type: 'bar', animation: !REDUCED, barMaxWidth: 26,
        data: items.map((it, i) => ({
          value: it[valueKey],
          itemStyle: { color: palette[i % palette.length], borderRadius: [0, 4, 4, 0] },
        })).reverse(),
        label: { show: true, position: 'right', color: STAGE_TEXT, fontSize: narrow ? 10 : 11.5 },
      }],
    })
    const stop = observeResize(el, () => chart.resize())
    return () => { stop(); chart.dispose() }
  }, [JSON.stringify(items)])
  return <div className="stage-chart" ref={ref} />
}
