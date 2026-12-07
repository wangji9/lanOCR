import { renderMarkdown } from './markdown'
import type { GlobalRagMessage } from '@/types/ocr'

function triggerDownload(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

export function buildRagMarkdownExport(title: string, messages: GlobalRagMessage[]): string {
  const lines: string[] = [`# ${title || '文澜智析 · 智能体图书馆问答记录'}`, '']
  lines.push(`> 导出时间：${new Date().toLocaleString()} | 共 ${messages.length} 条消息`, '')

  for (const m of messages) {
    if (m.role === 'user') {
      lines.push(`## 用户提问`, '', m.content || '', '')
      if (m.attachments?.length) {
        lines.push('**附带文件：**')
        for (const a of m.attachments) {
          lines.push(`- ${a.filename}（${a.kind === 'image' ? '图片' : '文档'}${a.char_count ? `，提取 ${a.char_count} 字` : ''}）`)
        }
        lines.push('')
      }
    } else {
      lines.push(`## 智能体研究回答`, '')
      if (m.rag_trace?.agent_steps?.length) {
        lines.push('<details><summary>智能体规划与思考过程</summary>', '')
        for (const st of m.rag_trace.agent_steps) {
          lines.push(`- **${st.title}**（${st.status}${st.duration_ms != null ? ` · ${st.duration_ms}ms` : ''}）：${st.thought || ''}`)
        }
        lines.push('', '</details>', '')
      }
      lines.push(m.content || '', '')

      if (m.rag_trace?.knowledge_graph?.nodes?.length) {
        const kg = m.rag_trace.knowledge_graph
        lines.push(`### 知识图谱：${kg.title}`, '')
        if (kg.summary) lines.push(kg.summary, '')
        lines.push('| 源实体 | 关系 | 目标实体 |', '|---|---|---|')
        const nMap = new Map(kg.nodes.map((n) => [n.id, n.label]))
        for (const ed of kg.edges) {
          lines.push(`| ${nMap.get(ed.source) || ed.source} | ${ed.relation} | ${nMap.get(ed.target) || ed.target} |`)
        }
        lines.push('')
      }

      if (m.rag_trace?.geo_map?.points?.length) {
        const gm = m.rag_trace.geo_map
        lines.push(`### 时空地理与传播分布：${gm.title}`, '')
        if (gm.timeline_span) lines.push(`> 时间跨度：${gm.timeline_span}`, '')
        if (gm.summary) lines.push(gm.summary, '')
        lines.push('| 地名 | 现代标准地名 | 维度 | 时间 | 关联人物 | 经纬度 (WGS-84) | 学术阐释与文献出处 |', '|---|---|---|---|---|---|---|')
        for (const pt of gm.points) {
          const srcTxt = pt.filename ? `《${pt.filename}》p.${pt.page_number || 1}` : pt.source || ''
          const figTxt = (pt.figures || []).join('、') || '-'
          const tmTxt = pt.time_label || (pt.year ? `${pt.year}年` : '-')
          const dimTxt = pt.dimension || pt.stage_type || '-'
          const evTxt = pt.interpretation || pt.event_summary || pt.context || ''
          lines.push(
            `| ${pt.name} | ${pt.modern_name} | ${dimTxt} | ${tmTxt} | ${figTxt} | ${pt.lat.toFixed(4)}, ${pt.lng.toFixed(4)} | ${evTxt} ${srcTxt} |`
          )
        }
        if (gm.routes?.length) {
          const pName = new Map(gm.points.map((p) => [p.id, p.name]))
          lines.push('', '**传播路径：**')
          for (const rt of gm.routes) {
            lines.push(
              `- #${rt.order || '-'} ${pName.get(rt.from_id) || rt.from_id} → ${pName.get(rt.to_id) || rt.to_id}（${rt.time_label || '时间未详'} · ${rt.label}${rt.actor ? ` · 人物：${rt.actor}` : ''}）${rt.interpretation ? `：${rt.interpretation}` : ''}`
            )
          }
        }
        lines.push('')
      }

      if (m.rag_trace?.images?.length) {
        lines.push('### 关联文献图片索引', '')
        for (const im of m.rag_trace.images) {
          lines.push(`- 图#${im.rank} 《${im.filename}》第 ${im.page_number} 页：${im.caption} (${im.url})`)
        }
        lines.push('')
      }

      if (m.citations?.length) {
        lines.push('### 检索依据与双语片段', '')
        for (const c of m.citations) {
          lines.push(
            `- **[#${c.rank ?? ''}] 《${c.filename}》第 ${c.page_number} 页**（相似度 ${c.similarity ?? '-'}% · ${c.language_name || ''}）：${c.zh_excerpt || c.excerpt}`
          )
        }
        lines.push('')
      }
      lines.push('---', '')
    }
  }
  return lines.join('\n')
}

export function exportRagConversation(
  format: 'md' | 'html' | 'json',
  title: string,
  messages: GlobalRagMessage[]
) {
  const safeBase = (title || '文澜智析问答记录').replace(/[\\/:*?"<>|]+/g, '_').slice(0, 40)
  if (format === 'json') {
    triggerDownload(
      `${safeBase}.json`,
      JSON.stringify({ title, exported_at: new Date().toISOString(), messages }, null, 2),
      'application/json;charset=utf-8'
    )
    return
  }
  if (format === 'md') {
    triggerDownload(`${safeBase}.md`, buildRagMarkdownExport(title, messages), 'text/markdown;charset=utf-8')
    return
  }

  const origin = typeof window !== 'undefined' ? window.location.origin : ''
  const blocks = messages.map((m) => {
    if (m.role === 'user') {
      const atts = (m.attachments || [])
        .map((a) =>
          a.kind === 'image'
            ? `<div style="margin-top:6px"><img src="${origin}${a.url}" style="max-width:260px;border-radius:8px;border:1px solid #cbd5e1" /></div>`
            : `<span style="display:inline-block;padding:2px 8px;border-radius:6px;background:rgba(255,255,255,.2);font-size:12px;margin-top:4px">${a.filename}</span>`
        )
        .join('')
      return `<div class="u-msg"><div class="u-bubble">${m.content.replace(/</g, '&lt;')}${atts}</div></div>`
    }
    const bodyHtml = renderMarkdown(m.content).replace(/src="\/api\//g, `src="${origin}/api/`)
    const kg = m.rag_trace?.knowledge_graph
    const kgHtml = kg?.nodes?.length
      ? `<div class="sec"><h4>知识图谱：${kg.title}</h4><p>${kg.summary || ''}</p></div>`
      : ''
    const citesHtml = m.citations?.length
      ? `<div class="sec"><h4>检索依据 (${m.citations.length}条)</h4><ul>${m.citations
          .map(
            (c) =>
              `<li><strong>[#${c.rank ?? ''}] 《${c.filename}》第 ${c.page_number} 页</strong>（${c.similarity ?? '-'}%）：${c.zh_excerpt || c.excerpt}</li>`
          )
          .join('')}</ul></div>`
      : ''
    return `<div class="a-msg"><div class="a-bubble">${bodyHtml}${kgHtml}${citesHtml}</div></div>`
  })

  const htmlDoc = `<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<title>${title}</title>
<style>
  body { font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; max-width: 920px; margin: 32px auto; padding: 0 20px; color: #0f172a; line-height: 1.65; background: #f8fafc; }
  h1 { font-size: 22px; margin-bottom: 4px; }
  .meta { color: #64748b; font-size: 13px; margin-bottom: 24px; }
  .u-msg { display: flex; justify-content: flex-end; margin: 16px 0; }
  .u-bubble { background: #2563eb; color: #fff; padding: 11px 16px; border-radius: 14px; max-width: 78%; white-space: pre-wrap; }
  .a-bubble { background: #fff; border: 1px solid #e2e8f0; border-radius: 14px; padding: 18px 22px; margin: 12px 0; }
  table { width: 100%; border-collapse: collapse; margin: 12px 0; font-size: 13px; }
  th, td { border: 1px solid #cbd5e1; padding: 7px 10px; text-align: left; }
  th { background: #f1f5f9; }
  blockquote { border-left: 3px solid #2563eb; margin: 10px 0; padding: 6px 12px; background: #f8fafc; color: #334155; }
  .sec { margin-top: 16px; padding-top: 10px; border-top: 1px dashed #cbd5e1; font-size: 13px; }
  img { max-width: 100%; border-radius: 8px; }
</style>
</head>
<body>
  <h1>${title || '文澜智析 · 智能体文献问答报告'}</h1>
  <div class="meta">导出时间：${new Date().toLocaleString()} · 共 ${messages.length} 条记录</div>
  ${blocks.join('\n')}
</body>
</html>`
  triggerDownload(`${safeBase}.html`, htmlDoc, 'text/html;charset=utf-8')
}
