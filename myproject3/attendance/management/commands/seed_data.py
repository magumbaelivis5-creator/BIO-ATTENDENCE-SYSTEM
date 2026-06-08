from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from attendance.models import Employee, Department, AttendanceRecord
from django.utils import timezone
from datetime import timedelta
import random

class Command(BaseCommand):
    help = 'Seed demo data'

    def handle(self, *args, **kwargs):
        # Superuser
        if not User.objects.filter(username='admin').exists():
            User.objects.create_superuser('admin', 'admin@demo.com', 'admin123', first_name='Admin', last_name='User')
            self.stdout.write('Created admin user (admin/admin123)')

        # Departments
        depts = ['Engineering', 'HR', 'Finance', 'Operations', 'Marketing']
        dept_objs = {}
        for d in depts:
            obj, _ = Department.objects.get_or_create(name=d, defaults={'description': f'{d} department'})
            dept_objs[d] = obj

        # Employees
        sample = [
            ('Alice', 'Nakamura', 'EMP001', 'Engineering', 'Lead Developer'),
            ('Bob', 'Ochieng', 'EMP002', 'HR', 'HR Manager'),
            ('Carol', 'Namutebi', 'EMP003', 'Finance', 'Accountant'),
            ('David', 'Ssemakula', 'EMP004', 'Operations', 'Operations Lead'),
            ('Eve', 'Mukasa', 'EMP005', 'Marketing', 'Marketing Exec'),
        ]
        for fn, ln, eid, dept, pos in sample:
            if not User.objects.filter(username=eid.lower()).exists():
                user = User.objects.create_user(eid.lower(), f'{fn.lower()}@demo.com', 'pass1234', first_name=fn, last_name=ln)
                Employee.objects.create(user=user, employee_id=eid, department=dept_objs[dept], position=pos, biometric_pin='1234', status='active')
                self.stdout.write(f'Created {fn} {ln} ({eid}/1234)')

        # Sample attendance for last 7 days
        today = timezone.localdate()
        for emp in Employee.objects.all():
            for i in range(7):
                d = today - timedelta(days=i)
                if d.weekday() < 5 and not AttendanceRecord.objects.filter(employee=emp, date=d).exists():
                    h_in = random.randint(7, 9)
                    h_out = random.randint(16, 18)
                    cin = timezone.make_aware(timezone.datetime(d.year, d.month, d.day, h_in, random.randint(0, 59)))
                    cout = timezone.make_aware(timezone.datetime(d.year, d.month, d.day, h_out, random.randint(0, 59)))
                    status = 'late' if h_in >= 9 else 'present'
                    AttendanceRecord.objects.create(employee=emp, date=d, clock_in=cin, clock_out=cout, status=status)
        self.stdout.write(self.style.SUCCESS('Seed complete!'))
