const fs = require('node:fs')
const {execFileSync} = require('node:child_process')
const patch = ['*** Begin Patch']
function style(file, replacement) {
  const name = `cloudcmdb/frontend/src/components/${file}.vue`
  const text = fs.readFileSync(name,'utf8')
  const old = text.split('<style scoped>\n')[1].split('</style>')[0].trimEnd()
  patch.push('*** Update File: '+name,'@@',...old.split('\n').map(s=>'-'+s),...replacement(old).split('\n').map(s=>'+'+s))
}
style('dashboard/DigitalHeader', css=>css.replace('letter-spacing:-.025em','color:var(--text-primary);letter-spacing:0').replace('color:var(--color-primary-light)','color:var(--text-tertiary)'))
style('dashboard/DashboardPanel', css=>`.dashboard-panel__heading { min-width: 0; }
${css.slice(css.indexOf('.dashboard-panel__heading p {'))}`)
style('finops/FinOpsPanel', ()=>`.finops-panel header p {
  max-width: 68ch;
  margin: 6px 0 0;
  color: var(--text-secondary);
  font-size: var(--font-size-caption);
  line-height: var(--line-height-body);
  text-wrap: pretty;
}
.panel-meta {
  display: flex;
  align-items: center;
  gap: 11px;
  color: var(--text-tertiary);
  font-size: var(--font-size-caption);
  white-space: nowrap;
}
.panel-body { position: relative; min-height: 92px; }
@media (max-width: 700px) {
  .finops-panel > header { flex-wrap: wrap; gap: 8px; }
  .panel-meta { white-space: normal; }
}`)
style('dashboard/DigitalMetricCard', ()=>`.metric-card {
  --metric-color: var(--text-tertiary);
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: start;
  gap: 7px;
  min-width: 0;
  min-height: 106px;
  padding: 13px 14px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-card);
  background: var(--bg-container);
  color: var(--text-secondary);
  box-shadow: var(--shadow-panel);
  font-family: inherit;
  text-align: left;
  cursor: pointer;
  transition: border-color var(--motion-fast), background-color var(--motion-fast);
}
.metric-card:hover {
  border-color: color-mix(in srgb, var(--metric-color) 45%, var(--border-color));
  background: var(--bg-container-strong);
}
.metric-card.updated { background: var(--bg-elevated); border-color: var(--metric-color); }
.metric-icon {
  display: grid;
  grid-column: 2;
  grid-row: 1;
  place-items: center;
  width: 28px;
  height: 28px;
  border-radius: var(--radius);
  color: var(--metric-color);
  background: color-mix(in srgb, currentColor 11%, transparent);
  font-size: 16px;
}
.metric-copy { display: grid; gap: 6px; grid-column: 1; grid-row: 1; min-width: 0; }
.metric-copy small { font-size: var(--font-size-caption); font-weight: 500; }
.metric-copy strong {
  color: var(--text-primary);
  font-size: 28px;
  font-weight: 600;
  line-height: 1.1;
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
}
.metric-context {
  grid-column: 1 / -1;
  color: var(--text-tertiary);
  overflow: hidden;
  font-size: 12px;
  line-height: var(--line-height-body);
  text-overflow: ellipsis;
  white-space: nowrap;
}
.tone-danger { --metric-color: var(--color-danger); }
.tone-warning { --metric-color: var(--color-warning); }
.tone-success { --metric-color: var(--color-success); }
.tone-info { --metric-color: var(--color-primary); }
:is(.tone-danger, .tone-warning) strong { color: var(--metric-color); }
@media (min-width: 1651px) {
  .metric-card { padding: 12px; }
  .metric-icon { display: none; }
  .metric-copy { grid-column: 1 / -1; }
}
@media (max-width: 600px) {
  .metric-card { min-height: 110px; padding: 12px; }
  .metric-copy strong { font-size: 26px; }
}`)
style('finops/FinOpsMetricCard',()=>`.finops-metric {
  --signal: var(--text-tertiary);
  position: relative;
  container-type: inline-size;
  display: flex;
  flex-direction: column;
  min-height: 142px;
  gap: 10px;
  padding: 16px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-card);
  background: var(--bg-container);
  box-shadow: var(--shadow-panel);
}
.metric-head {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  padding-right: 34px;
  color: var(--text-secondary);
  font-size: var(--font-size-caption);
  font-weight: 500;
}
.metric-head > span:first-child::before {
  content: '';
  display: inline-block;
  width: 7px;
  height: 7px;
  margin-right: 8px;
  border-radius: 50%;
  background: var(--signal);
  vertical-align: 2px;
}
.finops-metric strong {
  color: var(--text-primary);
  font: 600 clamp(20px, 11cqw, 34px)/1.35 var(--font-sans);
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
  user-select: all;
}
.finops-metric p {
  margin: auto 0 0;
  color: var(--text-tertiary);
  font-size: var(--font-size-caption);
  line-height: var(--line-height-body);
}
.tone-primary { --signal: var(--color-primary); }
.tone-success { --signal: var(--color-success); }
.tone-warning { --signal: var(--color-warning); }
.tone-danger { --signal: var(--color-danger); }
.copy-value {
  position: absolute;
  top: 13px;
  right: 10px;
  padding: 3px;
  border: 0;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  font-size: 12px;
}
.copy-value:hover { color: var(--color-primary-light); }`)
execFileSync('apply_patch',[],{input:[...patch,'*** End Patch',''].join('\n'),stdio:['pipe','inherit','inherit']})
