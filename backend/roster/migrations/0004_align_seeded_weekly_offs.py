from django.db import migrations


def align_seeded_weekly_offs(apps, schema_editor):
    Employee = apps.get_model('roster', 'Employee')
    EmployeeWeeklyOff = apps.get_model('roster', 'EmployeeWeeklyOff')
    database = schema_editor.connection.alias

    employees = Employee.objects.using(database).filter(
        email__endswith='@datastraw.local',
    )
    for employee in employees.iterator():
        previous_weekday = (employee.preferred_weekly_off - 1) % 7
        EmployeeWeeklyOff.objects.using(database).filter(
            employee_id=employee.pk,
            weekday=previous_weekday,
            effective_from__isnull=True,
            effective_to__isnull=True,
        ).update(weekday=employee.preferred_weekly_off)


class Migration(migrations.Migration):

    dependencies = [
        ('roster', '0003_sample_brand_names'),
    ]

    operations = [
        migrations.RunPython(align_seeded_weekly_offs, migrations.RunPython.noop),
    ]
