import type { ReactNode } from 'react'

function renderInline(text: string, onNavigate?: (path: string) => void): ReactNode[] {
  const tokens = text.split(/(\[[^\]]+\]\(\/[^)\s]+\)|\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g)
  return tokens.map((token, idx) => {
    const linkMatch = token.match(/^\[([^\]]+)\]\((\/[^)\s]+)\)$/)
    if (linkMatch) {
      const label = linkMatch[1]
      const targetPath = linkMatch[2]
      if (onNavigate) {
        return (
          <button
            className="font-semibold text-bm-blue-700 underline underline-offset-2 hover:text-bm-navy-900"
            key={idx}
            onClick={() => onNavigate(targetPath)}
            type="button"
          >
            {label}
          </button>
        )
      }
      return (
        <span className="font-semibold text-bm-blue-700 underline underline-offset-2" key={idx}>
          {label}
        </span>
      )
    }
    if (token.startsWith('**') && token.endsWith('**') && token.length > 4) {
      return (
        <strong className="font-semibold" key={idx}>
          {token.slice(2, -2)}
        </strong>
      )
    }
    if (token.startsWith('`') && token.endsWith('`') && token.length > 2) {
      return (
        <code
          className="rounded bg-slate-200/80 px-1.5 py-0.5 font-mono text-[12px] text-slate-900"
          key={idx}
        >
          {token.slice(1, -1)}
        </code>
      )
    }
    if (token.startsWith('*') && token.endsWith('*') && token.length > 2) {
      return (
        <em className="italic" key={idx}>
          {token.slice(1, -1)}
        </em>
      )
    }
    return token
  })
}

function isTableSeparator(line: string) {
  return /^\|?(\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?$/.test(line.trim())
}

function parseTableRow(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, '')
    .replace(/\|$/, '')
    .split('|')
    .map((cell) => cell.trim())
}

export function MarkdownMessage({
  content,
  onNavigate,
}: {
  content: string
  onNavigate?: (path: string) => void
}) {
  const lines = content.split(/\r?\n/)
  const blocks: ReactNode[] = []
  let i = 0

  while (i < lines.length) {
    const line = lines[i]
    const trimmed = line.trim()

    if (!trimmed) {
      i += 1
      continue
    }

    if (
      trimmed.includes('|') &&
      i + 1 < lines.length &&
      isTableSeparator(lines[i + 1])
    ) {
      const headers = parseTableRow(trimmed)
      i += 2
      const rows: string[][] = []
      while (i < lines.length && lines[i].trim().includes('|')) {
        rows.push(parseTableRow(lines[i]))
        i += 1
      }
      blocks.push(
        <div className="my-2 overflow-x-auto rounded-lg border border-slate-200 bg-white" key={`tbl-${i}`}>
          <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
            <thead className="bg-slate-50 font-semibold text-slate-700">
              <tr>
                {headers.map((header, hIdx) => (
                  <th className="whitespace-nowrap px-3 py-2" key={hIdx}>
                    {renderInline(header, onNavigate)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 tabular-nums">
              {rows.map((row, rIdx) => (
                <tr key={rIdx}>
                  {headers.map((_h, cIdx) => (
                    <td className="px-3 py-2 text-slate-700" key={cIdx}>
                      {renderInline(row[cIdx] ?? '', onNavigate)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      )
      continue
    }

    const headingMatch = trimmed.match(/^(#{1,3})\s+(.*)$/)
    if (headingMatch) {
      const level = headingMatch[1].length
      const headingClass =
        level === 1
          ? 'mt-2 text-base font-semibold'
          : level === 2
            ? 'mt-2 text-sm font-semibold'
            : 'mt-1.5 text-sm font-medium'
      blocks.push(
        <p className={headingClass} key={`hd-${i}`}>
          {renderInline(headingMatch[2], onNavigate)}
        </p>,
      )
      i += 1
      continue
    }

    if (/^[-*]\s+/.test(trimmed)) {
      const items: string[] = []
      while (i < lines.length && /^[-*]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^[-*]\s+/, ''))
        i += 1
      }
      blocks.push(
        <ul className="my-1.5 list-disc space-y-1 pl-5" key={`ul-${i}`}>
          {items.map((item, idx) => (
            <li key={idx}>{renderInline(item, onNavigate)}</li>
          ))}
        </ul>,
      )
      continue
    }

    if (/^\d+\.\s+/.test(trimmed)) {
      const items: string[] = []
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^\d+\.\s+/, ''))
        i += 1
      }
      blocks.push(
        <ol className="my-1.5 list-decimal space-y-1 pl-5" key={`ol-${i}`}>
          {items.map((item, idx) => (
            <li key={idx}>{renderInline(item, onNavigate)}</li>
          ))}
        </ol>,
      )
      continue
    }

    blocks.push(
      <p className="whitespace-pre-wrap" key={`p-${i}`}>
        {renderInline(line, onNavigate)}
      </p>,
    )
    i += 1
  }

  return <div className="space-y-1.5">{blocks}</div>
}
