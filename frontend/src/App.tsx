import { useEffect, useMemo, useState } from 'react'
import './App.css'

const API = 'http://localhost:8000/api'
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
type ViewName = 'company' | 'pod' | 'brand' | 'process' | 'employee'
type ConflictSeverity = 'ERROR' | 'WARNING'
const CONFLICTS_PER_PAGE = 10

function App() {
  const [month, setMonth] = useState(() => '2026-12')
  const [dashboard, setDashboard] = useState<Dashboard | null>(null)
  const [roster, setRoster] = useState<Roster | null>(null)
  const [employees, setEmployees] = useState<Employee[]>([])
  const [pods, setPods] = useState<Pod[]>([])
  const [brands, setBrands] = useState<Brand[]>([])
  const [processes, setProcesses] = useState<Process[]>([])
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
  const [conflictSeverity, setConflictSeverity] = useState<ConflictSeverity>('ERROR')
  const [conflictPage, setConflictPage] = useState(1)
  const [editContext, setEditContext] = useState<{ employee: number; day: number } | null>(null)
  const [editBrand, setEditBrand] = useState<number | ''>('')
  const [editProcesses, setEditProcesses] = useState<number[]>([])

  const loadBase = async () => {
    const [dashboardResponse, employeeResponse, podResponse, brandResponse, processResponse, assignmentResponse, unavailabilityResponse, holidayResponse] = await Promise.all([
      fetch(`${API}/dashboard/`),
      fetch(`${API}/employees/`),
      fetch(`${API}/pods/`),
      fetch(`${API}/brands/`),
      fetch(`${API}/processes/`),
      fetch(`${API}/assignments/`),
      fetch(`${API}/unavailability/`),
      fetch(`${API}/holidays/`),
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

  const generate = async () => {
    setLoading(true)
    setError('')
    try {
      const response = await fetch(`${API}/rosters/generate/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ month }),
      })
      if (!response.ok) throw new Error((await response.json()).detail || 'Could not generate roster')
      const generatedRoster: Roster = await response.json()
      setRoster(generatedRoster)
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

  const publish = async () => {
    if (!roster) return
    const response = await fetch(`${API}/rosters/${roster.id}/publish/`, { method: 'POST' })
    const payload: RosterUpdate = await response.json()
    if (!response.ok) setError(payload.detail || 'Roster has validation errors')
    else {
      setRoster(current => current ? { ...current, ...payload } : current)
      setError('')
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
    if (employee?.weekly_off_days.includes(dayDate.getDay())) return 'WEEKLY OFF'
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
                <button className="primary" onClick={publish}>Publish</button>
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
    </main>
  )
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
