// Apply the same single-flight action lifecycle to existing compact forms.
import fs from 'node:fs'
import path from 'node:path'
import { createRequire } from 'node:module'
const require = createRequire(path.resolve('frontend/package.json'))
const { parse } = require('@vue/compiler-sfc')
const { parse: parseJs } = require('@babel/parser')
const MagicString = require('magic-string')
const files = ['automation/Scripts.vue', 'automation/Jobs.vue', 'automation/Templates.vue', 'log-center/Archives.vue', 'log-center/Settings.vue', 'log-center/Sources.vue']
for (const file of files) {
  const filename = 'frontend/src/views/' + file
  let source = fs.readFileSync(filename, 'utf8')
  const descriptor = parse(source).descriptor
  const script = descriptor.scriptSetup.content
  const ast = parseJs(script, { sourceType: 'module' })
  const edit = new MagicString(script)
  for (const node of ast.program.body) {
    if (node.type !== 'FunctionDeclaration' || !node.async || !['save', 'remove', 'submitExecution', 'run', 'test'].includes(node.id.name)) continue
    edit.appendLeft(node.body.start + 1, `\n return actions.run('${node.id.name}', async () => {\n`)
    edit.appendLeft(node.body.end - 1, '\n })\n')
  }
  edit.prepend("\nimport { useBusyAction } from '@/composables/useBusyAction'\nconst actions = useBusyAction()\nconst { busy } = actions\n")
  source = source.slice(0, descriptor.scriptSetup.loc.start.offset) + edit.toString() + source.slice(descriptor.scriptSetup.loc.end.offset)
  source = source.replace(/onClick:/g, 'disabled:!!busy.value,onClick:')
  source = source.replace(/@click="(save|submitExecution)"/g, ':loading="!!busy" @click="$1"')
  source = source.replace(/(@click="visible\s*=\s*false")/g, ':disabled="!!busy" $1')
  // A form must stay bound to the submitted record until the request settles.
  source = source.replace(/(<el-dialog\s)/g, '$1:close-on-click-modal="!busy" :close-on-press-escape="!busy" :show-close="!busy" ')
  source = source.replace(/(@click="openDialog(?:\(\))?")/g, ':disabled="!!busy" $1')
  fs.writeFileSync(filename, source)
}
console.log('Updated single-flight forms:', files.length)
