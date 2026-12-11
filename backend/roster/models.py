from django.db import models

# Create your models here.
from django.db import models
from django.core.validators import MinValueValidator


class Pod(models.Model):
    name = models.CharField(max_length=100, unique=True)
    lead = models.ForeignKey('Employee', null=True, blank=True, on_delete=models.SET_NULL, related_name='led_pods')
    active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class Employee(models.Model):
    name = models.CharField(max_length=150)
    email = models.EmailField(unique=True)
    pod = models.ForeignKey(Pod, on_delete=models.PROTECT, related_name='employees')
    preferred_weekly_off = models.IntegerField(default=6, choices=[(i, i) for i in range(7)])
    active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class Brand(models.Model):
    name = models.CharField(max_length=150, unique=True)
    active = models.BooleanField(default=True)


class Process(models.Model):
    name = models.CharField(max_length=100, unique=True)
    code = models.CharField(max_length=20, unique=True)
    active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class EmployeeAssignment(models.Model):
    class CoverageRole(models.TextChoices):
        PRIMARY = 'PRIMARY', 'Primary owner'
        RELIEF = 'RELIEF', 'Relief coverage'

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name='assignments')
    brand = models.ForeignKey(Brand, on_delete=models.CASCADE, related_name='assignments')
    process = models.ForeignKey(Process, on_delete=models.CASCADE, related_name='assignments')
    coverage_role = models.CharField(max_length=10, choices=CoverageRole.choices, default=CoverageRole.PRIMARY)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['employee', 'brand', 'process'], name='unique_employee_assignment'),
            models.UniqueConstraint(
                fields=['brand', 'process'],
                condition=models.Q(coverage_role='PRIMARY'),
                name='unique_primary_brand_process',
            ),
        ]


class BrandProcessRule(models.Model):
    class OperatingMode(models.TextChoices):
        ALL_DAYS = 'ALL_DAYS', '365 days'
        DAILY_EXCEPT_HOLIDAYS = 'DAILY_EXCEPT_HOLIDAYS', 'Every day except public holidays'
        WEEKDAYS_AND_SATURDAY = 'WEEKDAYS_AND_SATURDAY', 'Sunday and public holidays off'
        CUSTOM = 'CUSTOM', 'Custom'

    brand = models.ForeignKey(Brand, on_delete=models.CASCADE, related_name='process_rules')
    process = models.ForeignKey(Process, on_delete=models.CASCADE, related_name='brand_rules')
    operating_mode = models.CharField(max_length=30, choices=OperatingMode.choices, default=OperatingMode.ALL_DAYS)
    minimum_staffing = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)
    custom_days = models.JSONField(default=list, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['brand', 'process'], name='unique_brand_process_rule'),
        ]


class PublicHoliday(models.Model):
    date = models.DateField()
    name = models.CharField(max_length=150)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['date'], name='unique_holiday_date')]


class EmployeeWeeklyOff(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name='weekly_offs')
    weekday = models.IntegerField(choices=[(i, i) for i in range(7)])
    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)


class EmployeeUnavailability(models.Model):
    class Type(models.TextChoices):
        LEAVE = 'LEAVE', 'Leave'
        COMP_OFF = 'COMP_OFF', 'Comp-off'
        OTHER = 'OTHER', 'Other unavailable'

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name='unavailability')
    start_date = models.DateField()
    end_date = models.DateField()
    type = models.CharField(max_length=20, choices=Type.choices)
    approved = models.BooleanField(default=True)


class RosterMonth(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'DRAFT', 'Draft'
        VALIDATED = 'VALIDATED', 'Validated'
        PUBLISHED = 'PUBLISHED', 'Published'

    month = models.DateField(unique=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class RosterEntry(models.Model):
    class Status(models.TextChoices):
        WORKING = 'WORKING', 'Working'
        OFF = 'OFF', 'Off'
        LEAVE = 'LEAVE', 'Leave'
        COMP_OFF = 'COMP_OFF', 'Comp-off'
        PUBLIC_HOLIDAY = 'PUBLIC_HOLIDAY', 'Public holiday'

    roster_month = models.ForeignKey(RosterMonth, on_delete=models.CASCADE, related_name='entries')
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name='roster_entries')
    date = models.DateField()
    status = models.CharField(max_length=20, choices=Status.choices)
    brand = models.ForeignKey(Brand, null=True, blank=True, on_delete=models.CASCADE)
    process = models.ForeignKey(Process, null=True, blank=True, on_delete=models.CASCADE)

    class Meta:
        ordering = ['date', 'employee_id']


class RosterConflict(models.Model):
    class Severity(models.TextChoices):
        ERROR = 'ERROR', 'Error'
        WARNING = 'WARNING', 'Warning'

    roster_month = models.ForeignKey(RosterMonth, on_delete=models.CASCADE, related_name='conflicts')
    date = models.DateField()
    severity = models.CharField(max_length=10, choices=Severity.choices, default=Severity.ERROR)
    category = models.CharField(max_length=50)
    message = models.TextField()
    brand = models.ForeignKey(Brand, null=True, blank=True, on_delete=models.CASCADE)
    process = models.ForeignKey(Process, null=True, blank=True, on_delete=models.CASCADE)
