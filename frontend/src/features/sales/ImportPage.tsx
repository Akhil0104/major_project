import { Download, FileSpreadsheet, Upload } from 'lucide-react'
import { useEffect, useMemo, useState, type DragEvent, type FormEvent } from 'react'
import { getApiErrorMessage } from '../../api/client'
import {
  commitExcelData,
  downloadExcelTemplate,
  previewExcelData,
  type DatasetType,
  type ExcelPreviewResponse,
} from '../../api/excelAnalyticsApi'
import { getSalesImports, importSales, previewSalesImport } from '../../api/salesApi'
import type { ImportBatchRecord, ImportPreview } from '../../api/types'
import { FormSelect, PageHeader, SecondaryButton, StatusBadge } from '../../components/ui'
import { formatRestaurantTimestamp } from '../workspace/restaurantValidation'
import { useWorkspace } from '../workspace/useWorkspace'

const DATASET_OPTIONS: Array<{ value: DatasetType; label: string }> = [
  { value: 'sales', label: 'Sales lines' },
  { value: 'inventory', label: 'Inventory adjustments' },
  { value: 'expenses', label: 'Operational expenses' },
  { value: 'purchases', label: 'Draft purchase orders' },
  { value: 'customers', label: 'Customers' },
]

type ImportPageProps = {
  embedded?: boolean
  onImported?: () => Promise<void> | void
}

function ImportPage({ embedded = false, onImported }: ImportPageProps = {}) {
  const { restaurant, branches, selectedBranchId } = useWorkspace()
  const canManage = restaurant.role === 'owner' || restaurant.role === 'manager'
  const activeBranches = useMemo(
    () => branches.filter((branch) => branch.is_active),
    [branches],
  )
  const defaultActiveBranchId = activeBranches.find((b) => b.id === selectedBranchId)?.id ?? ''
  const branchScopeKey = `${restaurant.id}:${selectedBranchId}`
  const [branchSelection, setBranchSelection] = useState<{ syncKey: string; value: string }>({
    syncKey: branchScopeKey,
    value: defaultActiveBranchId,
  })
  const branchId =
    branchSelection.syncKey === branchScopeKey ? branchSelection.value : defaultActiveBranchId

  const [datasetType, setDatasetType] = useState<DatasetType>('sales')
  const [file, setFile] = useState<File | null>(null)
  const [dragging, setDragging] = useState(false)
  const [selectedSheet, setSelectedSheet] = useState<string>('')
  const [columnMapping, setColumnMapping] = useState<Record<string, string>>({})

  const [preview, setPreview] = useState<ImportPreview | null>(null)
  const [excelPreview, setExcelPreview] = useState<ExcelPreviewResponse | null>(null)
  const [importBatches, setImportBatches] = useState<ImportBatchRecord[]>([])
  const [reloadToken, setReloadToken] = useState(0)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const importStep = message ? 3 : preview || excelPreview ? 2 : file ? 1 : 0

  useEffect(() => {
    let active = true
    getSalesImports(restaurant.id, branchId ? { branch_id: branchId } : undefined)
      .then((rows) => {
        if (active) setImportBatches(rows)
      })
      .catch(() => {
        if (active) setImportBatches([])
      })
    return () => {
      active = false
    }
  }, [restaurant.id, branchId, reloadToken])

  const useExcelPipeline =
    datasetType !== 'sales' || Boolean(file?.name.toLowerCase().endsWith('.xlsx'))

  async function runPreview(
    targetFile: File,
    opts?: { sheetName?: string; mapping?: Record<string, string> },
  ) {
    if (!canManage) return
    setError(null)
    setMessage(null)
    setBusy(true)
    try {
      if (datasetType !== 'sales' || targetFile.name.toLowerCase().endsWith('.xlsx')) {
        const res = await previewExcelData(restaurant.id, targetFile, {
          dataset_type: datasetType,
          sheet_name: opts?.sheetName ?? (selectedSheet || undefined),
          branch_id: branchId || undefined,
          column_mapping: opts?.mapping ?? (Object.keys(columnMapping).length ? columnMapping : undefined),
        })
        setPreview(null)
        setExcelPreview(res)
        setSelectedSheet(res.selected_sheet)
        setColumnMapping(res.suggested_mapping)
      } else {
        setExcelPreview(null)
        setPreview(await previewSalesImport(restaurant.id, targetFile, branchId || undefined))
      }
    } catch (requestError) {
      setPreview(null)
      setExcelPreview(null)
      setError(getApiErrorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  async function handlePreview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!file) return
    await runPreview(file)
  }

  async function handleImport() {
    if (!canManage) return
    if (!file) return
    if (useExcelPipeline && excelPreview?.can_import) {
      setError(null)
      setBusy(true)
      try {
        const result = await commitExcelData(restaurant.id, file, {
          dataset_type: datasetType,
          sheet_name: excelPreview.selected_sheet,
          branch_id: branchId || undefined,
          column_mapping: columnMapping,
        })
        setMessage(
          `${result.imported_rows} ${result.dataset_type} rows imported from ${result.selected_sheet}.`,
        )
        setExcelPreview(null)
        setFile(null)
        setColumnMapping({})
        setSelectedSheet('')
        setReloadToken((value) => value + 1)
        await onImported?.()
      } catch (requestError) {
        setError(getApiErrorMessage(requestError))
      } finally {
        setBusy(false)
      }
      return
    }
    if (!preview?.valid) return
    setError(null)
    setBusy(true)
    try {
      const result = await importSales(restaurant.id, file, branchId || undefined)
      setMessage(`${result.row_count} sales rows imported successfully.`)
      setPreview(null)
      setFile(null)
      setReloadToken((value) => value + 1)
      await onImported?.()
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  async function handleDownloadTemplate() {
    setError(null)
    try {
      const blob = await downloadExcelTemplate(restaurant.id, datasetType)
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = `bizmind_${datasetType}_template.xlsx`
      link.click()
      URL.revokeObjectURL(url)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    }
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault()
    setDragging(false)
    const dropped = event.dataTransfer.files?.[0] ?? null
    if (dropped) {
      setFile(dropped)
      setPreview(null)
      setExcelPreview(null)
      setMessage(null)
      setSelectedSheet('')
      setColumnMapping({})
    }
  }

  return (
    <section className="max-w-4xl space-y-6">
      {!embedded ? (
        <PageHeader
          actions={
            <SecondaryButton onClick={() => void handleDownloadTemplate()} type="button">
              <Download aria-hidden="true" size={15} />
              Download Excel template
            </SecondaryButton>
          }
          description="Upload .xlsx workbooks or .csv files, map columns, validate rows, and commit verified records to PostgreSQL."
          eyebrow={`${restaurant.name} · Data import`}
          title="Import sales data"
        />
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-bm-text">Import sales data</h2>
            <p className="text-xs text-bm-muted">
              Upload .xlsx workbooks or .csv files, map columns, validate rows, and commit verified records for {restaurant.name}.
            </p>
          </div>
          <SecondaryButton onClick={() => void handleDownloadTemplate()} type="button">
            <Download aria-hidden="true" size={15} />
            Download Excel template
          </SecondaryButton>
        </div>
      )}

      {!canManage && (
        <div className="rounded-xl border border-bm-border bg-slate-50 px-4 py-3 text-sm text-bm-muted">
          Your role is <span className="font-semibold text-bm-text">{restaurant.role}</span>. Only restaurant owners and managers can upload or commit dataset imports.
        </div>
      )}

      <div
        aria-label={`Import progress: step ${importStep + 1} of 4`}
        className="bm-operation-toolbar grid grid-cols-4 gap-2 p-3"
        role="status"
      >
        {['Upload', 'File selected', 'Preview', 'Complete'].map((label, index) => (
          <div
            className={`rounded-lg px-2 py-2 text-center text-xs font-semibold transition ${
              index === importStep
                ? 'bg-bm-navy-900 text-white'
                : index < importStep
                  ? 'bg-bm-blue-100 text-bm-blue-700'
                  : 'text-bm-muted'
            }`}
            key={label}
          >
            {index + 1}. {label}
          </div>
        ))}
      </div>

      <div
        className="bm-import-step rounded-2xl border border-bm-border bg-white p-6 shadow-bm-card"
        data-step="upload"
      >
        <div className="bm-operation-toolbar flex flex-wrap items-center justify-between gap-2 p-4">
          <p className="text-sm font-semibold text-bm-text">Upload Excel (.xlsx) or CSV (.csv)</p>
          <StatusBadge tone="info">Max 5 MB · 5,000 rows</StatusBadge>
        </div>
        <p className="mt-1 text-xs leading-5 text-bm-muted">
          Required sales columns: <code>business_date,item_name,quantity,unit_price</code>. Switch
          dataset type below to import inventory, expenses, purchases, or customers.
        </p>

        <form className="mt-5 space-y-4" onSubmit={handlePreview}>
          <div className="grid gap-4 sm:grid-cols-2">
            <FormSelect
              disabled={busy || !canManage}
              label="Dataset type"
              onChange={(event) => {
                setDatasetType(event.target.value as DatasetType)
                setPreview(null)
                setExcelPreview(null)
                setColumnMapping({})
              }}
              value={datasetType}
            >
              {DATASET_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </FormSelect>

            {activeBranches.length > 0 && (
              <FormSelect
                disabled={busy || !canManage}
                label="Target branch (optional)"
                onChange={(event) => {
                  setBranchSelection({ syncKey: branchScopeKey, value: event.target.value })
                  setPreview(null)
                  setExcelPreview(null)
                }}
                value={branchId}
              >
                <option value="">Restaurant-wide / unassigned</option>
                {activeBranches.map((branch) => (
                  <option key={branch.id} value={branch.id}>
                    {branch.name}
                  </option>
                ))}
              </FormSelect>
            )}
          </div>

          <div
            className={`rounded-xl border-2 border-dashed p-5 text-center transition ${
              dragging ? 'border-bm-blue-600 bg-bm-blue-100/20' : 'border-bm-border bg-slate-50/60'
            }`}
            onDragLeave={() => setDragging(false)}
            onDragOver={(event) => {
              event.preventDefault()
              setDragging(true)
            }}
            onDrop={handleDrop}
          >
            <Upload aria-hidden="true" className="mx-auto text-bm-muted" size={20} />
            <label className="mt-2 block cursor-pointer text-sm font-medium text-bm-text">
              Choose a CSV or Excel file
              <input
                accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                className="mt-2 block w-full rounded-lg border border-bm-border bg-white p-2 text-sm file:mr-4 file:rounded-md file:border-0 file:bg-bm-blue-100 file:px-3 file:py-2 file:text-sm file:font-semibold file:text-bm-blue-700"
                disabled={!canManage}
                onChange={(event) => {
                  setFile(event.target.files?.[0] ?? null)
                  setPreview(null)
                  setExcelPreview(null)
                  setMessage(null)
                  setSelectedSheet('')
                  setColumnMapping({})
                }}
                required
                type="file"
              />
            </label>
            {file && (
              <p className="mt-2 inline-flex items-center gap-1.5 text-xs font-medium text-bm-text">
                <FileSpreadsheet aria-hidden="true" size={14} />
                {file.name}
              </p>
            )}
          </div>

          <button
            className="rounded-lg bg-bm-blue-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-bm-navy-900 disabled:opacity-60"
            disabled={!file || busy || !canManage}
            type="submit"
          >
            {busy ? 'Validating...' : 'Preview import'}
          </button>
        </form>
      </div>

      {busy && (
        <div
          aria-label="Processing import file"
          className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200"
          role="progressbar"
        >
          <div className="bm-skeleton h-full w-2/3 rounded-full bg-bm-blue-600" />
        </div>
      )}
      {error && (
        <p aria-live="assertive" className="rounded-lg bg-red-50 p-4 text-sm text-red-800" role="alert">
          {error}
        </p>
      )}
      {message && (
        <p
          aria-live="polite"
          className="bm-import-step rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm font-medium text-emerald-900"
          role="status"
        >
          {message}
        </p>
      )}

      {preview && (
        <section
          className="bm-import-step rounded-2xl border border-bm-border bg-white p-6 shadow-bm-card"
          data-step="preview"
        >
          <h3 className="font-semibold text-bm-text">
            {preview.valid ? 'File is ready to import' : 'Review validation issues'}
          </h3>
          <p className="mt-2 text-sm text-bm-muted">{preview.row_count} valid data rows found.</p>
          {preview.issues.length > 0 && (
            <ul aria-live="polite" className="mt-4 space-y-2 text-sm text-red-700">
              {preview.issues.map((issue, index) => (
                <li key={`${issue.row}-${index}`}>
                  {issue.row > 0 ? `Row ${issue.row}: ` : ''}
                  {issue.message}
                </li>
              ))}
            </ul>
          )}
          {preview.valid && (
            <button
              className="mt-5 rounded-lg border border-bm-blue-700 px-5 py-2.5 text-sm font-semibold text-bm-blue-700 hover:bg-bm-blue-100/40 disabled:opacity-60"
              disabled={busy}
              onClick={() => void handleImport()}
              type="button"
            >
              Import {preview.row_count} rows
            </button>
          )}
        </section>
      )}

      {excelPreview && (
        <section
          className="bm-import-step space-y-4 rounded-2xl border border-bm-border bg-white p-6 shadow-bm-card"
          data-step="mapping"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-semibold text-bm-text">
              Excel preview — {excelPreview.selected_sheet}
            </h3>
            <div className="flex flex-wrap gap-2">
              <StatusBadge tone="neutral">Total: {excelPreview.total_rows}</StatusBadge>
              <StatusBadge tone="success">Valid: {excelPreview.valid_rows}</StatusBadge>
              <StatusBadge tone={excelPreview.rejected_rows > 0 ? 'critical' : 'neutral'}>
                Rejected: {excelPreview.rejected_rows}
              </StatusBadge>
              <StatusBadge tone={excelPreview.duplicate_rows > 0 ? 'warning' : 'neutral'}>
                Duplicates: {excelPreview.duplicate_rows}
              </StatusBadge>
            </div>
          </div>

          {excelPreview.sheets.length > 1 && (
            <FormSelect
              label="Worksheet"
              onChange={(event) => {
                const nextSheet = event.target.value
                setSelectedSheet(nextSheet)
                if (file) void runPreview(file, { sheetName: nextSheet, mapping: {} })
              }}
              value={excelPreview.selected_sheet}
            >
              {excelPreview.sheets.map((sheet) => (
                <option key={sheet} value={sheet}>
                  {sheet}
                </option>
              ))}
            </FormSelect>
          )}

          <div className="grid gap-3 sm:grid-cols-2">
            {[...excelPreview.required_fields, ...excelPreview.optional_fields].map((field) => (
              <FormSelect
                key={field}
                label={`${field}${excelPreview.required_fields.includes(field) ? ' *' : ''}`}
                onChange={(event) => {
                  const nextMap = { ...columnMapping, [field]: event.target.value }
                  setColumnMapping(nextMap)
                  if (file) void runPreview(file, { mapping: nextMap })
                }}
                value={columnMapping[field] ?? ''}
              >
                <option value="">-- Unmapped --</option>
                {excelPreview.columns.map((col) => (
                  <option key={col} value={col}>
                    {col} ({excelPreview.inferred_types[col] ?? 'text'})
                  </option>
                ))}
              </FormSelect>
            ))}
          </div>

          {excelPreview.sample_rows.length > 0 && (
            <div className="overflow-x-auto rounded-lg border border-bm-border">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-bm-border bg-slate-50 uppercase text-bm-muted">
                  <tr>
                    {excelPreview.columns.map((col) => (
                      <th className="px-3 py-2 font-semibold" key={col}>
                        {col}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-bm-border">
                  {excelPreview.sample_rows.map((row, idx) => (
                    <tr key={idx}>
                      {excelPreview.columns.map((col) => (
                        <td className="px-3 py-2 text-bm-text" key={col}>
                          {row[col] ?? ''}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {excelPreview.row_errors.length > 0 && (
            <ul aria-live="polite" className="space-y-1 text-xs text-red-700">
              {excelPreview.row_errors.map((err, idx) => (
                <li key={`${err.row}-${idx}`}>
                  {err.row > 0 ? `Row ${err.row}: ` : ''}
                  {err.field ? `[${err.field}] ` : ''}
                  {err.message}
                </li>
              ))}
            </ul>
          )}

          {excelPreview.is_duplicate_batch && (
            <p className="text-xs font-medium text-amber-700">
              This worksheet/file checksum was already imported for the selected branch.
            </p>
          )}

          {excelPreview.can_import && (
            <button
              className="rounded-lg border border-bm-blue-700 px-5 py-2.5 text-sm font-semibold text-bm-blue-700 hover:bg-bm-blue-100/40 disabled:opacity-60"
              disabled={busy}
              onClick={() => void handleImport()}
              type="button"
            >
              Confirm &amp; import {excelPreview.valid_rows} rows
            </button>
          )}
        </section>
      )}

      <section className="rounded-2xl border border-bm-border bg-white p-6 shadow-bm-card">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-base font-semibold text-bm-text">Recent CSV import batches</h3>
            <p className="mt-1 text-xs text-bm-muted">
              Tracks previously imported CSV &amp; Excel files and SHA-256 fingerprints to prevent duplicate rows.
            </p>
          </div>
          <StatusBadge tone="neutral">{importBatches.length} batches</StatusBadge>
        </div>

        {importBatches.length === 0 ? (
          <p className="mt-4 text-sm text-bm-muted">No CSV import batches recorded yet.</p>
        ) : (
          <div className="mt-4 overflow-x-auto rounded-lg border border-bm-border">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-bm-border bg-slate-50 text-xs uppercase tracking-wide text-bm-muted">
                <tr>
                  <th className="px-4 py-2.5 font-semibold">Filename</th>
                  <th className="px-4 py-2.5 font-semibold">Scope</th>
                  <th className="px-4 py-2.5 font-semibold">Rows</th>
                  <th className="px-4 py-2.5 font-semibold">Checksum</th>
                  <th className="px-4 py-2.5 font-semibold">Imported at</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-bm-border">
                {importBatches.map((batch) => (
                  <tr key={batch.id}>
                    <td className="px-4 py-2.5 font-medium text-bm-text">{batch.filename}</td>
                    <td className="px-4 py-2.5">
                      <StatusBadge tone={batch.branch_name ? 'info' : 'neutral'}>
                        {batch.branch_name ?? 'Restaurant-wide'}
                      </StatusBadge>
                    </td>
                    <td className="px-4 py-2.5 text-bm-text">{batch.row_count}</td>
                    <td className="px-4 py-2.5 font-mono text-xs text-bm-muted">
                      {batch.file_sha256 ? `${batch.file_sha256.slice(0, 12)}...` : '—'}
                    </td>
                    <td className="px-4 py-2.5 text-xs text-bm-muted">
                      {formatRestaurantTimestamp(batch.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </section>
  )
}

export default ImportPage
