const {readFileSync}=require('node:fs')
const {execFileSync}=require('node:child_process')
function edit(file, imports, replacements) {
  const name=`cloudcmdb/frontend/src/${file}.vue`
  const original=readFileSync(name,'utf8').split('\n')
  const lines=original.map(line=>{
    let next=line
    if(line.includes('import BaseChart from'))next+=`\nimport { ${imports} } from '@/utils/chart-policy'`
    for(const [from,to] of replacements)next=next.replaceAll(from,to)
    return line===next?'':`@@\n-${line}\n+${next.replaceAll('\n','\n+')}\n`
  }).join('')
  execFileSync('apply_patch',[],{input:`*** Begin Patch\n*** Update File: ${name}\n${lines}*** End Patch\n`})
}
const colors=Object.entries({'#39c991':'green','#45dfb1':'green','#ff829f':'rose','#ff667a':'rose','#f4c278':'amber','#f0b45a':'amber','#60d0ff':'blue','#4dcbff':'blue','#9b8afb':'violet','#b49aff':'violet','#ff92bc':'pink'}).map(([from,to])=>[`'${from}'`,`chartColor('${to}')`])
const text=['#f3f6fa','#8f9baa','#aab4c3','#9fabb9','#707b8c','#96a9bf','#8a98aa','#b7c1cf'].map((from,i)=>[`'${from}'`,`token('--text-${i===0?'primary':i>=4&&i<7?'tertiary':'secondary'}')`])
edit('components/charts/GaugeChart','chartColor, token, tint',[...colors,...text,['shadowBlur: 12, shadowColor: `${color.value}55`','shadowBlur: 8, shadowColor: tint(color.value, .28)'],["'rgba(202,216,236,.09)'","token('--border-color')"],["'rgba(202,216,236,.18)'","token('--border-light')"]])
edit('components/charts/GraphChart','chartColor, token, tint',[...colors,...text,["'#101e2a'","token('--bg-elevated')"],["'rgba(13,24,34,.96)'","token('--bg-container')"],["'rgba(77,203,255,.28)'","tint(chartColor('blue'), .28)"],["'rgba(77,203,255,.3)'","tint(chartColor('blue'), .3)"],['26 : node.type === \'core\' ? 22 : 16',"14 : node.type === 'core' ? 12 : 8"],['`${statusColor[node.status] || statusColor.unknown}66`','tint(statusColor[node.status] || statusColor.unknown, .25)']])
edit('components/charts/RadarChart','chartColor, token, tint, chartGradient',[...colors,...text,["'rgba(77,203,255,.18)'","tint(chartColor('blue'), .2)"],["'rgba(202,216,236,.11)'","token('--border-color')"],["'rgba(77,203,255,.012)', 'rgba(77,203,255,.045)'","'transparent', tint(chartColor('blue'), .05)"],["'rgba(240,180,90,.22)'","chartGradient(chartColor('amber'), .42, .1)"],["'rgba(240,180,90,.28)'","tint(chartColor('amber'), .22)"],["'rgba(240,180,90,.58)'","tint(chartColor('amber'), .36)"]])
edit('views/automation/Overview','chartColor, token',[...colors,...text,["legend:{bottom:0,icon:","legend:{type:'scroll',bottom:0,icon:"]])
edit('components/finops/CostFlowChart','chartColor, token',[...colors,...text,["borderColor:'rgba(255,255,255,.18)'","borderColor:token('--bg-container')"],["opacity:.34","opacity:.42"]])
edit('components/finops/CostTrendChart','chartColor, chartGradient, tint',[
  [/^const option=computed.*$/g,`const option = computed(() => {
  const actual = chartColor('green'), budget = chartColor('amber'), forecast = chartColor('blue')
  const monthly = (amount: number) => props.points.map(item => item.bucket.slice(0, 7) === props.billingCycle ? amount : null)
  const format = (value: number) => compactAmount(value, props.currency)
  return {
    grid: { left: 12, right: 16, top: 48, bottom: 16, containLabel: true },
    tooltip: { trigger: 'axis', valueFormatter: format },
    legend: { type: 'scroll', top: 8, right: 12, itemWidth: 16, itemHeight: 8, itemGap: 16 },
    xAxis: { type: 'category', boundaryGap: true, data: props.points.map(i => i.bucket), axisLabel: { margin: 14 } },
    yAxis: { type: 'value', axisLabel: { margin: 12, formatter: format } },
    series: [{
      name: '实际费用', type: 'line', smooth: .28, showSymbol: false, symbol: 'circle', symbolSize: 8,
      data: props.points.map(i => Number(i.amount || 0)),
      lineStyle: { width: 2.5, color: actual, shadowBlur: 6, shadowColor: tint(actual, .22) },
      itemStyle: { color: actual }, areaStyle: { color: chartGradient(actual, .35, 0) }, emphasis: { focus: 'series' },
    }, ...(props.budget > 0 ? [{
      name: '预算', type: 'line', symbol: 'diamond', symbolSize: 10, data: monthly(props.budget),
      lineStyle: { width: 1.5, type: 'dashed', color: budget }, itemStyle: { color: budget },
    }] : []), ...(props.forecast > 0 ? [{
      name: '月末预测', type: 'scatter', symbolSize: 10, data: monthly(props.forecast),
      itemStyle: { color: forecast, shadowBlur: 8, shadowColor: tint(forecast, .42) },
    }] : [])],
  }
})`]
])
edit('components/finops/CostDistributionChart','chartColor, chartGradient, token',[
  ["color:'#4dcbff'","color:'blue'"],
  [/^const option=computed.*$/g,`const option = computed(() => {
  const color = chartColor(props.color) || props.color
  const format = (value: number) => compactAmount(value, props.currency)
  return {
    grid: { left: 8, right: 78, top: 12, bottom: 10, containLabel: true },
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: format },
    xAxis: { type: 'value', axisLabel: { margin: 12, formatter: format } },
    yAxis: { type: 'category', data: sorted.value.map(i => i.name), axisLabel: { margin: 10, width: 88, overflow: 'truncate' } },
    series: [{
      type: 'bar', data: sorted.value.map(i => i.amount), barMaxWidth: 15,
      itemStyle: { color: chartGradient(color, .45, 1, true), borderRadius: [0, 4, 4, 0] },
      emphasis: { itemStyle: { color } },
      label: { show: true, position: 'right', distance: 7, color: token('--text-secondary'), fontSize: 12,
        fontFamily: token('--font-mono'), formatter: ({ value }: { value: number }) => format(value) },
    }],
  }
})`]
])
for(const view of ['Overview','CostAnalysis','BusinessCosts']) edit(`views/finops/${view}`, '', [['color="#39c991"','color="green"'],['color="#4dcbff"','color="blue"'],['color="#9b8afb"','color="violet"']])
