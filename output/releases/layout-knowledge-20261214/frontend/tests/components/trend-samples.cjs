const assert = require('node:assert/strict'), fs = require('node:fs'), vue = require('vue')
const {transformSync} = require('esbuild'), {compile} = require('./dashboard-partitions.cjs')
const m = {exports:{}}
new Function('module','exports',transformSync(fs.readFileSync('src/utils/trend-samples.ts','utf8'),{loader:'ts',format:'cjs'}).code)(m,m.exports)
const point = (bucket,value) => ({bucket,value}), one='2026-11-30T01:00:00Z', two='2026-11-30T02:00:00Z', three='2026-11-30T03:00:00Z'
const series=[{points:[point(two,0),point(one,5)]},{points:[point('2026-11-30T10:00:00+08:00',3),point(three,8),point(three,9),point('invalid',1)]}]
const samples=m.exports.alignSamples(series)
assert.deepEqual(samples.map(s=>s.values),[[5,null],[0,3],[null,null]])
const chart=compile('src/components/charts/TrendChart.vue',{vue}).setup({series,samples},{expose(){}})
assert.deepEqual(chart.option.value.xAxis.data,samples.map(s=>s.bucket))
assert.deepEqual(chart.option.value.series.map(s=>s.data),[[5,0,null],[null,3,null]])
console.log('trend chart and samples: reordered, missing, duplicate, equivalent offsets and observed zero passed')
