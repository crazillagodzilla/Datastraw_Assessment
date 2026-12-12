from datetime import date
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from .models import (
    Brand,
    BrandProcessRule,
    Employee,
    EmployeeAssignment,
    EmployeeUnavailability,
    EmployeeWeeklyOff,
    Pod,
    Process,
    RosterEntry,
    RosterMonth,
)
from .views import generate_roster, validate_roster


class SeedRosterTests(TestCase):
    def test_seeded_weekly_off_matches_preferred_weekday(self):
        call_command('seed_roster', stdout=StringIO())

        employees = Employee.objects.filter(email__endswith='@datastraw.local')
        self.assertEqual(employees.count(), 30)
        for employee in employees:
            self.assertEqual(
                list(employee.weekly_offs.values_list('weekday', flat=True)),
                [employee.preferred_weekly_off],
            )


class RosterEngineTests(TestCase):
    def setUp(self):
        pod = Pod.objects.create(name='Test Pod')
        self.employee = Employee.objects.create(
            name='Asha',
            email='asha@example.com',
            pod=pod,
            preferred_weekly_off=6,
        )
        self.brand = Brand.objects.create(name='Test Brand')
        self.process = Process.objects.create(name='Customer Support', code='CS')
        EmployeeAssignment.objects.create(
            employee=self.employee,
            brand=self.brand,
            process=self.process,
        )
        BrandProcessRule.objects.create(
            brand=self.brand,
            process=self.process,
            operating_mode=BrandProcessRule.OperatingMode.ALL_DAYS,
            minimum_staffing=1,
        )
        self.roster = RosterMonth.objects.create(month=date(2026, 12, 1))

    def test_generates_required_daily_coverage(self):
        generate_roster(self.roster)

        self.assertEqual(self.roster.entries.count(), 31)
        validate_roster(self.roster)
        self.assertFalse(
            self.roster.conflicts.filter(category='COVERAGE_GAP').exists()
        )

    def test_leave_creates_employee_unavailable_conflict(self):
        EmployeeUnavailability.objects.create(
            employee=self.employee,
            start_date=date(2026, 12, 5),
            end_date=date(2026, 12, 5),
            type=EmployeeUnavailability.Type.LEAVE,
            approved=True,
        )

        generate_roster(self.roster)
        validate_roster(self.roster)

        gap = self.roster.conflicts.filter(
            date=date(2026, 12, 5),
            category='COVERAGE_GAP',
        )
        self.assertTrue(gap.exists())

    def test_preferred_weekday_is_soft_and_reported_as_warning(self):
        self.employee.preferred_weekly_off = 2
        self.employee.save(update_fields=['preferred_weekly_off'])

        generate_roster(self.roster)
        validate_roster(self.roster)

        self.assertTrue(
            self.roster.conflicts.filter(
                date=date(2026, 12, 2),
                category='PREFERRED_WEEKLY_OFF_OVERRIDDEN',
                severity='WARNING',
            ).exists()
        )
        validate_roster(self.roster)
        self.assertEqual(
            self.roster.conflicts.filter(
                date=date(2026, 12, 2),
                category='PREFERRED_WEEKLY_OFF_OVERRIDDEN',
                severity='WARNING',
            ).count(),
            1,
        )
        self.roster.refresh_from_db()
        self.assertEqual(self.roster.status, RosterMonth.Status.VALIDATED)

    def test_configured_weekly_off_is_hard_and_creates_coverage_gap(self):
        EmployeeWeeklyOff.objects.create(
            employee=self.employee,
            weekday=2,
        )

        generate_roster(self.roster)
        validate_roster(self.roster)

        self.assertFalse(
            self.roster.entries.filter(date=date(2026, 12, 2)).exists()
        )
        self.assertTrue(
            self.roster.conflicts.filter(
                date=date(2026, 12, 2),
                category='COVERAGE_GAP',
            ).exists()
        )

    def test_employee_can_cover_multiple_processes_with_independent_calendar(self):
        retention = Process.objects.create(name='Retention', code='RET')
        EmployeeAssignment.objects.create(
            employee=self.employee,
            brand=self.brand,
            process=retention,
        )
        BrandProcessRule.objects.create(
            brand=self.brand,
            process=retention,
            operating_mode=BrandProcessRule.OperatingMode.CUSTOM,
            custom_days=[0],
            minimum_staffing=1,
        )

        generate_roster(self.roster)

        monday_entries = self.roster.entries.filter(date=date(2026, 12, 7))
        self.assertEqual(monday_entries.count(), 2)
        self.assertSetEqual(
            set(monday_entries.values_list('process__code', flat=True)),
            {'CS', 'RET'},
        )
        self.assertFalse(
            self.roster.entries.filter(
                process=retention,
                date=date(2026, 12, 8),
            ).exists()
        )

    def test_multiple_process_assignments_do_not_share_a_daily_monthly_cap(self):
        for code, name in [('ACC', 'Abandoned Cart'), ('RET', 'Retention')]:
            process = Process.objects.create(name=name, code=code)
            EmployeeAssignment.objects.create(
                employee=self.employee,
                brand=self.brand,
                process=process,
            )
            BrandProcessRule.objects.create(
                brand=self.brand,
                process=process,
                operating_mode=BrandProcessRule.OperatingMode.ALL_DAYS,
                minimum_staffing=1,
            )

        generate_roster(self.roster)

        self.assertEqual(self.roster.entries.count(), 31 * 3)
        validate_roster(self.roster)
        self.assertFalse(
            self.roster.conflicts.filter(category='COVERAGE_GAP').exists()
        )

    def test_manual_edit_to_another_employee_is_validated(self):
        from rest_framework.test import APIClient

        generate_roster(self.roster)
        validate_roster(self.roster)
        second_pod = Pod.objects.create(name='Second Pod')
        second_employee = Employee.objects.create(
            name='Meera',
            email='meera@example.com',
            pod=second_pod,
        )
        retention = Process.objects.create(name='Retention', code='RET')
        EmployeeAssignment.objects.create(
            employee=second_employee,
            brand=self.brand,
            process=self.process,
            coverage_role=EmployeeAssignment.CoverageRole.RELIEF,
        )
        EmployeeAssignment.objects.create(
            employee=second_employee,
            brand=self.brand,
            process=retention,
        )
        BrandProcessRule.objects.create(
            brand=self.brand,
            process=retention,
            operating_mode=BrandProcessRule.OperatingMode.ALL_DAYS,
            minimum_staffing=1,
        )
        client = APIClient()
        response = client.post(
            f'/api/rosters/{self.roster.id}/edit_assignment/',
            {
                'date': '2026-12-05',
                'employee': second_employee.id,
                'assignments': [
                    {'brand': self.brand.id, 'process': self.process.id},
                    {'brand': self.brand.id, 'process': retention.id},
                ],
            },
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            set(response.data),
            {'id', 'month', 'status', 'conflicts', 'changed_employee', 'changed_date', 'entries'},
        )
        self.assertEqual(len(response.data['entries']), 2)
        self.assertEqual(
            RosterMonth.objects.get(id=self.roster.id).entries.filter(
                date=date(2026, 12, 5),
                employee=second_employee,
                status='WORKING',
            ).count(),
            2,
        )

    def test_dashboard_roster_list_and_validation_use_compact_payloads(self):
        from rest_framework.test import APIClient

        generate_roster(self.roster)
        validate_roster(self.roster)
        client = APIClient()

        dashboard = client.get('/api/dashboard/')
        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(
            set(dashboard.data['latest_roster']),
            {'id', 'month', 'status', 'created_at', 'updated_at'},
        )

        roster_list = client.get('/api/rosters/')
        self.assertEqual(roster_list.status_code, 200)
        self.assertNotIn('entries', roster_list.data[0])
        self.assertNotIn('conflicts', roster_list.data[0])

        validation = client.post(f'/api/rosters/{self.roster.id}/validate/')
        self.assertEqual(validation.status_code, 200)
        self.assertEqual(set(validation.data), {'id', 'month', 'status', 'conflicts'})

    def test_brand_process_requirements_can_be_edited(self):
        from rest_framework.test import APIClient

        client = APIClient()
        response = client.patch(
            f'/api/rules/{BrandProcessRule.objects.get(brand=self.brand, process=self.process).id}/',
            {
                'operating_mode': BrandProcessRule.OperatingMode.CUSTOM,
                'minimum_staffing': 2,
                'custom_days': [0, 2, 4],
            },
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['operating_mode'], 'CUSTOM')
        self.assertEqual(response.data['minimum_staffing'], 2)
        self.assertEqual(response.data['custom_days'], [0, 2, 4])

    def test_regeneration_reports_assignment_changes(self):
        from rest_framework.test import APIClient

        client = APIClient()
        initial_response = client.post(
            '/api/rosters/generate/',
            {'month': '2026-12'},
            format='json',
        )
        self.assertEqual(initial_response.status_code, 200)
        self.assertFalse(initial_response.data['generation_changes']['compared_to_existing'])

        rule = BrandProcessRule.objects.get(brand=self.brand, process=self.process)
        rule.operating_mode = BrandProcessRule.OperatingMode.CUSTOM
        rule.custom_days = [0]
        rule.save(update_fields=['operating_mode', 'custom_days'])

        response = client.post(
            '/api/rosters/generate/',
            {'month': '2026-12'},
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        changes = response.data['generation_changes']
        self.assertTrue(changes['compared_to_existing'])
        self.assertGreater(changes['removed_assignments'], 0)
        self.assertGreater(changes['changed_employee_days'], 0)
        self.assertEqual(
            set(changes['items'][0]),
            {'date', 'employee', 'employee_name', 'previous', 'current'},
        )

    def test_relief_covers_primary_weekly_off_without_validation_errors(self):
        relief_pod = Pod.objects.create(name='Relief Pod')
        relief_employee = Employee.objects.create(
            name='Meera',
            email='meera-relief@example.com',
            pod=relief_pod,
        )
        EmployeeAssignment.objects.create(
            employee=relief_employee,
            brand=self.brand,
            process=self.process,
            coverage_role=EmployeeAssignment.CoverageRole.RELIEF,
        )
        EmployeeWeeklyOff.objects.create(employee=self.employee, weekday=0)
        EmployeeWeeklyOff.objects.create(employee=relief_employee, weekday=1)

        generate_roster(self.roster)
        validate_roster(self.roster)

        self.assertEqual(self.roster.conflicts.filter(severity='ERROR').count(), 0)
        self.assertTrue(
            self.roster.entries.filter(
                date=date(2026, 12, 7),
                employee=relief_employee,
            ).exists()
        )
        self.roster.refresh_from_db()
        self.assertEqual(self.roster.status, RosterMonth.Status.VALIDATED)

    def test_relief_covers_primary_leave_without_validation_errors(self):
        relief_pod = Pod.objects.create(name='Relief Pod')
        relief_employee = Employee.objects.create(
            name='Meera',
            email='meera-leave-cover@example.com',
            pod=relief_pod,
        )
        EmployeeAssignment.objects.create(
            employee=relief_employee,
            brand=self.brand,
            process=self.process,
            coverage_role=EmployeeAssignment.CoverageRole.RELIEF,
        )
        EmployeeUnavailability.objects.create(
            employee=self.employee,
            start_date=date(2026, 12, 5),
            end_date=date(2026, 12, 5),
            type=EmployeeUnavailability.Type.LEAVE,
            approved=True,
        )

        generate_roster(self.roster)
        validate_roster(self.roster)

        self.assertEqual(self.roster.conflicts.filter(severity='ERROR').count(), 0)
        self.assertTrue(
            self.roster.entries.filter(
                date=date(2026, 12, 5),
                employee=relief_employee,
            ).exists()
        )

    def test_replacement_suggestions_exclude_people_busy_on_another_brand(self):
        same_brand_process = Process.objects.create(name='Abandoned Cart', code='ACC')
        EmployeeAssignment.objects.create(
            employee=self.employee,
            brand=self.brand,
            process=same_brand_process,
        )
        BrandProcessRule.objects.create(
            brand=self.brand,
            process=same_brand_process,
            operating_mode=BrandProcessRule.OperatingMode.ALL_DAYS,
            minimum_staffing=1,
        )
        RosterEntry.objects.create(
            roster_month=self.roster,
            employee=self.employee,
            date=date(2026, 12, 2),
            status=RosterEntry.Status.WORKING,
            brand=self.brand,
            process=same_brand_process,
        )
        busy_pod = Pod.objects.create(name='Busy Cover Pod')
        busy_employee = Employee.objects.create(
            name='Busy cover',
            email='busy-cover@example.com',
            pod=busy_pod,
        )
        EmployeeAssignment.objects.create(
            employee=busy_employee,
            brand=self.brand,
            process=self.process,
            coverage_role=EmployeeAssignment.CoverageRole.RELIEF,
        )
        other_brand = Brand.objects.create(name='Other Brand')
        other_process = Process.objects.create(name='Other Process', code='OTHER')
        EmployeeAssignment.objects.create(
            employee=busy_employee,
            brand=other_brand,
            process=other_process,
        )
        BrandProcessRule.objects.create(
            brand=other_brand,
            process=other_process,
            operating_mode=BrandProcessRule.OperatingMode.ALL_DAYS,
            minimum_staffing=1,
        )
        RosterEntry.objects.create(
            roster_month=self.roster,
            employee=busy_employee,
            date=date(2026, 12, 2),
            status=RosterEntry.Status.WORKING,
            brand=other_brand,
            process=other_process,
        )

        validate_roster(self.roster)

        gap = self.roster.conflicts.get(
            date=date(2026, 12, 2),
            brand=self.brand,
            process=self.process,
            category='COVERAGE_GAP',
        )
        self.assertNotIn('Busy cover', gap.message)
        self.assertIn('Asha (primary · already working another process for this brand)', gap.message)
