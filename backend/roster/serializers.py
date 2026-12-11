from rest_framework import serializers
from .models import *


class PodSerializer(serializers.ModelSerializer):
    lead_name = serializers.CharField(source='lead.name', read_only=True)

    class Meta:
        model = Pod
        fields = ['id', 'name', 'lead', 'lead_name', 'active']


class EmployeeSerializer(serializers.ModelSerializer):
    pod_name = serializers.CharField(source='pod.name', read_only=True)
    weekly_off_days = serializers.SerializerMethodField()

    def get_weekly_off_days(self, employee):
        return list(employee.weekly_offs.values_list('weekday', flat=True))

    class Meta:
        model = Employee
        fields = ['id', 'name', 'email', 'pod', 'pod_name', 'preferred_weekly_off', 'weekly_off_days', 'active']


class BrandSerializer(serializers.ModelSerializer):
    class Meta:
        model = Brand
        fields = '__all__'


class ProcessSerializer(serializers.ModelSerializer):
    class Meta:
        model = Process
        fields = '__all__'


class AssignmentSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source='employee.name', read_only=True)
    brand_name = serializers.CharField(source='brand.name', read_only=True)
    process_name = serializers.CharField(source='process.name', read_only=True)

    class Meta:
        model = EmployeeAssignment
        fields = ['id', 'employee', 'employee_name', 'brand', 'brand_name', 'process', 'process_name', 'coverage_role', 'active']


class RuleSerializer(serializers.ModelSerializer):
    brand_name = serializers.CharField(source='brand.name', read_only=True)
    process_name = serializers.CharField(source='process.name', read_only=True)

    class Meta:
        model = BrandProcessRule
        fields = '__all__'


class HolidaySerializer(serializers.ModelSerializer):
    class Meta:
        model = PublicHoliday
        fields = '__all__'


class UnavailabilitySerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source='employee.name', read_only=True)

    class Meta:
        model = EmployeeUnavailability
        fields = '__all__'


class RosterEntrySerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source='employee.name', read_only=True)
    brand_name = serializers.CharField(source='brand.name', read_only=True, allow_null=True)
    process_name = serializers.CharField(source='process.name', read_only=True, allow_null=True)

    class Meta:
        model = RosterEntry
        fields = ['id', 'roster_month', 'employee', 'employee_name', 'date', 'status', 'brand', 'brand_name', 'process', 'process_name']


class RosterConflictSerializer(serializers.ModelSerializer):
    brand_name = serializers.CharField(source='brand.name', read_only=True, allow_null=True)
    process_name = serializers.CharField(source='process.name', read_only=True, allow_null=True)

    class Meta:
        model = RosterConflict
        fields = ['id', 'date', 'severity', 'category', 'message', 'brand', 'brand_name', 'process', 'process_name']


class RosterMonthSerializer(serializers.ModelSerializer):
    conflicts = RosterConflictSerializer(many=True, read_only=True)
    entries = RosterEntrySerializer(many=True, read_only=True)

    class Meta:
        model = RosterMonth
        fields = ['id', 'month', 'status', 'created_at', 'updated_at', 'entries', 'conflicts']


class RosterSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = RosterMonth
        fields = ['id', 'month', 'status', 'created_at', 'updated_at']
