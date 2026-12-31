import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import AIReport, { AIResultBadge } from '../components/AIReport'

const report = {
  status: 'done',
  result: 'rejected',
  confidence: 0.85,
  provider: 'mock',
  model: 'mock-rules-v1',
  prompt_versions: 'verify=v2',
  created_at: '2026-12-01T10:00:00',
  finished_at: '2026-12-01T10:00:05',
  report: {
    summary: '1 of 1 documents need attention.',
    key_issues: ['ielts.pdf: rejected'],
    checks: [],
    embedding_model: 'hash-384',
    documents: [
      {
        document_id: 1,
        filename: 'ielts.pdf',
        result: 'rejected',
        confidence: 0.85,
        checks: [
          { name: 'compliance', status: 'failed', explanation: 'Score 6.0 is below 6.5.', sources: ['S1'], origin: 'llm' },
          { name: 'validity', status: 'passed', explanation: 'Valid.', sources: [], origin: 'rule' },
        ],
        sources: [{ id: 'S1', source: 'language_requirements.md', section: 'Accepted tests', text: 'IELTS 6.5', score: 0.8 }],
        extracted_fields: { overall_score: '6.0', test_date: null },
        warnings: [],
      },
    ],
  },
}

describe('AIReport', () => {
  it('shows result, checks with their sources and the extracted fields', () => {
    render(<AIReport report={report} onRerun={() => {}} />)
    expect(screen.getAllByText('Rejected').length).toBeGreaterThan(0)
    expect(screen.getByText(/Score 6.0 is below 6.5/)).toBeInTheDocument()
    expect(screen.getAllByText(/language_requirements.md › Accepted tests/).length).toBeGreaterThan(0)
    expect(screen.getByText('not found')).toBeInTheDocument()
    expect(screen.getByText(/You make the final decision/)).toBeInTheDocument()
    expect(screen.getAllByText('85% confidence').length).toBeGreaterThan(0)
  })

  it('explains in plain words why a document was flagged and quotes the rule', () => {
    render(<AIReport report={report} onRerun={() => {}} />)
    expect(screen.getByText('Why this document was flagged')).toBeInTheDocument()
    expect(screen.getAllByText(/Admission rules - problem/).length).toBeGreaterThan(0)
    expect(screen.getAllByText('IELTS 6.5').length).toBeGreaterThan(1)
    expect(screen.getByText('Passed checks (1)')).toBeInTheDocument()
  })

  it('can run the check again', () => {
    const onRerun = vi.fn()
    render(<AIReport report={report} onRerun={onRerun} />)
    fireEvent.click(screen.getByRole('button', { name: 'Run again' }))
    expect(onRerun).toHaveBeenCalled()
  })

  it('shows a button when there is no report yet', () => {
    render(<AIReport report={null} onRerun={() => {}} />)
    expect(screen.getByRole('button', { name: 'Run AI check' })).toBeInTheDocument()
  })

  it('badge shows running and error states', () => {
    const { rerender } = render(<AIResultBadge status="running" />)
    expect(screen.getByText('AI checking...')).toBeInTheDocument()
    rerender(<AIResultBadge status="error" />)
    expect(screen.getByText('AI error')).toBeInTheDocument()
  })
})
