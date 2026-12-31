import { useState } from 'react'
import { formatDate } from '../api'

const RESULT_LABELS = {
  verified: 'Verified',
  needs_review: 'Needs review',
  rejected: 'Rejected',
}

const STATUS_ICONS = { passed: '✓', failed: '✗', unknown: '?' }

// Plain-language names for the checks, so reviewers without technical background understand them
const CHECK_LABELS = {
  readability: 'Readability',
  completeness: 'Required information',
  'document type': 'Document type',
  validity: 'Validity dates',
  plausibility: 'Plausible dates',
  compliance: 'Admission rules',
  authenticity: 'Values fit together',
  'name consistency': 'Name on all documents',
  'date of birth consistency': 'Date of birth on all documents',
}

function checkLabel(name) {
  return CHECK_LABELS[name] || name
}

export function AIResultBadge({ result, status }) {
  if (status === 'running') return <span className="badge badge-running">AI checking...</span>
  if (status === 'error') return <span className="badge">AI error</span>
  if (!result) return <span className="muted small">-</span>
  return <span className={`badge badge-ai-${result}`}>{RESULT_LABELS[result]}</span>
}

function Confidence({ value }) {
  if (value === null || value === undefined) return null
  const percent = Math.round(value * 100)
  return (
    <span className="confidence" title="How sure the AI is about its result">
      <span className="confidence-bar">
        <span style={{ width: `${percent}%` }} />
      </span>
      {percent}% confidence
    </span>
  )
}

function CheckList({ checks, sources }) {
  return (
    <ul className="checks">
      {checks.map((c, i) => (
        <li key={i} className={`check check-${c.status}`}>
          <span className="check-icon">{STATUS_ICONS[c.status]}</span>
          <span>
            <strong>{checkLabel(c.name)}</strong>
            {c.origin === 'rule' && <span className="tag">rule</span>}
            {c.explanation && <> - {c.explanation}</>}
            {c.sources?.length > 0 && (
              <span className="cites">
                {c.sources.map((id) => {
                  const source = sources?.find((s) => s.id === id)
                  return (
                    <span key={id} className="cite" title={source ? source.text : ''}>
                      [{id}] {source ? `${source.source} › ${source.section}` : ''}
                    </span>
                  )
                })}
              </span>
            )}
          </span>
        </li>
      ))}
    </ul>
  )
}

function DocumentResult({ doc }) {
  const [open, setOpen] = useState(doc.result !== 'verified')
  const fields = Object.entries(doc.extracted_fields || {})
  const problems = (doc.checks || []).filter((c) => c.status !== 'passed')
  const passed = (doc.checks || []).filter((c) => c.status === 'passed')
  return (
    <div className="ai-doc">
      <button className="ai-doc-head" onClick={() => setOpen(!open)} aria-expanded={open}>
        <span>{open ? '▾' : '▸'}</span>
        <strong>{doc.filename}</strong>
        <AIResultBadge result={doc.result} />
        <Confidence value={doc.confidence} />
      </button>
      {open && (
        <div className="ai-doc-body">
          {doc.summary && <p>{doc.summary}</p>}
          {problems.length > 0 && (
            <div className="flag-reason">
              <h4>Why this document was flagged</h4>
              <ul>
                {problems.map((c, i) => (
                  <li key={i}>
                    <strong>
                      {checkLabel(c.name)} - {c.status === 'failed' ? 'problem' : 'could not be checked'}:
                    </strong>{' '}
                    {c.explanation}
                    {(c.sources || []).map((id) => {
                      const source = doc.sources?.find((s) => s.id === id)
                      return (
                        source && (
                          <blockquote key={id} className="rule-quote">
                            <span className="small">
                              Rule from {source.source} › {source.section}:
                            </span>
                            <br />
                            {source.text}
                          </blockquote>
                        )
                      )
                    })}
                  </li>
                ))}
              </ul>
              <p className="muted small">
                Please compare this with the document before you decide.
              </p>
            </div>
          )}
          {passed.length > 0 && problems.length > 0 ? (
            <details>
              <summary>Passed checks ({passed.length})</summary>
              <CheckList checks={passed} sources={doc.sources} />
            </details>
          ) : (
            <CheckList checks={doc.checks} sources={doc.sources} />
          )}

          {fields.length > 0 && (
            <>
              <h4>Extracted data</h4>
              <dl className="fields">
                {fields.map(([name, value]) => (
                  <div key={name}>
                    <dt>{name.replaceAll('_', ' ')}</dt>
                    <dd>{value ?? <span className="muted">not found</span>}</dd>
                  </div>
                ))}
              </dl>
            </>
          )}

          {doc.sources?.length > 0 && (
            <details>
              <summary>Knowledge base sources used ({doc.sources.length})</summary>
              {doc.sources.map((s) => (
                <blockquote key={s.id}>
                  <strong>
                    [{s.id}] {s.source} › {s.section}
                  </strong>{' '}
                  <span className="muted small">similarity {s.score}</span>
                  <p>{s.text}</p>
                </blockquote>
              ))}
            </details>
          )}

          <p className="muted small">
            Text read with: {doc.text_method || '-'} ({doc.text_length} characters). Detected type:{' '}
            {doc.detected_type?.replaceAll('_', ' ')}.
          </p>
          {doc.warnings?.length > 0 && (
            <p className="warning small">Guardrail notes: {doc.warnings.join('; ')}</p>
          )}
        </div>
      )}
    </div>
  )
}

export default function AIReport({ report, onRerun, busy }) {
  if (!report) {
    return (
      <section className="card">
        <h2>AI verification</h2>
        <p className="muted">No AI check has been run for this application yet.</p>
        <button onClick={onRerun} disabled={busy}>
          Run AI check
        </button>
      </section>
    )
  }

  const full = report.report
  return (
    <section className="card ai-report">
      <div className="ai-head">
        <h2>AI verification</h2>
        <AIResultBadge result={report.result} status={report.status} />
        <Confidence value={report.confidence} />
        <button className="secondary" onClick={onRerun} disabled={busy || report.status === 'running'}>
          Run again
        </button>
      </div>
      <p className="disclaimer">
        This is a recommendation from the AI. You make the final decision. If you decide differently, please
        explain why.
      </p>

      {report.status === 'running' && <p>The documents are being checked. This page updates by itself.</p>}
      {report.status === 'error' && <p className="error">The AI check failed: {report.error}</p>}

      {full && (
        <>
          <p>
            <strong>Summary:</strong> {full.summary}
          </p>
          {full.key_issues?.length > 0 && (
            <ul>
              {full.key_issues.map((issue, i) => (
                <li key={i}>{issue}</li>
              ))}
            </ul>
          )}
          {full.checks?.length > 0 && (
            <>
              <h4>Checks across all documents</h4>
              <CheckList checks={full.checks} />
            </>
          )}
          <h4>Documents</h4>
          {full.documents.map((doc) => (
            <DocumentResult key={`${doc.document_id}-${doc.filename}`} doc={doc} />
          ))}
        </>
      )}

      <p className="muted small">
        Model: {report.provider} / {report.model || '-'} · Prompts: {report.prompt_versions || '-'}
        {full?.embedding_model && <> · Embeddings: {full.embedding_model}</>} · Checked{' '}
        {formatDate(report.finished_at || report.created_at)}
      </p>
    </section>
  )
}
