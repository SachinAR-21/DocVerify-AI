// End-to-end tests of the main user flows in a real browser:
// applicant uploads -> AI verification -> reviewer reads the report and decides -> admin sees the audit log.
import { expect, test } from '@playwright/test'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const SAMPLES = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../samples')
const RUN = Date.now().toString(36)
const APPLICANT = { name: 'Priya Raman', email: `e2e-${RUN}@example.com`, password: 'E2eTest123' }
const PROGRAMME = `MSc Data Science E2E ${RUN}`
const DOCUMENTS = {
  'Degree certificate': 'degree_valid.pdf',
  'Transcript of records': 'transcript_valid.pdf',
  'Language certificate': 'ielts_low_score.pdf', // IELTS 6.0, the AI should reject it
  'Passport / ID card': 'passport_sample.pdf',
}

async function login(page, email, password) {
  await page.goto('/login')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Log in' }).click()
}

test.describe.configure({ mode: 'serial' })

test('wrong password shows an error', async ({ page }) => {
  await login(page, 'admin@example.com', 'WrongPassword1')
  await expect(page.getByText('Wrong email or password')).toBeVisible()
})

test('applicant registers, uploads documents and submits', async ({ page }) => {
  await page.goto('/register')
  await page.getByLabel('Full name').fill(APPLICANT.name)
  await page.getByLabel('Email').fill(APPLICANT.email)
  await page.locator('input[type=password]').first().fill(APPLICANT.password)
  await page.getByLabel('Repeat password').fill(APPLICANT.password)
  await page.getByRole('button', { name: 'Register' }).click()
  await expect(page).toHaveURL(/\/applications$/)

  await page.getByPlaceholder('e.g. MSc Data Science').fill(PROGRAMME)
  await page.getByRole('button', { name: 'Create' }).click()
  await expect(page).toHaveURL(/\/applications\/\d+/)

  // submit is not possible while required documents are missing
  await expect(page.getByRole('button', { name: 'Submit application' })).toBeDisabled()

  for (const [type, file] of Object.entries(DOCUMENTS)) {
    await page.locator('select').selectOption({ label: `${type} (required)` })
    await page.locator('input[type=file]').setInputFiles(path.join(SAMPLES, file))
    await page.getByRole('button', { name: 'Upload' }).click()
    await expect(page.getByText(`${file} was uploaded`)).toBeVisible()
  }
  await expect(page.getByText('All required documents are uploaded.')).toBeVisible()
  await page.getByRole('button', { name: 'Submit application' }).click()
  await expect(page.getByText('Your application was submitted')).toBeVisible()

  // the AI result is only for staff
  await expect(page.getByText('AI verification')).toHaveCount(0)
})

test('reviewer sees the AI report and must justify an override', async ({ page }) => {
  await login(page, 'reviewer@example.com', 'Review12345')
  await expect(page).toHaveURL(/\/review$/)
  await page.getByPlaceholder('Search...').fill(RUN)
  const row = page.getByRole('row', { name: new RegExp(PROGRAMME) })
  await expect(row.getByText('Rejected')).toBeVisible({ timeout: 60_000 })
  await row.getByRole('link', { name: 'Open' }).click()

  await expect(page.getByText('Summary:')).toBeVisible({ timeout: 60_000 })
  await expect(page.getByText(/below the minimum of 6\.5/).first()).toBeVisible()
  await expect(page.getByText(/language_requirements\.md/).first()).toBeVisible()
  await expect(page.getByText(/You make the final decision/)).toBeVisible()

  await page.getByRole('button', { name: 'Start review' }).click()
  await page.getByRole('button', { name: 'Save decision' }).click() // accept without a reason
  await expect(page.getByText(/Please explain why you decide differently/)).toBeVisible()
  await page.locator('textarea').fill('E2E test: the applicant sent a newer certificate.')
  await page.getByRole('button', { name: 'Save decision' }).click()
  await expect(page.getByText('Decision saved.')).toBeVisible()
})

test('admin sees the AI run, the override, the knowledge base and the prompts', async ({ page }) => {
  await login(page, 'admin@example.com', 'Admin12345')
  await expect(page).toHaveURL(/\/admin$/)

  await page.getByRole('button', { name: 'Audit log' }).click()
  await page.getByPlaceholder('e.g. login, access_denied').fill('ai_override')
  await expect(page.getByText(/E2E test: the applicant sent a newer certificate/).first()).toBeVisible()

  await page.getByRole('button', { name: 'Knowledge base' }).click()
  await expect(page.getByRole('cell', { name: 'language_requirements.md' })).toBeVisible()

  await page.getByRole('button', { name: 'Prompts', exact: true }).click()
  await page.getByRole('button', { name: 'v2' }).click()
  await expect(page.getByText(/careful document verification assistant/)).toBeVisible()
})

test('applicant can not open reviewer or admin pages', async ({ page }) => {
  await login(page, APPLICANT.email, APPLICANT.password)
  await expect(page).toHaveURL(/\/applications$/)
  await page.goto('/admin')
  await expect(page).toHaveURL(/\/applications$/)
  await page.goto('/review')
  await expect(page).toHaveURL(/\/applications$/)
})
