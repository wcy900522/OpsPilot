const fs = require('node:fs/promises')
const path = require('node:path')
const { createRequire } = require('node:module')
const load = createRequire('/work/my_cmdb/cloudcmdb/frontend/package.json')
const { transform, stop } = load('esbuild')
const assets = path.join(__dirname, 'dist', 'assets')
const targets = ['es2020', 'edge88', 'firefox78', 'chrome87', 'safari14']

async function minify() {
  let count = 0
  for (const name of await fs.readdir(assets)) {
    const extension = path.extname(name)
    if (extension !== '.js' && extension !== '.css') continue
    const file = path.join(assets, name)
    const source = await fs.readFile(file, 'utf8')
    const output = await transform(source, {
      sourcefile: name,
      loader: extension.slice(1),
      ...(extension === '.js' ? { format: 'esm' } : {}),
      target: targets,
      minify: true,
      charset: 'utf8',
      legalComments: 'inline',
    })
    await fs.writeFile(file, output.code)
    count += 1
  }
  console.log(`Minified ${count} JavaScript and CSS files.`)
}
minify().catch(error => { console.error(error); process.exitCode = 1 }).finally(stop)
