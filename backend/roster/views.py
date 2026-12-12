from django.shortcuts import render

# Create your views here.
import calendar
from datetime import date
from collections import defaultdict
from ortools.sat.python import cp_model

from django.db import transaction
from django.db.models import Prefetch
from rest_framework import viewsets, status
from rest_framework.decorators import api_view, action
from rest_framework.response import Response

from .models import *
from .serializers import *


class PodViewSet(viewsets.ModelViewSet):
    queryset = Pod.objects.all().order_by('name')
    serializer_class = PodSerializer


class EmployeeViewSet(viewsets.ModelViewSet):
    queryset = Employee.objects.select_related('pod').filter(active=True).order_by('name')
    serializer_class = EmployeeSerializer


class BrandViewSet(viewsets.ModelViewSet):
    queryset = Brand.objects.filter(active=True).order_by('name')
    serializer_class = BrandSerializer


class ProcessViewSet(viewsets.ModelViewSet):
    queryset = Process.objects.filter(active=True).order_by('name')
    serializer_class = ProcessSerializer


class AssignmentViewSet(viewsets.ModelViewSet):
    queryset = EmployeeAssignment.objects.select_related('employee', 'brand', 'process').filter(active=True)
    serializer_class = AssignmentSerializer


class RuleViewSet(viewsets.ModelViewSet):
    queryset = BrandProcessRule.objects.select_related('brand', 'process').all()
    serializer_class = RuleSerializer


class HolidayViewSet(viewsets.ModelViewSet):
    queryset = PublicHoliday.objects.all().order_by('date')
    serializer_class = HolidaySerializer


class UnavailabilityViewSet(viewsets.ModelViewSet):
    queryset = EmployeeUnavailability.objects.select_related('employee').all().order_by('start_date')
    serializer_class = UnavailabilitySerializer


class RosterEntryViewSet(viewsets.ModelViewSet):
    queryset = RosterEntry.objects.select_related('employee', 'brand', 'process').all()
    serializer_class = RosterEntrySerializer

    def update(self, request, *args, **kwargs):
        response = super().update(request, *args, **kwargs)
        entry = self.get_object()
        validate_roster(entry.roster_month)
        return response

    def partial_update(self, request, *args, **kwargs):
        return self.update(request, *args, **kwargs)


class RosterViewSet(viewsets.ModelViewSet):
    serializer_class = RosterMonthSerializer

    def get_queryset(self):
        queryset = RosterMonth.objects.all().order_by('-month')
        if self.action != 'list':
            queryset = queryset.prefetch_related(
                Prefetch(
                    'entries',
                    queryset=RosterEntry.objects.select_related('employee', 'brand', 'process'),
                ),
                Prefetch(
                    'conflicts',
                    queryset=RosterConflict.objects.select_related('brand', 'process'),
                ),
            )
        return queryset

    def get_serializer_class(self):
        if self.action == 'list':
            return RosterSummarySerializer
        return RosterMonthSerializer

    @action(detail=False, methods=['post'])
    def generate(self, request):
        month_value = request.data.get('month')
        try:
            year, month = map(int, month_value.split('-'))
            month_start = date(year, month, 1)
        except (AttributeError, ValueError):
            return Response({'detail': 'Month must use YYYY-MM format.'}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            roster, _ = RosterMonth.objects.select_for_update().get_or_create(
                month=month_start,
            )
            previous_entries = list(
                roster.entries.select_related('employee', 'brand', 'process')
            )
            roster.entries.all().delete()
            roster.conflicts.all().delete()
            generate_roster(roster)
            validate_roster(roster)
        roster = self.get_queryset().get(pk=roster.pk)
        response_data = RosterMonthSerializer(roster).data
        current_entries = list(roster.entries.all())
        response_data['generation_changes'] = generation_change_payload(
            previous_entries,
            current_entries,
            compared_to_existing=bool(previous_entries),
        )
        return Response(response_data)

    @action(detail=True, methods=['post'])
    def validate(self, request, pk=None):
        roster = self.get_object()
        validate_roster(roster)
        return Response(roster_validation_payload(roster))

    @action(detail=True, methods=['post'])
    def publish(self, request, pk=None):
        roster = self.get_object()
        validate_roster(roster)
        if roster.conflicts.filter(severity=RosterConflict.Severity.ERROR).exists():
            return Response({'detail': 'Resolve all required coverage gaps before publishing.'}, status=status.HTTP_400_BAD_REQUEST)
        roster.status = RosterMonth.Status.PUBLISHED
        roster.save(update_fields=['status', 'updated_at'])
        return Response(roster_validation_payload(roster))

    @action(detail=True, methods=['post'])
    def edit_assignment(self, request, pk=None):
        roster = self.get_object()
        try:
            day = date.fromisoformat(request.data['date'])
        except (KeyError, ValueError):
            return Response({'detail': 'A valid date in YYYY-MM-DD format is required.'}, status=status.HTTP_400_BAD_REQUEST)
        if day.year != roster.month.year or day.month != roster.month.month:
            return Response({'detail': 'The edit date must belong to the roster month.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            employee = Employee.objects.get(id=request.data['employee'], active=True)
        except (KeyError, Employee.DoesNotExist):
            return Response({'detail': 'A valid active employee is required.'}, status=status.HTTP_400_BAD_REQUEST)
        requested_assignments = request.data.get('assignments', [])
        if not isinstance(requested_assignments, list):
            return Response({'detail': 'Assignments must be a list of brand/process pairs.'}, status=status.HTTP_400_BAD_REQUEST)
        selected = []
        if requested_assignments:
            if unavailable(employee, day):
                return Response({'detail': f'{employee.name} is unavailable on {day.isoformat()}.'}, status=status.HTTP_400_BAD_REQUEST)
            if is_weekly_off(employee, day):
                return Response({'detail': f'{employee.name} has a configured weekly off on {day.isoformat()}.'}, status=status.HTTP_400_BAD_REQUEST)
            for item in requested_assignments:
                try:
                    brand = Brand.objects.get(id=item['brand'], active=True)
                    process = Process.objects.get(id=item['process'], active=True)
                except (KeyError, TypeError, Brand.DoesNotExist, Process.DoesNotExist):
                    return Response({'detail': 'Each assignment requires an active brand and process.'}, status=status.HTTP_400_BAD_REQUEST)
                if not EmployeeAssignment.objects.filter(employee=employee, brand=brand, process=process, active=True).exists():
                    return Response({'detail': f'{employee.name} is not assigned to {brand.name} / {process.name}.'}, status=status.HTTP_400_BAD_REQUEST)
                rule = BrandProcessRule.objects.filter(brand=brand, process=process).first()
                if not rule or not rule_operates(rule, day):
                    return Response({'detail': f'{brand.name} / {process.name} is not scheduled to operate on {day.isoformat()}.'}, status=status.HTTP_400_BAD_REQUEST)
                selected.append((brand, process))
            if len({brand.id for brand, _ in selected}) > 1:
                return Response({'detail': 'An employee can be assigned to only one brand per day.'}, status=status.HTTP_400_BAD_REQUEST)
            if len({(brand.id, process.id) for brand, process in selected}) != len(selected):
                return Response({'detail': 'Duplicate process assignments are not allowed.'}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            roster.entries.filter(employee=employee, date=day).delete()
            for brand, process in selected:
                RosterEntry.objects.create(
                    roster_month=roster,
                    employee=employee,
                    date=day,
                    status=RosterEntry.Status.WORKING,
                    brand=brand,
                    process=process,
                )
        validate_roster(roster)
        changed_entries = RosterEntry.objects.filter(
            roster_month=roster,
            employee=employee,
            date=day,
        ).select_related('employee', 'brand', 'process')
        payload = roster_validation_payload(roster)
        payload.update({
            'changed_employee': employee.id,
            'changed_date': day.isoformat(),
            'entries': RosterEntrySerializer(changed_entries, many=True).data,
        })
        return Response(payload)


def roster_validation_payload(roster):
    conflicts = RosterConflict.objects.filter(
        roster_month=roster,
    ).select_related('brand', 'process')
    return {
        'id': roster.id,
        'month': roster.month,
        'status': roster.status,
        'conflicts': RosterConflictSerializer(conflicts, many=True).data,
    }


def generation_change_payload(previous_entries, current_entries, compared_to_existing):
    def assignments_by_employee_day(entries):
        grouped = defaultdict(dict)
        for entry in entries:
            identity = (entry.status, entry.brand_id, entry.process_id)
            if entry.status == RosterEntry.Status.WORKING:
                label = f'{entry.brand.name} · {entry.process.name}'
            else:
                label = entry.get_status_display()
            grouped[(entry.date, entry.employee_id)][identity] = {
                'employee_name': entry.employee.name,
                'label': label,
            }
        return grouped

    previous = assignments_by_employee_day(previous_entries)
    current = assignments_by_employee_day(current_entries)
    changes = []
    added_assignments = 0
    removed_assignments = 0
    for day, employee_id in sorted(previous.keys() | current.keys()):
        previous_assignments = previous.get((day, employee_id), {})
        current_assignments = current.get((day, employee_id), {})
        added = current_assignments.keys() - previous_assignments.keys()
        removed = previous_assignments.keys() - current_assignments.keys()
        if not added and not removed:
            continue
        added_assignments += len(added)
        removed_assignments += len(removed)
        assignment_details = current_assignments or previous_assignments
        employee_name = next(iter(assignment_details.values()))['employee_name']
        changes.append({
            'date': day,
            'employee': employee_id,
            'employee_name': employee_name,
            'previous': sorted(item['label'] for item in previous_assignments.values()),
            'current': sorted(item['label'] for item in current_assignments.values()),
        })

    return {
        'compared_to_existing': compared_to_existing,
        'added_assignments': added_assignments,
        'removed_assignments': removed_assignments,
        'changed_employee_days': len(changes),
        'items': changes,
    }


def is_holiday(day):
    return PublicHoliday.objects.filter(date=day).exists()


def rule_operates(rule, day, holiday_dates=None):
    if rule.effective_from and day < rule.effective_from:
        return False
    if rule.effective_to and day > rule.effective_to:
        return False
    if rule.operating_mode == BrandProcessRule.OperatingMode.ALL_DAYS:
        return True
    if rule.operating_mode == BrandProcessRule.OperatingMode.DAILY_EXCEPT_HOLIDAYS:
        holiday = is_holiday(day) if holiday_dates is None else day in holiday_dates
        return not holiday
    if rule.operating_mode == BrandProcessRule.OperatingMode.WEEKDAYS_AND_SATURDAY:
        holiday = is_holiday(day) if holiday_dates is None else day in holiday_dates
        return day.weekday() != 6 and not holiday
    return day.weekday() in rule.custom_days


def unavailable(employee, day):
    return employee.unavailability.filter(
        approved=True,
        start_date__lte=day,
        end_date__gte=day,
    ).exists()


def is_weekly_off(employee, day):
    for off in EmployeeWeeklyOff.objects.filter(employee=employee, weekday=day.weekday()):
        if off.effective_from and day < off.effective_from:
            continue
        if off.effective_to and day > off.effective_to:
            continue
        return True
    return False


def availability_maps():
    unavailability_by_employee = defaultdict(list)
    for employee_id, start_date, end_date in EmployeeUnavailability.objects.filter(
        approved=True,
    ).values_list('employee_id', 'start_date', 'end_date'):
        unavailability_by_employee[employee_id].append((start_date, end_date))

    weekly_offs_by_employee = defaultdict(list)
    for employee_id, weekday, effective_from, effective_to in EmployeeWeeklyOff.objects.values_list(
        'employee_id',
        'weekday',
        'effective_from',
        'effective_to',
    ):
        weekly_offs_by_employee[employee_id].append((weekday, effective_from, effective_to))

    return unavailability_by_employee, weekly_offs_by_employee


def employee_unavailable_on(employee_id, day, unavailability_by_employee):
    return any(
        start_date <= day <= end_date
        for start_date, end_date in unavailability_by_employee.get(employee_id, ())
    )


def employee_weekly_off_on(employee_id, day, weekly_offs_by_employee):
    return any(
        weekday == day.weekday()
        and (effective_from is None or day >= effective_from)
        and (effective_to is None or day <= effective_to)
        for weekday, effective_from, effective_to in weekly_offs_by_employee.get(employee_id, ())
    )


def generate_roster(roster):
    model = cp_model.CpModel()
    year, month = roster.month.year, roster.month.month
    day_count = calendar.monthrange(year, month)[1]
    month_end = date(year, month, day_count)
    employees = list(Employee.objects.filter(active=True).select_related('pod'))
    employees_by_id = {employee.id: employee for employee in employees}
    rules = list(
        BrandProcessRule.objects.filter(
            brand__active=True,
            process__active=True,
        ).select_related('brand', 'process')
    )
    holiday_dates = set(PublicHoliday.objects.filter(
        date__range=(roster.month, month_end),
    ).values_list('date', flat=True))
    unavailability_by_employee, weekly_offs_by_employee = availability_maps()
    assignment_map = {}
    for assignment in EmployeeAssignment.objects.filter(active=True, employee__active=True).select_related('employee'):
        assignment_map.setdefault((assignment.brand_id, assignment.process_id), {})[
            assignment.employee_id
        ] = assignment.coverage_role

    variables = {}
    relief_variables = []
    preferred_day_variables = []
    shortfall_variables = []
    employee_work_day_vars = {}

    for employee in employees:
        employee_work_day_vars[employee.id] = []

    for day_number in range(1, day_count + 1):
        day = date(year, month, day_number)
        day_variables_by_employee_brand = {}
        for rule_index, rule in enumerate(rules):
            if not rule_operates(rule, day, holiday_dates):
                continue
            rule_coverage_vars = []
            candidates = assignment_map.get((rule.brand_id, rule.process_id), {})
            for employee_id, coverage_role in candidates.items():
                employee = employees_by_id[employee_id]
                if employee_unavailable_on(employee_id, day, unavailability_by_employee):
                    continue
                if employee_weekly_off_on(employee_id, day, weekly_offs_by_employee):
                    continue
                key = (day_number, rule_index, employee_id)
                variable = model.new_bool_var(f'x_{day_number}_{rule_index}_{employee_id}')
                variables[key] = variable
                rule_coverage_vars.append(variable)
                day_variables_by_employee_brand.setdefault((employee_id, rule.brand_id), []).append(variable)
                if coverage_role == EmployeeAssignment.CoverageRole.RELIEF:
                    relief_variables.append(variable)
                if employee.preferred_weekly_off == day.weekday():
                    preferred_day_variables.append(variable)
            coverage = model.new_int_var(0, rule.minimum_staffing, f'coverage_{day_number}_{rule_index}')
            model.add(coverage == sum(rule_coverage_vars))
            shortfall = model.new_int_var(0, rule.minimum_staffing, f'shortfall_{day_number}_{rule_index}')
            model.add(shortfall >= rule.minimum_staffing - coverage)
            shortfall_variables.append(shortfall)

        employee_brand_totals = {}
        for (employee_id, brand_id), brand_vars in day_variables_by_employee_brand.items():
            brand_used = model.new_bool_var(
                f'employee_{employee_id}_brand_{brand_id}_day_{day_number}'
            )
            for brand_var in brand_vars:
                model.add(brand_used >= brand_var)
            model.add(brand_used <= sum(brand_vars))
            employee_brand_totals.setdefault(employee_id, []).append(brand_used)
        for employee_id, brand_used_vars in employee_brand_totals.items():
            model.add(sum(brand_used_vars) <= 1)

        for employee in employees:
            worked_today = model.new_bool_var(f'employee_{employee.id}_worked_{day_number}')
            brand_used_vars = employee_brand_totals.get(employee.id, [])
            model.add(worked_today == sum(brand_used_vars))
            employee_work_day_vars[employee.id].append(worked_today)

    employee_total_vars = {}
    for employee in employees:
        employee_total_vars[employee.id] = model.new_int_var(
            0,
            day_count,
            f'employee_{employee.id}_work_days',
        )
        model.add(
            employee_total_vars[employee.id]
            == sum(employee_work_day_vars[employee.id])
        )

    total_working = [employee_total_vars[employee.id] for employee in employees]
    balance = None
    if total_working:
        max_working = model.new_int_var(0, day_count, 'max_working')
        min_working = model.new_int_var(0, day_count, 'min_working')
        model.add_max_equality(max_working, total_working)
        model.add_min_equality(min_working, total_working)
        balance = model.new_int_var(0, day_count, 'working_balance')
        model.add(balance == max_working - min_working)

    preferred_cost_bound = len(preferred_day_variables) * 20
    balance_cost_bound = day_count * 100
    relief_weight = preferred_cost_bound + balance_cost_bound + 1
    coverage_weight = (
        len(variables) * relief_weight
        + preferred_cost_bound
        + balance_cost_bound
        + 1
    )
    objective = (
        sum(shortfall * coverage_weight for shortfall in shortfall_variables)
        + sum(variable * relief_weight for variable in relief_variables)
        + sum(variable * 20 for variable in preferred_day_variables)
    )
    if balance is not None:
        objective += balance * 100
    model.minimize(objective)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 90
    solver.parameters.num_search_workers = 8
    status_code = solver.solve(model)
    if status_code not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        roster.status = RosterMonth.Status.DRAFT
        roster.save(update_fields=['status', 'updated_at'])
        return

    entries = []
    for (day_number, rule_index, employee_id), variable in variables.items():
        if solver.value(variable) == 1:
            rule = rules[rule_index]
            entries.append(RosterEntry(
                roster_month=roster,
                employee_id=employee_id,
                date=date(year, month, day_number),
                status=RosterEntry.Status.WORKING,
                brand_id=rule.brand_id,
                process_id=rule.process_id,
            ))
    RosterEntry.objects.bulk_create(entries, batch_size=1000)
    roster.status = RosterMonth.Status.DRAFT
    roster.save(update_fields=['status', 'updated_at'])


@transaction.atomic
def validate_roster(roster):
    roster = RosterMonth.objects.select_for_update().get(pk=roster.pk)
    roster.conflicts.all().delete()
    year, month = roster.month.year, roster.month.month
    day_count = calendar.monthrange(year, month)[1]
    month_end = date(year, month, day_count)
    rules = list(
        BrandProcessRule.objects.filter(
            brand__active=True,
            process__active=True,
        ).select_related('brand', 'process')
    )
    assignments = list(
        EmployeeAssignment.objects.filter(
            active=True,
            employee__active=True,
            brand__active=True,
            process__active=True,
        ).select_related('employee', 'brand', 'process')
    )
    assignments_by_rule = defaultdict(list)
    assignment_keys = set()
    primary_rule_keys = set()
    for assignment in assignments:
        key = (assignment.brand_id, assignment.process_id)
        assignments_by_rule[key].append(assignment)
        assignment_keys.add((assignment.employee_id, *key))
        if assignment.coverage_role == EmployeeAssignment.CoverageRole.PRIMARY:
            primary_rule_keys.add(key)

    rules_by_key = {(rule.brand_id, rule.process_id): rule for rule in rules}
    holiday_dates = set(PublicHoliday.objects.filter(
        date__range=(roster.month, month_end),
    ).values_list('date', flat=True))
    unavailability_by_employee, weekly_offs_by_employee = availability_maps()
    working_entries_by_day = defaultdict(list)
    working_entries_by_employee_day = defaultdict(list)
    coverage_entries_by_rule_day = defaultdict(list)
    entries = list(
        roster.entries.select_related('employee', 'brand', 'process')
    )
    for entry in entries:
        if entry.status != RosterEntry.Status.WORKING:
            continue
        working_entries_by_day[entry.date].append(entry)
        working_entries_by_employee_day[(entry.date, entry.employee_id)].append(entry)
        if entry.brand_id is not None and entry.process_id is not None:
            coverage_entries_by_rule_day[
                (entry.date, entry.brand_id, entry.process_id)
            ].append(entry)

    conflicts = []
    for rule in rules:
        key = (rule.brand_id, rule.process_id)
        if key not in primary_rule_keys:
            conflicts.append(RosterConflict(
                roster_month=roster,
                date=roster.month,
                severity=RosterConflict.Severity.ERROR,
                category='PRIMARY_OWNER_MISSING',
                message=f'{rule.brand.name} / {rule.process.name} has no active primary owner.',
                brand=rule.brand,
                process=rule.process,
            ))

    for day_number in range(1, day_count + 1):
        day = date(year, month, day_number)
        operating_rule_keys = {
            (rule.brand_id, rule.process_id)
            for rule in rules
            if rule_operates(rule, day, holiday_dates)
        }
        for rule in rules:
            key = (rule.brand_id, rule.process_id)
            if key not in operating_rule_keys:
                continue
            scheduled = coverage_entries_by_rule_day.get((day, *key), [])
            coverage = len(scheduled)
            if coverage < rule.minimum_staffing:
                assigned_ids = {entry.employee_id for entry in scheduled}
                assigned_to_other_brand_ids = {
                    entry.employee_id
                    for entry in working_entries_by_day[day]
                    if entry.brand_id != rule.brand_id
                }
                replacements = []
                for assignment in assignments_by_rule.get(key, []):
                    if (
                        assignment.employee_id in assigned_ids
                        or assignment.employee_id in assigned_to_other_brand_ids
                        or employee_unavailable_on(
                            assignment.employee_id,
                            day,
                            unavailability_by_employee,
                        )
                        or employee_weekly_off_on(
                            assignment.employee_id,
                            day,
                            weekly_offs_by_employee,
                        )
                    ):
                        continue
                    same_brand_work = any(
                        entry.brand_id == rule.brand_id
                        for entry in working_entries_by_employee_day[
                            (day, assignment.employee_id)
                        ]
                    )
                    role = assignment.coverage_role.lower()
                    note = ' · already working another process for this brand' if same_brand_work else ''
                    replacements.append(f'{assignment.employee.name} ({role}{note})')
                suggestion = ''
                if replacements:
                    suggestion = f" Possible replacements: {', '.join(replacements[:5])}."
                conflicts.append(RosterConflict(
                    roster_month=roster,
                    date=day,
                    severity=RosterConflict.Severity.ERROR,
                    category='COVERAGE_GAP',
                    message=f'{rule.brand.name} / {rule.process.name} needs {rule.minimum_staffing} employee(s); only {coverage} assigned.{suggestion}',
                    brand=rule.brand,
                    process=rule.process,
                ))
        employee_ids = {
            entry.employee_id for entry in working_entries_by_day[day]
        }
        for employee_id in employee_ids:
            employee_entries = working_entries_by_employee_day[(day, employee_id)]
            distinct_brand_ids = {entry.brand_id for entry in employee_entries}
            if len(distinct_brand_ids) > 1:
                conflicts.append(RosterConflict(
                    roster_month=roster,
                    date=day,
                    severity=RosterConflict.Severity.ERROR,
                    category='OVERLAPPING_ASSIGNMENTS',
                    message=f'{employee_entries[0].employee.name} is assigned to overlapping responsibilities on this day.',
                ))
            employee = employee_entries[0].employee
            if employee_unavailable_on(employee_id, day, unavailability_by_employee):
                conflicts.append(RosterConflict(
                    roster_month=roster,
                    date=day,
                    severity=RosterConflict.Severity.ERROR,
                    category='EMPLOYEE_UNAVAILABLE',
                    message=f'{employee.name} is unavailable but has a working assignment.',
                ))
            elif employee_weekly_off_on(employee_id, day, weekly_offs_by_employee):
                conflicts.append(RosterConflict(
                    roster_month=roster,
                    date=day,
                    severity=RosterConflict.Severity.ERROR,
                    category='WEEKLY_OFF_CONFLICT',
                    message=f'{employee.name} has a configured weekly off but has a working assignment.',
                ))
            elif (
                employee.preferred_weekly_off == day.weekday()
                and employee_entries
            ):
                conflicts.append(RosterConflict(
                    roster_month=roster,
                    date=day,
                    severity=RosterConflict.Severity.WARNING,
                    category='PREFERRED_WEEKLY_OFF_OVERRIDDEN',
                    message=f'{employee.name} is scheduled on their preferred weekly-off day.',
                ))
            for entry in employee_entries:
                assignment_key = (employee_id, entry.brand_id, entry.process_id)
                if assignment_key not in assignment_keys:
                    conflicts.append(RosterConflict(
                        roster_month=roster,
                        date=day,
                        severity=RosterConflict.Severity.ERROR,
                        category='UNASSIGNED_EMPLOYEE',
                        message=f'{employee.name} is scheduled for a brand/process they are not assigned to.',
                        brand=entry.brand,
                        process=entry.process,
                    ))
                if (entry.brand_id, entry.process_id) not in operating_rule_keys:
                    process_name = entry.process.name if entry.process else 'unspecified process'
                    brand_name = entry.brand.name if entry.brand else 'unspecified brand'
                    conflicts.append(RosterConflict(
                        roster_month=roster,
                        date=day,
                        severity=RosterConflict.Severity.ERROR,
                        category='OUTSIDE_OPERATING_CALENDAR',
                        message=f'{brand_name} / {process_name} is assigned outside its operating calendar.',
                        brand=entry.brand,
                        process=entry.process,
                    ))
    RosterConflict.objects.bulk_create(conflicts, batch_size=1000)
    has_errors = any(
        conflict.severity == RosterConflict.Severity.ERROR
        for conflict in conflicts
    )
    roster.status = RosterMonth.Status.DRAFT if has_errors else RosterMonth.Status.VALIDATED
    roster.save(update_fields=['status', 'updated_at'])


@api_view(['get'])
def dashboard(request):
    return Response({
        'pods': Pod.objects.filter(active=True).count(),
        'employees': Employee.objects.filter(active=True).count(),
        'brands': Brand.objects.filter(active=True).count(),
        'processes': Process.objects.filter(active=True).count(),
        'assignments': EmployeeAssignment.objects.filter(
            active=True,
            coverage_role=EmployeeAssignment.CoverageRole.PRIMARY,
        ).count(),
        'relief_eligibilities': EmployeeAssignment.objects.filter(
            active=True,
            coverage_role=EmployeeAssignment.CoverageRole.RELIEF,
        ).count(),
        'latest_roster': RosterSummarySerializer(
            RosterMonth.objects.order_by('-month').first()
        ).data if RosterMonth.objects.exists() else None,
    })
