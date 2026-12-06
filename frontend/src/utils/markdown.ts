import katex from 'katex'

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

function renderKatexInline(expr: string, displayMode: boolean): string {
  try {
    return katex.renderToString(expr.trim(), { displayMode, throwOnError: false })
  } catch {
    return escapeHtml(expr)
  }
}

function splitTableRow(line: string): string[] {
  let s = line.trim()
  if (s.startsWith('|')) s = s.slice(1)
  if (s.endsWith('|') && !s.endsWith('\\|')) s = s.slice(0, -1)
  const cells: string[] = []
  let cur = ''
  for (let i = 0; i < s.length; i++) {
    if (s[i] === '\\' && s[i + 1] === '|') {
      cur += '|'
      i++
    } else if (s[i] === '|') {
      cells.push(cur.trim())
      cur = ''
    } else {
      cur += s[i]
    }
  }
  cells.push(cur.trim())
  return cells
}

function isTableSeparator(line: string): boolean {
  const t = line.trim()
  if (!t.includes('-') || !t.includes('|')) return false
  const parts = splitTableRow(t)
  return parts.length >= 2 && parts.every((p) => /^:?-{2,}:?$/.test(p.replace(/\s+/g, '')))
}

function parseAlignments(line: string): Array<'left' | 'center' | 'right'> {
  return splitTableRow(line).map((cell) => {
    const c = cell.replace(/\s+/g, '')
    if (c.startsWith(':') && c.endsWith(':')) return 'center'
    if (c.endsWith(':')) return 'right'
    return 'left'
  })
}

function formatInline(raw: string): string {
  const tokens: string[] = []
  const stash = (html: string): string => {
    const idx = tokens.length
    tokens.push(html)
    return `\u0000TOK${idx}\u0000`
  }

  // 1. Stash inline code spans
  let s = raw.replace(/`([^`\n]+)`/g, (_m, code) => stash(`<code class="md-inline-code">${escapeHtml(code)}</code>`))

  // 2. Stash inline LaTeX math ($...$ or \(...\))
  s = s.replace(/\\\((.+?)\\\)/g, (_m, expr) => stash(renderKatexInline(expr, false)))
  s = s.replace(/\$([^$\n]+?)\$/g, (m, expr) => {
    // Avoid treating currency ranges like $10 ... $20 as math unless single math expression
    if (/^\d[\d,.\s]*$/.test(expr.trim())) return m
    return stash(renderKatexInline(expr, false))
  })

  // 3a. Stash Markdown images ![alt](url) before links
  s = s.replace(/!\[([^\]\n]*)\]\(([^)\s]+)\)/g, (_m, alt, url) => {
    const cleanUrl = url.trim()
    if (/^(https?:\/\/|\/api\/)/i.test(cleanUrl)) {
      const cap = alt.trim()
      return stash(
        `<figure class="md-figure"><img class="md-img" src="${escapeHtml(cleanUrl)}" alt="${escapeHtml(cap || '文献插图')}" loading="lazy" />${cap ? `<figcaption class="md-figcaption">${escapeHtml(cap)}</figcaption>` : ''}</figure>`
      )
    }
    return escapeHtml(`![${alt}](${url})`)
  })

  // 3b. Stash safe Markdown links [label](url)
  s = s.replace(/\[([^\]\n]+)\]\(([^)\s]+)\)/g, (_m, label, url) => {
    const cleanUrl = url.trim()
    if (/^(https?:\/\/|\/)/i.test(cleanUrl)) {
      return stash(
        `<a class="md-link" href="${escapeHtml(cleanUrl)}" target="_blank" rel="noopener noreferrer">${formatInlineNoStash(label)}</a>`
      )
    }
    return escapeHtml(`[${label}](${url})`)
  })

  // 4. Stash evidence citation pills `[#1 · ...]` or `[第 N 页]`
  s = s.replace(/\[(#[0-9]+(?:\s*[·|,][^\]\n]{1,120})?|第\s*\d+\s*页)\]/g, (m) =>
    stash(`<span class="md-cite-chip">${escapeHtml(m)}</span>`)
  )

  s = escapeHtml(s)
  s = applyInlineEmphasis(s)

  // Restore stashed tokens
  s = s.replace(/\u0000TOK(\d+)\u0000/g, (_m, idx) => tokens[Number(idx)] ?? '')
  return s
}

function applyInlineEmphasis(escaped: string): string {
  let out = escaped
  // Bold + italic
  out = out.replace(/\*\*\*([^\n*]+?)\*\*\*/g, '<strong><em>$1</em></strong>')
  // Bold **text** or __text__
  out = out.replace(/\*\*([^\n]+?)\*\*/g, '<strong>$1</strong>')
  out = out.replace(/(^|[\s(（\[])__([^_\n]+?)__(?=[\s.,;:!?，。；：！？)）\]]|$)/g, '$1<strong>$2</strong>')
  // Strikethrough ~~text~~
  out = out.replace(/~~([^\n~]+?)~~/g, '<del>$1</del>')
  // Italic *text*
  out = out.replace(/(^|[^*])\*([^\n*]+?)\*(?!\*)/g, '$1<em>$2</em>')
  return out
}

function formatInlineNoStash(raw: string): string {
  return applyInlineEmphasis(escapeHtml(raw))
}

export function renderMarkdown(source: string): string {
  const normalized = (source || '').replace(/\r\n?/g, '\n')
  if (!normalized.trim()) return ''

  const lines = normalized.split('\n')
  const html: string[] = []
  let i = 0

  while (i < lines.length) {
    const line = lines[i]
    const trimmed = line.trim()

    if (!trimmed) {
      i++
      continue
    }

    // Fenced code blocks ```lang ... ```
    const fenceMatch = trimmed.match(/^```([a-zA-Z0-9_+-]*)/)
    if (fenceMatch) {
      const lang = fenceMatch[1] || ''
      i++
      const codeLines: string[] = []
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        codeLines.push(lines[i])
        i++
      }
      if (i < lines.length && lines[i].trim().startsWith('```')) i++
      html.push(
        `<pre class="md-pre"${lang ? ` data-lang="${escapeHtml(lang)}"` : ''}><code>${escapeHtml(codeLines.join('\n'))}</code></pre>`
      )
      continue
    }

    // Display math blocks $$ ... $$ or \[ ... \]
    if (trimmed === '$$' || (trimmed.startsWith('$$') && trimmed.endsWith('$$') && trimmed.length > 4)) {
      if (trimmed.startsWith('$$') && trimmed.endsWith('$$') && trimmed.length > 4) {
        html.push(`<div class="md-math-block">${renderKatexInline(trimmed.slice(2, -2), true)}</div>`)
        i++
      } else {
        i++
        const exprLines: string[] = []
        while (i < lines.length && lines[i].trim() !== '$$') {
          exprLines.push(lines[i])
          i++
        }
        if (i < lines.length) i++
        html.push(`<div class="md-math-block">${renderKatexInline(exprLines.join('\n'), true)}</div>`)
      }
      continue
    }

    // Horizontal rule
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
      html.push('<hr class="md-hr" />')
      i++
      continue
    }

    // ATX Headings (# .. ######)
    const headingMatch = trimmed.match(/^(#{1,6})\s+(.+?)\s*#*$/)
    if (headingMatch) {
      const level = headingMatch[1].length
      html.push(`<h${level} class="md-h md-h${level}">${formatInline(headingMatch[2])}</h${level}>`)
      i++
      continue
    }

    // GFM Table: header row + separator row
    if (line.includes('|') && i + 1 < lines.length && isTableSeparator(lines[i + 1])) {
      const headers = splitTableRow(line)
      const aligns = parseAlignments(lines[i + 1])
      i += 2
      const bodyRows: string[][] = []
      while (i < lines.length) {
        const rowLine = lines[i]
        const rt = rowLine.trim()
        if (!rt || !rt.includes('|') || /^(#{1,6}\s|>|```|[-*_]{3,}$)/.test(rt)) break
        bodyRows.push(splitTableRow(rowLine))
        i++
      }
      const ths = headers
        .map((cell, idx) => `<th style="text-align:${aligns[idx] || 'left'}">${formatInline(cell)}</th>`)
        .join('')
      const trs = bodyRows
        .map((row) => {
          const tds = headers
            .map((_h, idx) => `<td style="text-align:${aligns[idx] || 'left'}">${formatInline(row[idx] ?? '')}</td>`)
            .join('')
          return `<tr>${tds}</tr>`
        })
        .join('')
      html.push(`<div class="md-table-wrap"><table class="md-table"><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table></div>`)
      continue
    }

    // Blockquote (> ...)
    if (trimmed.startsWith('>')) {
      const quoteLines: string[] = []
      while (i < lines.length && lines[i].trim().startsWith('>')) {
        quoteLines.push(lines[i].trim().replace(/^>\s?/, ''))
        i++
      }
      const inner = quoteLines.map((ql) => (ql ? formatInline(ql) : '')).join('<br />')
      html.push(`<blockquote class="md-quote">${inner}</blockquote>`)
      continue
    }

    // Lists (-, *, +, •, or 1.)
    const ulMatch = line.match(/^(\s*)([-*+•])\s+(.+)$/)
    const olMatch = line.match(/^(\s*)(\d+[.)])\s+(.+)$/)
    if (ulMatch || olMatch) {
      const isOrdered = Boolean(olMatch)
      const tag = isOrdered ? 'ol' : 'ul'
      const items: string[] = []
      while (i < lines.length) {
        const cur = lines[i]
        const curTrim = cur.trim()
        if (!curTrim) break
        const u = cur.match(/^(\s*)([-*+•])\s+(.+)$/)
        const o = cur.match(/^(\s*)(\d+[.)])\s+(.+)$/)
        if (isOrdered && o) {
          const indent = o[1].length >= 2 ? ' class="md-li-sub"' : ''
          items.push(`<li${indent}>${formatInline(o[3])}</li>`)
          i++
        } else if (!isOrdered && u) {
          const indent = u[1].length >= 2 ? ' class="md-li-sub"' : ''
          items.push(`<li${indent}>${formatInline(u[3])}</li>`)
          i++
        } else if (!isOrdered && o) {
          // Nested ordered item or transition -> break to handle as separate list
          break
        } else if (isOrdered && u) {
          // Sub-bullet under numbered list item
          if (items.length > 0) {
            const last = items.pop()!
            items.push(last.replace(/<\/li>$/, `<div class="md-sub-line">• ${formatInline(u[3])}</div></li>`))
            i++
          } else {
            break
          }
        } else if (/^\s{2,}\S/.test(cur) && items.length > 0 && !curTrim.startsWith('|')) {
          const last = items.pop()!
          items.push(last.replace(/<\/li>$/, `<br />${formatInline(curTrim)}</li>`))
          i++
        } else {
          break
        }
      }
      html.push(`<${tag} class="md-list md-${tag}">${items.join('')}</${tag}>`)
      continue
    }

    // Regular paragraph (stop before structural blocks)
    const paraLines: string[] = [trimmed]
    i++
    while (i < lines.length) {
      const next = lines[i]
      const nt = next.trim()
      if (
        !nt ||
        /^```/.test(nt) ||
        /^#{1,6}\s+/.test(nt) ||
        nt.startsWith('>') ||
        nt === '$$' ||
        /^(-{3,}|\*{3,}|_{3,})$/.test(nt) ||
        /^(\s*)([-*+•]|\d+[.)])\s+/.test(next) ||
        (next.includes('|') && i + 1 < lines.length && isTableSeparator(lines[i + 1]))
      ) {
        break
      }
      paraLines.push(nt)
      i++
    }
    html.push(`<p class="md-p">${paraLines.map((pl) => formatInline(pl)).join('<br />')}</p>`)
  }

  return html.join('\n')
}
