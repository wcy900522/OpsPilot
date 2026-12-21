// Ship pinned editor runtime locally; no external CDN at runtime.
import { mkdirSync, copyFileSync, cpSync } from 'node:fs'
const root = new URL('../', import.meta.url)
const target = new URL('public/vditor/dist/', root)
mkdirSync(target,{recursive:true})
for (const name of ['js/lute','js/i18n','js/icons','css/content-theme']) {
 cpSync(new URL(`node_modules/vditor/dist/${name}`,root),new URL(name,target),{recursive:true})
}
copyFileSync(new URL('node_modules/vditor/LICENSE',root),new URL('LICENSE',target))
