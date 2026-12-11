from datetime import date

from django.core.management.base import BaseCommand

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
        EmployeeAssignment.objects.all().delete()
        EmployeeWeeklyOff.objects.all().delete()
        pods = [
            Pod.objects.get_or_create(name=f'Pod {letter}')[0]
            for letter in ('Alpha', 'Bravo', 'Charlie', 'Delta', 'Echo', 'Foxtrot')
        ]
        processes = []
        for code, name in [('CS', 'Customer Support'), ('ACC', 'Abandoned Cart'), ('NDR', 'NDR'), ('RET', 'Retention'), ('REV', 'Reviews')]:
            processes.append(Process.objects.update_or_create(code=code, defaults={'name': name})[0])

        brands = [
            Brand.objects.update_or_create(name=name, defaults={'active': True})[0]
            for name in BRAND_NAMES
        ]

        employees = []
        for index in range(30):
            hard_weekly_off = index % 7
            employee, _ = Employee.objects.update_or_create(
                email=f'employee{index + 1}@datastraw.local',
                defaults={
                    'name': f'Employee {index + 1}',
                    'pod': pods[index % len(pods)],
                    'preferred_weekly_off': (index + 1) % 7,
                    'active': True,
                },
            )
            employees.append(employee)
            EmployeeWeeklyOff.objects.update_or_create(
                employee=employee,
                weekday=hard_weekly_off,
                defaults={},
            )
        Employee.objects.exclude(id__in=[employee.id for employee in employees]).update(active=False)
        Brand.objects.exclude(id__in=[brand.id for brand in brands]).update(active=False)
        BrandProcessRule.objects.exclude(brand__in=brands).delete()

        for index, brand in enumerate(brands):
            primary_employee = employees[index]
            relief_workers = (
                employees[25:30]
                if index < 20
                else [employees[25 + index - 20]]
            )
            for process in processes[:3]:
                EmployeeAssignment.objects.update_or_create(
                    employee=primary_employee,
                    brand=brand,
                    process=process,
                    defaults={
                        'coverage_role': EmployeeAssignment.CoverageRole.PRIMARY,
                        'active': True,
                    },
                )
                for relief_employee in relief_workers:
                    EmployeeAssignment.objects.update_or_create(
                        employee=relief_employee,
                        brand=brand,
                        process=process,
                        defaults={
                            'coverage_role': EmployeeAssignment.CoverageRole.RELIEF,
                            'active': True,
                        },
                    )

        for index, brand in enumerate(brands):
            for process_index, process in enumerate(processes[:3]):
                if process.code == 'CS':
                    mode = 'ALL_DAYS'
                    minimum = 1
                elif process.code == 'ACC':
                    mode = 'DAILY_EXCEPT_HOLIDAYS'
                    minimum = 1
                else:
                    mode = 'WEEKDAYS_AND_SATURDAY'
                    minimum = 1
                BrandProcessRule.objects.update_or_create(
                    brand=brand,
                    process=process,
                    defaults={
                        'operating_mode': mode,
                        'minimum_staffing': minimum,
                    },
                )

        PublicHoliday.objects.update_or_create(date=date(2026, 1, 26), defaults={'name': 'Republic Day'})
        PublicHoliday.objects.update_or_create(date=date(2026, 8, 15), defaults={'name': 'Independence Day'})
        PublicHoliday.objects.update_or_create(date=date(2026, 12, 25), defaults={'name': 'Christmas'})

        self.stdout.write(self.style.SUCCESS(
            'Seeded 30 employees, 25 brands (20 with one primary, 5 with dedicated relief), '
            '5 processes, pods, rules, and holidays.'
        ))
