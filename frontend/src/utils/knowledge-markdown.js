import MarkdownIt from 'markdown-it'
import DOMPurify from 'dompurify'
import hljs from 'highlight.js/lib/common'

const parser = new MarkdownIt({
  html: false,
  linkify: false,
  breaks: false,
  highlight(code, language) {
    if (language && hljs.getLanguage(language)) {
      try { return `<pre><code class="hljs language-${language}">${hljs.highlight(code, { language, ignoreIllegals: true }).value}</code></pre>` } catch { /* use escaped source */ }
    }
    return `<pre><code>${parser.utils.escapeHtml(code)}</code></pre>`
  },
})
// GFM-style disabled task list checkboxes; never executable form inputs.
parser.core.ruler.after('inline', 'knowledge_tasks', state => {
  for (let i = 2; i < state.tokens.length; i++) {
    const token = state.tokens[i]
    if (token.type !== 'inline' || state.tokens[i - 1].type !== 'paragraph_open' || state.tokens[i - 2].type !== 'list_item_open') continue
    const first = token.children?.[0]
    if (!first || first.type !== 'text' || !/^\[[ xX]\] /.test(first.content)) continue
    const checked = first.content[1].toLowerCase() === 'x'
    first.content = first.content.slice(4)
    const input = new state.Token('html_inline', '', 0)
    input.content = `<input type="checkbox" disabled${checked ? ' checked' : ''}> `
    token.children.unshift(input)
  }
})
const defaultLink = parser.renderer.rules.link_open || ((tokens, idx, options, env, self) => self.renderToken(tokens, idx, options))
parser.renderer.rules.link_open = (tokens, idx, options, env, self) => {
  const href = tokens[idx].attrGet('href') || ''
  if (!/^(https?:|mailto:|\/api\/knowledge\/attachments\/)/i.test(href)) tokens[idx].attrSet('href', '#blocked-link')
  tokens[idx].attrSet('rel', 'noopener noreferrer nofollow')
  tokens[idx].attrSet('target', '_blank')
  return defaultLink(tokens, idx, options, env, self)
}
parser.renderer.rules.image = (tokens, idx) => {
  const src = tokens[idx].attrGet('src') || ''
  const id = /^\/api\/knowledge\/attachments\/([a-f0-9]{32})$/.exec(src)?.[1]
  const alt = parser.utils.escapeHtml(tokens[idx].content || '图片')
  return id ? `<img data-kc-file="${id}" alt="${alt}">` : `<span>[外部图片已阻止：${alt}]</span>`
}

export function renderKnowledgeMarkdown(markdown) {
  return DOMPurify.sanitize(parser.render(markdown || ''), {
    ALLOWED_TAGS: ['a', 'blockquote', 'br', 'code', 'del', 'em', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'hr', 'img', 'input', 'li', 'ol', 'p', 'pre', 'strong', 'table', 'tbody', 'td', 'th', 'thead', 'tr', 'ul', 'span'],
    ALLOWED_ATTR: ['alt', 'class', 'href', 'rel', 'src', 'start', 'target', 'type', 'checked', 'disabled', 'data-kc-file'],
    ALLOW_DATA_ATTR: false,
  })
}

export function headings(markdown) {
  const parsed = parser.parse(markdown || '', {})
  return parsed.flatMap((token, i) => token.type === 'heading_open'
    ? [{ level: Number(token.tag.slice(1)), title: parsed[i + 1]?.content.replace(/[*_`~]/g, '') || '', id: `kc-heading-${i}` }]
    : [])
}

export function exportMarkdown(filename, markdown) {
  const blob = new Blob([markdown || ''], { type: 'text/markdown;charset=utf-8' })
  const href = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = href
  anchor.download = `${(filename || 'knowledge').replace(/[\\/:*?"<>|\x00-\x1f]/g, '-').slice(0, 80)}.md`
  anchor.click()
  URL.revokeObjectURL(href)
}
