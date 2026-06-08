from django.contrib import admin
from .models import Employee, Department, AttendanceRecord, LeaveRequest, Notification

@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ['name', 'created_at']

@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ['employee_id', 'full_name', 'department', 'position', 'status']
    list_filter = ['status', 'department']
    search_fields = ['employee_id', 'user__first_name', 'user__last_name']

@admin.register(AttendanceRecord)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ['employee', 'date', 'clock_in', 'clock_out', 'status']
    list_filter = ['status', 'date']

@admin.register(LeaveRequest)
class LeaveAdmin(admin.ModelAdmin):
    list_display = ['employee', 'leave_type', 'start_date', 'end_date', 'status']
    list_filter = ['status', 'leave_type']

admin.site.register(Notification)
