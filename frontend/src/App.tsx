import { useEffect, useMemo, useState } from 'react'
import './App.css'

const API = (import.meta.env.VITE_API_URL || 'http://localhost:8000/api').replace(/\/+$/, '')
const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

type Entry = {
  id: number
  employee: number
  employee_name: string
  date: string
  status: string
  brand: number | null
  brand_name: string | null
  process: number | null
  process_name: string | null
}

type Conflict = {
  id: number
  date: string
  severity: string
  category: string
  message: string
}

type Roster = {
  id: number
  month: string
  status: string
  entries: Entry[]
  conflicts: Conflict[]
}

type GenerationChange = {
  date: string
  employee: number
  employee_name: string
  previous: string[]
  current: string[]
}

type GenerationChanges = {
  compared_to_existing: boolean
  added_assignments: number
  removed_assignments: number
  changed_employee_days: number
  items: GenerationChange[]
}

type GeneratedRoster = Roster & { generation_changes: GenerationChanges }

type Dashboard = {
  pods: number
  employees: number
  brands: number
  processes: number
  assignments: number
  relief_eligibilities: number
  latest_roster: Pick<Roster, 'id' | 'month' | 'status'> | null
}

type RosterUpdate = Pick<Roster, 'id' | 'month' | 'status' | 'conflicts'> & {
  detail?: string
  changed_employee?: number
  changed_date?: string
  entries?: Entry[]
}

type Employee = {
  id: number
  name: string
  pod: number
  pod_name: string
  preferred_weekly_off: number
  weekly_off_days: number[]
}

type Pod = { id: number; name: string; lead_name: string | null }
type Brand = { id: number; name: string }
type Process = { id: number; name: string; code: string }
type Assignment = {
  id: number
  employee: number
  employee_name: string
  brand: number
  brand_name: string
  process: number
  process_name: string
  coverage_role: 'PRIMARY' | 'RELIEF'
}
type Unavailability = {
  id: number
  employee: number
  employee_name: string
  start_date: string
  end_date: string
  type: string
  approved: boolean
}
type Holiday = { id: number; date: string; name: string }
type OperatingMode = 'ALL_DAYS' | 'DAILY_EXCEPT_HOLIDAYS' | 'WEEKDAYS_AND_SATURDAY' | 'CUSTOM'
type BrandProcessRule = {
  id: number
  brand: number
  brand_name: string
  process: number
  process_name: string
  operating_mode: OperatingMode
  minimum_staffing: number
  effective_from: string | null
  effective_to: string | null
  custom_days: number[]
}
type ViewName = 'company' | 'pod' | 'brand' | 'process' | 'employee'
type ConflictSeverity = 'ERROR' | 'WARNING'
const CONFLICTS_PER_PAGE = 10
const OPERATING_MODES: { value: OperatingMode; label: string }[] = [
  { value: 'ALL_DAYS', label: 'Every day' },
  { value: 'DAILY_EXCEPT_HOLIDAYS', label: 'Every day except public holidays' },
  { value: 'WEEKDAYS_AND_SATURDAY', label: 'Monday to Saturday, except public holidays' },
  { value: 'CUSTOM', label: 'Custom weekdays' },
]

function App() {
  const [month, setMonth] = useState(() => '2026-12')
  const [dashboard, setDashboard] = useState<Dashboard | null>(null)
  const [roster, setRoster] = useState<Roster | null>(null)
  const [generationChanges, setGenerationChanges] = useState<GenerationChanges | null>(null)
  const [employees, setEmployees] = useState<Employee[]>([])
  const [pods, setPods] = useState<Pod[]>([])
  const [brands, setBrands] = useState<Brand[]>([])
  const [processes, setProcesses] = useState<Process[]>([])
  const [rules, setRules] = useState<BrandProcessRule[]>([])
  const [assignments, setAssignments] = useState<Assignment[]>([])
  const [unavailability, setUnavailability] = useState<Unavailability[]>([])
  const [holidays, setHolidays] = useState<Holiday[]>([])
  const [view, setView] = useState<ViewName>('company')
  const [selectedPod, setSelectedPod] = useState<number | ''>('')
  const [selectedBrand, setSelectedBrand] = useState<number | ''>('')
  const [selectedProcess, setSelectedProcess] = useState<number | ''>('')
  const [selectedEmployee, setSelectedEmployee] = useState<number | ''>('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [conflictSeverity, setConflictSeverity] = useState<ConflictSeverity>('ERROR')
  const [conflictPage, setConflictPage] = useState(1)
  const [editContext, setEditContext] = useState<{ employee: number; day: number } | null>(null)
  const [editBrand, setEditBrand] = useState<number | ''>('')
  const [editProcesses, setEditProcesses] = useState<number[]>([])
  const [requirementsOpen, setRequirementsOpen] = useState(false)
  const [requirementsSaving, setRequirementsSaving] = useState(false)
  const [ruleBrand, setRuleBrand] = useState<number | ''>('')
  const [ruleProcess, setRuleProcess] = useState<number | ''>('')
  const [ruleMode, setRuleMode] = useState<OperatingMode>('ALL_DAYS')
  const [ruleMinimum, setRuleMinimum] = useState(1)
  const [ruleCustomDays, setRuleCustomDays] = useState<number[]>([])
  const [ruleEffectiveFrom, setRuleEffectiveFrom] = useState('')
  const [ruleEffectiveTo, setRuleEffectiveTo] = useState('')

  const loadBase = async () => {
    const [dashboardResponse, employeeResponse, podResponse, brandResponse, processResponse, assignmentResponse, unavailabilityResponse, holidayResponse, rulesResponse] = await Promise.all([
      fetch(`${API}/dashboard/`),
      fetch(`${API}/employees/`),
      fetch(`${API}/pods/`),
      fetch(`${API}/brands/`),
      fetch(`${API}/processes/`),
      fetch(`${API}/assignments/`),
      fetch(`${API}/unavailability/`),
      fetch(`${API}/holidays/`),
      fetch(`${API}/rules/`),
    ])
    const dashboardData: Dashboard = await dashboardResponse.json()
    setDashboard(dashboardData)
    setEmployees(await employeeResponse.json())
    setPods(await podResponse.json())
    setBrands(await brandResponse.json())
    setProcesses(await processResponse.json())
    setAssignments(await assignmentResponse.json())
    setUnavailability(await unavailabilityResponse.json())
    setHolidays(await holidayResponse.json())
    setRules(await rulesResponse.json())
    if (dashboardData.latest_roster) {
      const rosterResponse = await fetch(`${API}/rosters/${dashboardData.latest_roster.id}/`)
      if (!rosterResponse.ok) throw new Error('Could not load the latest roster')
      setRoster(await rosterResponse.json())
      setMonth(dashboardData.latest_roster.month.slice(0, 7))
    }
  }

  useEffect(() => {
    loadBase().catch(err => {
      setError(err instanceof Error ? err.message : 'Could not load roster data')
    })
  }, [])

  useEffect(() => {
    if (!selectedPod && pods.length) setSelectedPod(pods[0].id)
    if (!selectedBrand && brands.length) setSelectedBrand(brands[0].id)
    if (!selectedProcess && processes.length) setSelectedProcess(processes[0].id)
    if (!selectedEmployee && employees.length) setSelectedEmployee(employees[0].id)
  }, [pods, brands, processes, employees, selectedPod, selectedBrand, selectedProcess, selectedEmployee])

  const selectedRule = rules.find(rule =>
    rule.brand === ruleBrand && rule.process === ruleProcess
  )

  const selectRequirement = (brandId: number | '', processId: number | '') => {
    setRuleBrand(brandId)
    setRuleProcess(processId)
    const rule = rules.find(item => item.brand === brandId && item.process === processId)
    setRuleMode(rule?.operating_mode || 'ALL_DAYS')
    setRuleMinimum(rule?.minimum_staffing || 1)
    setRuleCustomDays(rule?.custom_days || [])
    setRuleEffectiveFrom(rule?.effective_from || '')
    setRuleEffectiveTo(rule?.effective_to || '')
  }

  const generate = async () => {
    setLoading(true)
    setError('')
    setGenerationChanges(null)
    try {
      const response = await fetch(`${API}/rosters/generate/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ month }),
      })
      if (!response.ok) throw new Error((await response.json()).detail || 'Could not generate roster')
      const generatedRoster: GeneratedRoster = await response.json()
      setRoster(generatedRoster)
      setGenerationChanges(generatedRoster.generation_changes)
      setDashboard(current => current ? {
        ...current,
        latest_roster: {
          id: generatedRoster.id,
          month: generatedRoster.month,
          status: generatedRoster.status,
        },
      } : current)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not generate roster')
    } finally {
      setLoading(false)
    }
  }

  const validate = async () => {
    if (!roster) return
    const response = await fetch(`${API}/rosters/${roster.id}/validate/`, { method: 'POST' })
    const update: RosterUpdate = await response.json()
    setRoster(current => current ? { ...current, ...update } : current)
  }

  const exportRosterCsv = () => {
    if (!roster) return
    const rows: (string | number)[][] = [
      ['Date', 'Employee', 'Pod', 'Status', 'Brand', 'Process'],
    ]
    for (const employee of employees) {
      for (const day of days) {
        const date = `${roster.month.slice(0, 7)}-${String(day).padStart(2, '0')}`
        const dayEntries = entriesFor(employee.id, day)
        if (dayEntries.length) {
          for (const entry of dayEntries) {
            rows.push([
              date,
              employee.name,
              employee.pod_name,
              entry.status,
              entry.brand_name || '',
              entry.process_name || '',
            ])
          }
        } else {
          rows.push([
            date,
            employee.name,
            employee.pod_name,
            employeeDayStatus(employee.id, day),
            '',
            '',
          ])
        }
      }
    }
    const csv = `\uFEFF${rows.map(row => row.map(csvCell).join(',')).join('\r\n')}`
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
    const link = document.createElement('a')
    link.href = url
    link.download = `roster-${roster.month.slice(0, 7)}.csv`
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  const openRequirements = () => {
    selectRequirement(selectedBrand || brands[0]?.id || '', selectedProcess || processes[0]?.id || '')
    setRequirementsOpen(true)
  }

  const saveRequirement = async () => {
    if (!ruleBrand || !ruleProcess) return
    if (ruleMode === 'CUSTOM' && ruleCustomDays.length === 0) {
      setError('Choose at least one weekday for a custom operating schedule.')
      return
    }
    if (ruleEffectiveFrom && ruleEffectiveTo && ruleEffectiveFrom > ruleEffectiveTo) {
      setError('The effective end date must be on or after the start date.')
      return
    }
    setRequirementsSaving(true)
    setError('')
    setNotice('')
    try {
      const payload = {
        brand: ruleBrand,
        process: ruleProcess,
        operating_mode: ruleMode,
        minimum_staffing: ruleMinimum,
        custom_days: ruleMode === 'CUSTOM' ? ruleCustomDays : [],
        effective_from: ruleEffectiveFrom || null,
        effective_to: ruleEffectiveTo || null,
      }
      const response = await fetch(
        selectedRule ? `${API}/rules/${selectedRule.id}/` : `${API}/rules/`,
        {
          method: selectedRule ? 'PATCH' : 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        },
      )
      const result = await response.json()
      if (!response.ok) {
        throw new Error(result.detail || 'Could not save brand operating requirements')
      }
      setRules(current => selectedRule
        ? current.map(rule => rule.id === selectedRule.id ? result : rule)
        : [...current, result])
      setNotice('Requirement saved. Generate the roster again to apply the updated schedule.')
      setRequirementsOpen(false)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save brand operating requirements')
    } finally {
      setRequirementsSaving(false)
    }
  }

  const days = useMemo(() => {
    if (!roster) return []
    const [year, monthNumber] = roster.month.slice(0, 7).split('-').map(Number)
    const count = new Date(year, monthNumber, 0).getDate()
    return Array.from({ length: count }, (_, index) => index + 1)
  }, [roster])

  const entriesFor = (employeeId: number, day: number, brandId?: number, processId?: number) =>
    roster?.entries.filter(entry =>
      entry.employee === employeeId &&
      new Date(`${entry.date}T00:00:00`).getDate() === day &&
      (brandId === undefined || entry.brand === brandId) &&
      (processId === undefined || entry.process === processId)
    ) || []

  const entryFor = (employeeId: number, day: number, brandId?: number, processId?: number) =>
    entriesFor(employeeId, day, brandId, processId)[0]

  const visibleEmployees = useMemo(() => {
    if (view === 'pod' && selectedPod) {
      return employees.filter(employee => employee.pod === selectedPod)
    }
    if (view === 'brand' && selectedBrand) {
      const employeeIds = new Set(assignments.filter(item => item.brand === selectedBrand).map(item => item.employee))
      return employees.filter(employee => employeeIds.has(employee.id))
    }
    if (view === 'process' && selectedProcess) {
      const employeeIds = new Set(assignments.filter(item => item.process === selectedProcess).map(item => item.employee))
      return employees.filter(employee => employeeIds.has(employee.id))
    }
    if (view === 'employee' && selectedEmployee) {
      return employees.filter(employee => employee.id === selectedEmployee)
    }
    return employees
  }, [view, selectedPod, selectedBrand, selectedProcess, selectedEmployee, employees, assignments])

  const selectedEmployeeData = employees.find(employee => employee.id === selectedEmployee)

  const errorCount = roster?.conflicts.filter(conflict => conflict.severity === 'ERROR').length || 0
  const warningCount = roster?.conflicts.filter(conflict => conflict.severity === 'WARNING').length || 0
  const visibleConflicts = useMemo(() => {
    const matches = (roster?.conflicts || [])
      .filter(conflict => conflict.severity === conflictSeverity)
      .sort((left, right) => left.date.localeCompare(right.date))
    const start = (conflictPage - 1) * CONFLICTS_PER_PAGE
    return {
      total: matches.length,
      items: matches.slice(start, start + CONFLICTS_PER_PAGE),
    }
  }, [roster?.conflicts, conflictSeverity, conflictPage])

  const conflictPageCount = Math.max(1, Math.ceil(visibleConflicts.total / CONFLICTS_PER_PAGE))

  useEffect(() => {
    setConflictPage(1)
  }, [conflictSeverity, roster?.conflicts])

  const employeeDayStatus = (employeeId: number, day: number, brandId?: number, processId?: number) => {
    if (!roster) return 'OFF'
    const date = `${roster.month.slice(0, 7)}-${String(day).padStart(2, '0')}`
    const dayDate = new Date(`${date}T00:00:00`)
    const holiday = holidays.find(item => item.date === date)
    if (holiday) return 'HOLIDAY'
    const leave = unavailability.find(item =>
      item.employee === employeeId &&
      item.approved &&
      item.start_date <= date &&
      item.end_date >= date
    )
    if (leave) return leave.type === 'COMP_OFF' ? 'COMP-OFF' : 'LEAVE'
    const entry = entryFor(employeeId, day, brandId, processId)
    if (entry?.status === 'WORKING') return 'WORKING'
    const employee = employees.find(item => item.id === employeeId)
    const weekday = (dayDate.getDay() + 6) % 7 // Backend weekdays start on Monday.
    if (employee?.weekly_off_days.includes(weekday)) return 'WEEKLY OFF'
    return 'OFF'
  }

  const openEditor = (employeeId: number, day: number) => {
    const dayEntries = entriesFor(employeeId, day)
    const assignment = assignments.find(item => item.employee === employeeId)
    const brandId = dayEntries[0]?.brand || assignment?.brand || ''
    setEditContext({ employee: employeeId, day })
    setEditBrand(brandId)
    setEditProcesses(dayEntries
      .filter(entry => entry.brand === brandId)
      .map(entry => entry.process)
      .filter((processId): processId is number => processId !== null))
  }

  const saveAssignment = async () => {
    if (!roster || !editContext) return
    setError('')
    const date = `${roster.month.slice(0, 7)}-${String(editContext.day).padStart(2, '0')}`
    const response = await fetch(`${API}/rosters/${roster.id}/edit_assignment/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        date,
        employee: editContext.employee,
        assignments: editProcesses.map(process => ({
          brand: Number(editBrand),
          process,
        })),
      }),
    })
    const payload: RosterUpdate = await response.json()
    if (!response.ok) {
      setError(payload.detail || 'Could not update assignment')
      return
    }
    setRoster(current => {
      if (!current || !payload.changed_date || payload.changed_employee === undefined) return current
      return {
        ...current,
        ...payload,
        entries: [
          ...current.entries.filter(entry =>
            entry.employee !== payload.changed_employee || entry.date !== payload.changed_date
          ),
          ...(payload.entries || []),
        ],
      }
    })
    setEditContext(null)
  }

  const updatePreferredWeeklyOff = async (employeeId: number, weekday: number) => {
    setError('')
    const response = await fetch(`${API}/employees/${employeeId}/`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ preferred_weekly_off: weekday }),
    })
    const payload = await response.json()
    if (!response.ok) {
      setError(payload.detail || 'Could not update preferred weekly off')
      return
    }
    setEmployees(current => current.map(employee => employee.id === employeeId ? payload : employee))
    if (roster) {
      const validationResponse = await fetch(`${API}/rosters/${roster.id}/validate/`, { method: 'POST' })
      const update: RosterUpdate = await validationResponse.json()
      setRoster(current => current ? { ...current, ...update } : current)
    }
  }

  return (
    <main>
      <header className="topbar">
        <div>
          <p className="eyebrow">DATASTRAW</p>
          <h1>Smart Roster</h1>
        </div>
        <div className="controls">
          <input type="month" value={month} onChange={event => setMonth(event.target.value)} />
          <button onClick={openRequirements} disabled={!brands.length || !processes.length}>
            Operating requirements
          </button>
          <button className="primary" onClick={generate} disabled={loading}>
            {loading ? 'Generating...' : 'Generate roster'}
          </button>
        </div>
      </header>

      {dashboard && (
        <section className="metrics">
          <Metric label="Employees" value={dashboard.employees} />
          <Metric label="Brands" value={dashboard.brands} />
          <Metric label="Processes" value={dashboard.processes} />
          <Metric label="Primary assignments" value={dashboard.assignments} />
          <Metric label="Relief eligibility links" value={dashboard.relief_eligibilities} />
        </section>
      )}

      {error && <div className="request-error">{error}</div>}
      {notice && <div className="request-success">{notice}</div>}
      {generationChanges && (
        <section className="generation-changes" aria-live="polite">
          <div className="generation-changes-head">
            <div>
              <p className="eyebrow">GENERATION COMPARISON</p>
              <h2>What changed</h2>
            </div>
            <button onClick={() => setGenerationChanges(null)}>Dismiss</button>
          </div>
          {generationChanges.compared_to_existing ? (
            <>
              <div className="change-metrics">
                <span><strong>{generationChanges.added_assignments}</strong> assignments added</span>
                <span><strong>{generationChanges.removed_assignments}</strong> assignments removed</span>
                <span><strong>{generationChanges.changed_employee_days}</strong> employee-days changed</span>
              </div>
              {generationChanges.items.length ? (
                <div className="change-list">
                  {generationChanges.items.map(change => (
                    <article key={`${change.employee}-${change.date}`} className="change-row">
                      <strong>{change.employee_name}</strong>
                      <time dateTime={change.date}>{change.date}</time>
                      <span>{change.previous.join(', ') || 'Off'}</span>
                      <span className="change-arrow">to</span>
                      <span>{change.current.join(', ') || 'Off'}</span>
                    </article>
                  ))}
                </div>
              ) : (
                <p className="editor-hint">No assignments changed from the previous roster.</p>
              )}
            </>
          ) : (
            <p className="editor-hint">This is the first roster for this month; there was no previous schedule to compare.</p>
          )}
        </section>
      )}

      {roster && (
        <>
          <nav className="view-tabs" aria-label="Roster views">
            {([
              ['company', 'Company-wide'],
              ['pod', 'Pod-wise'],
              ['brand', 'Brand-wise'],
              ['process', 'Process-wise'],
              ['employee', 'Employee-wise'],
            ] as [ViewName, string][]).map(([key, label]) => (
              <button
                key={key}
                className={view === key ? 'active' : ''}
                onClick={() => setView(key)}
              >
                {label}
              </button>
            ))}
          </nav>

          {view !== 'company' && (
            <section className="view-filter">
              {view === 'pod' && (
                <>
                  <label>Pod</label>
                  <select value={selectedPod} onChange={event => setSelectedPod(Number(event.target.value))}>
                    {pods.map(pod => <option key={pod.id} value={pod.id}>{pod.name}{pod.lead_name ? ` · Lead: ${pod.lead_name}` : ''}</option>)}
                  </select>
                </>
              )}
              {view === 'brand' && (
                <>
                  <label>Brand</label>
                  <select value={selectedBrand} onChange={event => setSelectedBrand(Number(event.target.value))}>
                    {brands.map(brand => <option key={brand.id} value={brand.id}>{brand.name}</option>)}
                  </select>
                </>
              )}
              {view === 'process' && (
                <>
                  <label>Process</label>
                  <select value={selectedProcess} onChange={event => setSelectedProcess(Number(event.target.value))}>
                    {processes.map(process => <option key={process.id} value={process.id}>{process.name}</option>)}
                  </select>
                </>
              )}
              {view === 'employee' && (
                <>
                  <label>Employee</label>
                  <select value={selectedEmployee} onChange={event => setSelectedEmployee(Number(event.target.value))}>
                    {employees.map(employee => <option key={employee.id} value={employee.id}>{employee.name} · {employee.pod_name}</option>)}
                  </select>
                </>
              )}
            </section>
          )}

          {view === 'employee' && selectedEmployeeData && (
            <section className="employee-summary">
              <div>
                <strong>{days.filter(day => employeeDayStatus(selectedEmployeeData.id, day) === 'WORKING').length}</strong>
                <span>Working days</span>
              </div>
              <div>
                <strong>{days.filter(day => ['WEEKLY OFF', 'OFF'].includes(employeeDayStatus(selectedEmployeeData.id, day))).length}</strong>
                <span>Off days</span>
              </div>
              <div>
                <strong>{days.filter(day => employeeDayStatus(selectedEmployeeData.id, day) === 'LEAVE').length}</strong>
                <span>Approved leave</span>
              </div>
              <div>
                <strong>{days.filter(day => employeeDayStatus(selectedEmployeeData.id, day) === 'HOLIDAY').length}</strong>
                <span>Public holidays</span>
              </div>
              <div className="preference-setting">
                <label htmlFor="preferred-weekly-off">Preferred day off</label>
                <select
                  id="preferred-weekly-off"
                  value={selectedEmployeeData.preferred_weekly_off}
                  onChange={event => updatePreferredWeeklyOff(selectedEmployeeData.id, Number(event.target.value))}
                >
                  {WEEKDAYS.map((weekday, index) => <option key={weekday} value={index}>{weekday}</option>)}
                </select>
                <small>Preference only; required coverage may override it.</small>
              </div>
            </section>
          )}

          <section className="panel roster-panel">
            <div className="panel-head">
              <div>
                <p className="eyebrow">
                  {view === 'company' ? 'COMPANY-WIDE MONTHLY SCHEDULE' :
                   view === 'pod' ? `POD-WISE · ${pods.find(pod => pod.id === selectedPod)?.name || ''}` :
                   view === 'brand' ? `BRAND-WISE · ${brands.find(brand => brand.id === selectedBrand)?.name || ''}` :
                   view === 'process' ? `PROCESS-WISE · ${processes.find(process => process.id === selectedProcess)?.name || ''}` :
                   `EMPLOYEE-WISE · ${selectedEmployeeData?.name || ''}`}
                </p>
                <h2>{new Date(`${roster.month}T00:00:00`).toLocaleDateString('en-IN', { month: 'long', year: 'numeric' })}</h2>
              </div>
              <div className="actions">
                <span className={`status ${roster.status.toLowerCase()}`}>{roster.status}</span>
                <button onClick={validate}>Validate</button>
                <button className="primary" onClick={exportRosterCsv}>Export CSV</button>
              </div>
            </div>

            <div className="roster-grid-wrap">
              <table className="roster-grid">
                <thead>
                  <tr>
                    <th>Employee</th>
                    {days.map(day => <th key={day}>{day}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {visibleEmployees.map(employee => (
                    <tr key={employee.id}>
                      <td>
                        <strong>{employee.name}</strong>
                        <small>
                          {employee.pod_name}
                          {(view === 'brand' || view === 'process') && (() => {
                            const assignment = assignments.find(item =>
                              item.employee === employee.id &&
                              (view !== 'brand' || item.brand === selectedBrand) &&
                              (view !== 'process' || item.process === selectedProcess)
                            )
                            return assignment ? ` · ${assignment.coverage_role === 'PRIMARY' ? 'Primary owner' : 'Relief'}` : ''
                          })()}
                        </small>
                      </td>
                      {days.map(day => {
                        const dayEntries = entriesFor(
                          employee.id,
                          day,
                          view === 'brand' && selectedBrand ? Number(selectedBrand) : undefined,
                          view === 'process' && selectedProcess ? Number(selectedProcess) : undefined,
                        )
                        const status = employeeDayStatus(
                          employee.id,
                          day,
                          view === 'brand' && selectedBrand ? Number(selectedBrand) : undefined,
                          view === 'process' && selectedProcess ? Number(selectedProcess) : undefined,
                        )
                        return (
                          <td key={day}>
                            <button
                              className="cell-button"
                              onClick={() => openEditor(employee.id, day)}
                              title={dayEntries.length
                                ? `${dayEntries.map(entry => {
                                    const assignment = assignments.find(item =>
                                      item.employee === employee.id &&
                                      item.brand === entry.brand &&
                                      item.process === entry.process
                                    )
                                    const role = assignment?.coverage_role === 'RELIEF' ? 'Relief' : 'Primary'
                                    return `${entry.brand_name} · ${entry.process_name} (${role})`
                                  }).join('\n')} — click to edit`
                                : `${status} — click to edit`}
                            >
                              {dayEntries.length > 0
                                ? <span className="cell working">{dayEntries.length > 1 ? `W${dayEntries.length}` : 'W'}</span>
                                : <span className={`cell ${status === 'LEAVE' ? 'leave' : status === 'HOLIDAY' ? 'holiday' : 'off'}`}>
                                    {status === 'LEAVE' ? 'L' : status === 'COMP-OFF' ? 'C' : status === 'HOLIDAY' ? 'H' : '—'}
                                  </span>}
                            </button>
                          </td>
                        )
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="panel conflicts">
            <div className="panel-head">
              <div>
                <p className="eyebrow">VALIDATION</p>
                <h2>
                  {errorCount} errors · {warningCount} warnings
                </h2>
              </div>
            </div>
            {roster.conflicts.length === 0 ? (
              <p className="empty">No conflicts detected.</p>
            ) : (
              <>
                <div className="conflict-tabs" role="tablist" aria-label="Validation severity">
                  <button
                    className={conflictSeverity === 'ERROR' ? 'active error-tab' : ''}
                    role="tab"
                    aria-selected={conflictSeverity === 'ERROR'}
                    onClick={() => setConflictSeverity('ERROR')}
                  >
                    Errors <span>{errorCount}</span>
                  </button>
                  <button
                    className={conflictSeverity === 'WARNING' ? 'active warning-tab' : ''}
                    role="tab"
                    aria-selected={conflictSeverity === 'WARNING'}
                    onClick={() => setConflictSeverity('WARNING')}
                  >
                    Warnings <span>{warningCount}</span>
                  </button>
                </div>
                {visibleConflicts.total === 0 ? (
                  <p className="empty">No {conflictSeverity.toLowerCase()}s to show.</p>
                ) : (
                  <>
                    <div className="conflict-list">
                      {visibleConflicts.items.map(conflict => (
                        <article className="conflict" key={conflict.id}>
                          <span className="conflict-date">
                            {new Date(`${conflict.date}T00:00:00`).toLocaleDateString('en-IN', { day: '2-digit', month: 'short' })}
                          </span>
                          <div className="conflict-content">
                            <div className="conflict-heading">
                              <span className={`severity severity-${conflict.severity.toLowerCase()}`}>{conflict.severity}</span>
                              <strong className="conflict-category">{conflict.category.replaceAll('_', ' ')}</strong>
                            </div>
                            <p>{conflict.message}</p>
                          </div>
                        </article>
                      ))}
                    </div>
                    <div className="conflict-pagination">
                      <span>
                        Showing {(conflictPage - 1) * CONFLICTS_PER_PAGE + 1}–
                        {Math.min(conflictPage * CONFLICTS_PER_PAGE, visibleConflicts.total)} of {visibleConflicts.total}
                      </span>
                      <div>
                        <button
                          onClick={() => setConflictPage(page => Math.max(1, page - 1))}
                          disabled={conflictPage === 1}
                        >
                          Previous
                        </button>
                        <span>Page {conflictPage} of {conflictPageCount}</span>
                        <button
                          onClick={() => setConflictPage(page => Math.min(conflictPageCount, page + 1))}
                          disabled={conflictPage === conflictPageCount}
                        >
                          Next
                        </button>
                      </div>
                    </div>
                  </>
                )}
              </>
            )}
          </section>
        </>
      )}

      {editContext && (
        <div className="modal-backdrop" role="presentation" onMouseDown={() => setEditContext(null)}>
          <section className="edit-modal" role="dialog" aria-modal="true" onMouseDown={event => event.stopPropagation()}>
            <p className="eyebrow">EDIT ASSIGNMENT</p>
            <h2>{employees.find(employee => employee.id === editContext.employee)?.name} · {editContext.day}</h2>
            <label>Brand</label>
            <select
              value={editBrand}
              onChange={event => {
                setEditBrand(Number(event.target.value))
                setEditProcesses([])
              }}
            >
              {brands
                .filter(brand => assignments.some(item => item.employee === editContext.employee && item.brand === brand.id))
                .map(brand => <option key={brand.id} value={brand.id}>{brand.name}</option>)}
            </select>
            <label>Processes for this day</label>
            <p className="editor-hint">Select every process this employee will cover. Leave all unchecked to mark the day off.</p>
            <div className="process-options">
              {assignments
                .filter(item => item.employee === editContext.employee && item.brand === editBrand)
                .map(item => (
                  <label className="process-option" key={item.process}>
                    <input
                      type="checkbox"
                      checked={editProcesses.includes(item.process)}
                      onChange={event => setEditProcesses(current =>
                        event.target.checked
                          ? [...new Set([...current, item.process])]
                          : current.filter(process => process !== item.process)
                      )}
                    />
                    {item.process_name}
                  </label>
                ))}
            </div>
            {editProcesses.length > 0 && (
              <>
                <p className="editor-hint">Only processes operating on this date can be saved.</p>
              </>
            )}
            <div className="modal-actions">
              <button onClick={() => setEditContext(null)}>Cancel</button>
              <button className="primary" onClick={saveAssignment}>Save and validate</button>
            </div>
          </section>
        </div>
      )}

      {requirementsOpen && (
        <div className="modal-backdrop" role="presentation" onMouseDown={() => setRequirementsOpen(false)}>
          <section
            className="edit-modal requirements-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="requirements-title"
            onMouseDown={event => event.stopPropagation()}
          >
            <p className="eyebrow">BRAND / PROCESS SETTINGS</p>
            <h2 id="requirements-title">Operating requirements</h2>
            <label htmlFor="rule-brand">Brand</label>
            <select
              id="rule-brand"
              value={ruleBrand}
              onChange={event => selectRequirement(Number(event.target.value), ruleProcess)}
            >
              {brands.map(brand => <option key={brand.id} value={brand.id}>{brand.name}</option>)}
            </select>
            <label htmlFor="rule-process">Process</label>
            <select
              id="rule-process"
              value={ruleProcess}
              onChange={event => selectRequirement(ruleBrand, Number(event.target.value))}
            >
              {processes.map(process => <option key={process.id} value={process.id}>{process.name}</option>)}
            </select>
            <p className="editor-hint">
              {selectedRule ? 'Editing this brand/process requirement.' : 'No requirement exists for this pair yet; saving will create one.'}
            </p>
            <label htmlFor="rule-mode">Operating schedule</label>
            <select
              id="rule-mode"
              value={ruleMode}
              onChange={event => setRuleMode(event.target.value as OperatingMode)}
            >
              {OPERATING_MODES.map(mode => <option key={mode.value} value={mode.value}>{mode.label}</option>)}
            </select>
            {ruleMode === 'CUSTOM' && (
              <>
                <label>Operating weekdays</label>
                <div className="process-options weekday-options">
                  {WEEKDAYS.map((weekday, index) => (
                    <label className="process-option" key={weekday}>
                      <input
                        type="checkbox"
                        checked={ruleCustomDays.includes(index)}
                        onChange={event => setRuleCustomDays(current =>
                          event.target.checked
                            ? [...new Set([...current, index])].sort()
                            : current.filter(day => day !== index)
                        )}
                      />
                      {weekday}
                    </label>
                  ))}
                </div>
              </>
            )}
            <label htmlFor="rule-minimum">Minimum staff required when operating</label>
            <input
              id="rule-minimum"
              type="number"
              min="1"
              value={ruleMinimum}
              onChange={event => setRuleMinimum(Math.max(1, Number(event.target.value)))}
            />
            <div className="date-range-fields">
              <div>
                <label htmlFor="rule-effective-from">Effective from (optional)</label>
                <input
                  id="rule-effective-from"
                  type="date"
                  value={ruleEffectiveFrom}
                  onChange={event => setRuleEffectiveFrom(event.target.value)}
                />
              </div>
              <div>
                <label htmlFor="rule-effective-to">Effective to (optional)</label>
                <input
                  id="rule-effective-to"
                  type="date"
                  value={ruleEffectiveTo}
                  onChange={event => setRuleEffectiveTo(event.target.value)}
                />
              </div>
            </div>
            <p className="editor-hint">Changes apply when you generate the roster again.</p>
            <div className="modal-actions">
              <button onClick={() => setRequirementsOpen(false)}>Cancel</button>
              <button className="primary" onClick={saveRequirement} disabled={requirementsSaving}>
                {requirementsSaving ? 'Saving...' : 'Save requirement'}
              </button>
            </div>
          </section>
        </div>
      )}
    </main>
  )
}

function csvCell(value: string | number) {
  const text = String(value)
  const safeText = /^[=+\-@\t\r]/.test(text) ? `'${text}` : text
  return `"${safeText.replaceAll('"', '""')}"`
}

function Metric({ label, value }: { label: string; value: number }) {
  return (
    <div className="metric">
      <strong>{value}</strong>
      <span>{label}</span>
    </div>
  )
}

export default App
