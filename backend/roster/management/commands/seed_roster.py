from datetime import date

from django.core.management.base import BaseCommand
from django.db import transaction

from roster.models import (
    Brand, BrandProcessRule, Employee, EmployeeAssignment, EmployeeWeeklyOff,
    Pod, Process, PublicHoliday,
)

BRAND_NAMES = [
    'Aster Home',
    'BluePeak Apparel',
    'Cedar & Stone',
    'Daylight Market',
    'Evergreen Goods',
    'Fable & Form',
    'Golden Hour',
    'Harbor House',
    'Indigo Trail',
    'Juniper Lane',
    'Kindred Kitchen',
    'Lumen Living',
    'Maple & Main',
    'Northstar Outfitters',
    'Oak & Olive',
    'Pine & Poppy',
    'Quiet Current',
    'Riverbend Supply',
    'Silver Fern',
    'TrueNorth Tech',
    'Urban Orchard',
    'Violet & Vine',
    'Willow Works',
    'Yonder Goods',
    'Zephyr Home',
]


class Command(BaseCommand):
    help = 'Seed a realistic roster dataset'

    def handle(self, *args, **options):
        with transaction.atomic():
            EmployeeAssignment.objects.all().delete()
            EmployeeWeeklyOff.objects.all().delete()

            pod_names = [f'Pod {letter}' for letter in ('Alpha', 'Bravo', 'Charlie', 'Delta', 'Echo', 'Foxtrot')]
            Pod.objects.bulk_create(
                [Pod(name=name) for name in pod_names],
                ignore_conflicts=True,
            )
            pods_by_name = {
                pod.name: pod for pod in Pod.objects.filter(name__in=pod_names)
            }
            pods = [pods_by_name[name] for name in pod_names]

            process_specs = [
                ('CS', 'Customer Support'),
                ('ACC', 'Abandoned Cart'),
                ('NDR', 'NDR'),
                ('RET', 'Retention'),
                ('REV', 'Reviews'),
            ]
            Process.objects.bulk_create(
                [Process(code=code, name=name) for code, name in process_specs],
                update_conflicts=True,
                unique_fields=['code'],
                update_fields=['name'],
            )
            processes_by_code = {
                process.code: process
                for process in Process.objects.filter(
                    code__in=[code for code, _ in process_specs]
                )
            }
            processes = [processes_by_code[code] for code, _ in process_specs]

            Brand.objects.bulk_create(
                [Brand(name=name, active=True) for name in BRAND_NAMES],
                update_conflicts=True,
                unique_fields=['name'],
                update_fields=['active'],
            )
            brands_by_name = {
                brand.name: brand
                for brand in Brand.objects.filter(name__in=BRAND_NAMES)
            }
            brands = [brands_by_name[name] for name in BRAND_NAMES]

            employee_specs = []
            for index in range(30):
                employee_specs.append({
                    'email': f'employee{index + 1}@datastraw.local',
                    'name': f'Employee {index + 1}',
                    'pod': pods[index % len(pods)],
                    'preferred_weekly_off': (index + 1) % 7,
                    'active': True,
                })
            Employee.objects.bulk_create(
                [
                    Employee(
                        email=spec['email'],
                        name=spec['name'],
                        pod=spec['pod'],
                        preferred_weekly_off=spec['preferred_weekly_off'],
                        active=spec['active'],
                    )
                    for spec in employee_specs
                ],
                update_conflicts=True,
                unique_fields=['email'],
                update_fields=['name', 'pod', 'preferred_weekly_off', 'active'],
            )
            employees_by_email = {
                employee.email: employee
                for employee in Employee.objects.filter(
                    email__in=[spec['email'] for spec in employee_specs]
                )
            }
            employees = [employees_by_email[spec['email']] for spec in employee_specs]
            Employee.objects.exclude(
                id__in=[employee.id for employee in employees]
            ).update(active=False)
            Brand.objects.exclude(id__in=[brand.id for brand in brands]).update(active=False)
            BrandProcessRule.objects.exclude(brand__in=brands).delete()

            EmployeeWeeklyOff.objects.bulk_create([
                EmployeeWeeklyOff(
                    employee=employee,
                    weekday=employee.preferred_weekly_off,
                )
                for employee in employees
            ])

            assignment_rows = []
            for index, brand in enumerate(brands):
                primary_employee = employees[index]
                relief_workers = (
                    employees[25:30]
                    if index < 20
                    else [employees[25 + index - 20]]
                )
                for process in processes[:3]:
                    assignment_rows.append(EmployeeAssignment(
                        employee=primary_employee,
                        brand=brand,
                        process=process,
                        coverage_role=EmployeeAssignment.CoverageRole.PRIMARY,
                        active=True,
                    ))
                    assignment_rows.extend(
                        EmployeeAssignment(
                            employee=relief_employee,
                            brand=brand,
                            process=process,
                            coverage_role=EmployeeAssignment.CoverageRole.RELIEF,
                            active=True,
                        )
                        for relief_employee in relief_workers
                    )
            EmployeeAssignment.objects.bulk_create(assignment_rows)

            rule_rows = []
            for brand in brands:
                for process in processes[:3]:
                    if process.code == 'CS':
                        mode = BrandProcessRule.OperatingMode.ALL_DAYS
                    elif process.code == 'ACC':
                        mode = BrandProcessRule.OperatingMode.DAILY_EXCEPT_HOLIDAYS
                    else:
                        mode = BrandProcessRule.OperatingMode.WEEKDAYS_AND_SATURDAY
                    rule_rows.append(BrandProcessRule(
                        brand=brand,
                        process=process,
                        operating_mode=mode,
                        minimum_staffing=1,
                    ))
            BrandProcessRule.objects.bulk_create(
                rule_rows,
                update_conflicts=True,
                unique_fields=['brand', 'process'],
                update_fields=['operating_mode', 'minimum_staffing'],
            )

            PublicHoliday.objects.bulk_create(
                [
                    PublicHoliday(date=date(2026, 1, 26), name='Republic Day'),
                    PublicHoliday(date=date(2026, 8, 15), name='Independence Day'),
                    PublicHoliday(date=date(2026, 12, 25), name='Christmas'),
                ],
                update_conflicts=True,
                unique_fields=['date'],
                update_fields=['name'],
            )

        self.stdout.write(self.style.SUCCESS(
            'Seeded 30 employees, 25 brands (20 with one primary, 5 with dedicated relief), '
            '5 processes, pods, rules, and holidays.'
        ))
