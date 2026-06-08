from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User
from django.contrib import messages
from django.utils import timezone
from django.http import HttpResponse, JsonResponse
from django.db.models import Count, Q, Avg
from django.core.mail import send_mail
from django.conf import settings
import csv
import io
from datetime import date, timedelta, datetime
from .models import Employee, Department, AttendanceRecord, LeaveRequest, Notification
from .forms import (EmployeeRegistrationForm, EmployeeEditForm, BiometricClockForm,
                    LeaveRequestForm, AttendanceFilterForm, DepartmentForm, ChangePINForm)


def is_admin(user):
    return user.is_staff or user.is_superuser


def send_notification_email(employee, subject, message):
    try:
        send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [employee.user.email], fail_silently=True)
    except Exception:
        pass


# ── Auth ──────────────────────────────────────────────────
def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            return redirect('dashboard')
        messages.error(request, 'Invalid credentials.')
    return render(request, 'attendance/login.html')


def logout_view(request):
    logout(request)
    return redirect('login')


# ── Dashboard ─────────────────────────────────────────────
@login_required
def dashboard(request):
    today = timezone.localdate()
    if is_admin(request.user):
        total_employees = Employee.objects.filter(status='active').count()
        present_today = AttendanceRecord.objects.filter(date=today, clock_in__isnull=False).count()
        absent_today = total_employees - present_today
        late_today = AttendanceRecord.objects.filter(date=today, status='late').count()
        recent_records = AttendanceRecord.objects.filter(date=today).select_related('employee__user').order_by('-clock_in')[:10]
        pending_leaves = LeaveRequest.objects.filter(status='pending').count()
        departments = Department.objects.annotate(emp_count=Count('employee')).all()
        context = {
            'total_employees': total_employees,
            'present_today': present_today,
            'absent_today': absent_today,
            'late_today': late_today,
            'recent_records': recent_records,
            'pending_leaves': pending_leaves,
            'departments': departments,
            'today': today,
            'is_admin': True,
        }
    else:
        try:
            employee = request.user.employee
        except Employee.DoesNotExist:
            messages.error(request, 'Employee profile not found.')
            return redirect('login')
        today_record = employee.today_record
        month_start = today.replace(day=1)
        monthly_records = employee.attendance_records.filter(date__gte=month_start)
        present_days = monthly_records.filter(status__in=['present', 'late']).count()
        late_days = monthly_records.filter(status='late').count()
        absent_days = monthly_records.filter(status='absent').count()
        recent_records = employee.attendance_records.all()[:7]
        notifications = employee.notifications.filter(is_read=False)[:5]
        context = {
            'employee': employee,
            'today_record': today_record,
            'present_days': present_days,
            'late_days': late_days,
            'absent_days': absent_days,
            'recent_records': recent_records,
            'notifications': notifications,
            'today': today,
            'is_admin': False,
        }
    return render(request, 'attendance/dashboard.html', context)


# ── Biometric Clock In/Out ─────────────────────────────────
def clock_terminal(request):
    """Public terminal for biometric clock in/out"""
    message = None
    msg_type = None
    if request.method == 'POST':
        form = BiometricClockForm(request.POST)
        if form.is_valid():
            employee = form.cleaned_data['employee']
            today = timezone.localdate()
            now = timezone.now()
            record, created = AttendanceRecord.objects.get_or_create(
                employee=employee, date=today,
                defaults={'clock_in': now, 'ip_address': request.META.get('REMOTE_ADDR', ''), 'device_info': request.META.get('HTTP_USER_AGENT', '')[:200]}
            )
            if created:
                # Clock In
                work_start = now.replace(hour=8, minute=0, second=0, microsecond=0)
                if now > work_start:
                    record.status = 'late'
                    record.save()
                    message = f"⚠ Clocked IN (Late) — {employee.full_name} at {now.strftime('%I:%M %p')}"
                    msg_type = 'warning'
                else:
                    message = f"✓ Clocked IN — {employee.full_name} at {now.strftime('%I:%M %p')}"
                    msg_type = 'success'
                # Notify
                if employee.notify_on_checkin:
                    Notification.objects.create(employee=employee, message=f"Clock-in recorded at {now.strftime('%I:%M %p')} on {today}")
                    send_notification_email(employee, 'Clock-In Recorded', f"Hi {employee.full_name},\n\nYour clock-in was recorded at {now.strftime('%I:%M %p')} on {today}.\n\nBiometric Attendance System")
            elif not record.clock_out:
                # Clock Out
                record.clock_out = now
                record.save()
                hours = record.hours_worked
                message = f"✓ Clocked OUT — {employee.full_name} at {now.strftime('%I:%M %p')} | {hours}h worked"
                msg_type = 'success'
                if employee.notify_on_checkin:
                    Notification.objects.create(employee=employee, message=f"Clock-out recorded at {now.strftime('%I:%M %p')} — {hours}h worked")
                    send_notification_email(employee, 'Clock-Out Recorded', f"Hi {employee.full_name},\n\nYour clock-out was recorded at {now.strftime('%I:%M %p')}.\nHours worked: {hours}h\n\nBiometric Attendance System")
            else:
                message = f"Already clocked in and out today."
                msg_type = 'info'
        else:
            message = "Invalid Employee ID or PIN. Please try again."
            msg_type = 'error'
        form = BiometricClockForm()
    else:
        form = BiometricClockForm()
    return render(request, 'attendance/clock_terminal.html', {'form': form, 'message': message, 'msg_type': msg_type, 'now': timezone.now()})


# ── Employee Management ───────────────────────────────────
@login_required
@user_passes_test(is_admin)
def employee_list(request):
    q = request.GET.get('q', '')
    dept = request.GET.get('dept', '')
    status = request.GET.get('status', 'active')
    employees = Employee.objects.select_related('user', 'department').all()
    if q:
        employees = employees.filter(Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q) | Q(employee_id__icontains=q))
    if dept:
        employees = employees.filter(department_id=dept)
    if status:
        employees = employees.filter(status=status)
    departments = Department.objects.all()
    return render(request, 'attendance/employee_list.html', {'employees': employees, 'departments': departments, 'q': q, 'selected_dept': dept, 'selected_status': status})


@login_required
@user_passes_test(is_admin)
def employee_register(request):
    if request.method == 'POST':
        form = EmployeeRegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            user = User.objects.create_user(
                username=form.cleaned_data['username'],
                email=form.cleaned_data['email'],
                password=form.cleaned_data['password'],
                first_name=form.cleaned_data['first_name'],
                last_name=form.cleaned_data['last_name'],
            )
            employee = form.save(commit=False)
            employee.user = user
            employee.save()
            send_notification_email(employee, 'Welcome to Biometric Attendance System',
                f"Hi {employee.full_name},\n\nYour account has been created.\nEmployee ID: {employee.employee_id}\n\nPlease keep your PIN secure.\n\nRegards,\nHR Team")
            messages.success(request, f'Employee {employee.full_name} registered successfully.')
            return redirect('employee_list')
    else:
        form = EmployeeRegistrationForm()
    return render(request, 'attendance/employee_form.html', {'form': form, 'action': 'Register'})


@login_required
@user_passes_test(is_admin)
def employee_edit(request, pk):
    employee = get_object_or_404(Employee, pk=pk)
    if request.method == 'POST':
        form = EmployeeEditForm(request.POST, request.FILES, instance=employee)
        if form.is_valid():
            employee.user.first_name = form.cleaned_data.get('first_name', employee.user.first_name)
            employee.user.last_name = form.cleaned_data.get('last_name', employee.user.last_name)
            employee.user.email = form.cleaned_data.get('email', employee.user.email)
            employee.user.save()
            form.save()
            messages.success(request, 'Employee updated.')
            return redirect('employee_list')
    else:
        form = EmployeeEditForm(instance=employee, initial={'first_name': employee.user.first_name, 'last_name': employee.user.last_name, 'email': employee.user.email})
    return render(request, 'attendance/employee_form.html', {'form': form, 'action': 'Edit', 'employee': employee})


@login_required
@user_passes_test(is_admin)
def employee_detail(request, pk):
    employee = get_object_or_404(Employee, pk=pk)
    today = timezone.localdate()
    month_start = today.replace(day=1)
    records = employee.attendance_records.filter(date__gte=month_start).order_by('-date')
    stats = {
        'present': records.filter(status='present').count(),
        'late': records.filter(status='late').count(),
        'absent': records.filter(status='absent').count(),
    }
    return render(request, 'attendance/employee_detail.html', {'employee': employee, 'records': records, 'stats': stats})


@login_required
@user_passes_test(is_admin)
def employee_delete(request, pk):
    employee = get_object_or_404(Employee, pk=pk)
    if request.method == 'POST':
        user = employee.user
        employee.delete()
        user.delete()
        messages.success(request, 'Employee deleted.')
        return redirect('employee_list')
    return render(request, 'attendance/confirm_delete.html', {'employee': employee})


# ── Attendance Records ─────────────────────────────────────
@login_required
def attendance_list(request):
    form = AttendanceFilterForm(request.GET)
    records = AttendanceRecord.objects.select_related('employee__user', 'employee__department').all()
    if not is_admin(request.user):
        try:
            records = records.filter(employee=request.user.employee)
        except Employee.DoesNotExist:
            records = AttendanceRecord.objects.none()
    if form.is_valid():
        if form.cleaned_data.get('employee') and is_admin(request.user):
            records = records.filter(employee=form.cleaned_data['employee'])
        if form.cleaned_data.get('department') and is_admin(request.user):
            records = records.filter(employee__department=form.cleaned_data['department'])
        if form.cleaned_data.get('start_date'):
            records = records.filter(date__gte=form.cleaned_data['start_date'])
        if form.cleaned_data.get('end_date'):
            records = records.filter(date__lte=form.cleaned_data['end_date'])
        if form.cleaned_data.get('status'):
            records = records.filter(status=form.cleaned_data['status'])
    records = records.order_by('-date', '-clock_in')[:200]
    return render(request, 'attendance/attendance_list.html', {'records': records, 'form': form})


@login_required
@user_passes_test(is_admin)
def attendance_manual(request):
    """Admin can manually add/edit attendance"""
    if request.method == 'POST':
        emp_id = request.POST.get('employee')
        rec_date = request.POST.get('date')
        clock_in_str = request.POST.get('clock_in')
        clock_out_str = request.POST.get('clock_out')
        status = request.POST.get('status', 'present')
        notes = request.POST.get('notes', '')
        try:
            employee = Employee.objects.get(pk=emp_id)
            rec_date = date.fromisoformat(rec_date)
            record, _ = AttendanceRecord.objects.get_or_create(employee=employee, date=rec_date)
            if clock_in_str:
                record.clock_in = timezone.make_aware(datetime.strptime(f"{rec_date} {clock_in_str}", "%Y-%m-%d %H:%M"))
            if clock_out_str:
                record.clock_out = timezone.make_aware(datetime.strptime(f"{rec_date} {clock_out_str}", "%Y-%m-%d %H:%M"))
            record.status = status
            record.notes = notes
            record.save()
            messages.success(request, 'Attendance record saved.')
        except Exception as e:
            messages.error(request, f'Error: {e}')
        return redirect('attendance_list')
    employees = Employee.objects.filter(status='active').select_related('user')
    return render(request, 'attendance/attendance_manual.html', {'employees': employees, 'today': timezone.localdate()})


# ── Reports & Exports ──────────────────────────────────────
@login_required
def reports(request):
    today = timezone.localdate()
    month_start = today.replace(day=1)
    departments = Department.objects.annotate(
        present=Count('employee__attendance_records', filter=Q(employee__attendance_records__date__gte=month_start, employee__attendance_records__status__in=['present', 'late'])),
        total_emp=Count('employee', filter=Q(employee__status='active'))
    )
    summary = {
        'present': AttendanceRecord.objects.filter(date=today, clock_in__isnull=False).count(),
        'absent': Employee.objects.filter(status='active').count() - AttendanceRecord.objects.filter(date=today, clock_in__isnull=False).count(),
        'late': AttendanceRecord.objects.filter(date=today, status='late').count(),
        'on_leave': AttendanceRecord.objects.filter(date=today, status='on_leave').count(),
    }
    return render(request, 'attendance/reports.html', {'departments': departments, 'summary': summary, 'today': today, 'month_start': month_start})


@login_required
def export_csv(request):
    records = AttendanceRecord.objects.select_related('employee__user', 'employee__department').all()
    if not is_admin(request.user):
        try:
            records = records.filter(employee=request.user.employee)
        except:
            records = AttendanceRecord.objects.none()
    start = request.GET.get('start')
    end = request.GET.get('end')
    if start:
        records = records.filter(date__gte=start)
    if end:
        records = records.filter(date__lte=end)
    records = records.order_by('-date')

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="attendance_{date.today()}.csv"'
    writer = csv.writer(response)
    writer.writerow(['Employee ID', 'Name', 'Department', 'Date', 'Clock In', 'Clock Out', 'Hours Worked', 'Status', 'Notes'])
    for r in records:
        writer.writerow([
            r.employee.employee_id, r.employee.full_name,
            r.employee.department.name if r.employee.department else '',
            r.date,
            r.clock_in.strftime('%H:%M:%S') if r.clock_in else '',
            r.clock_out.strftime('%H:%M:%S') if r.clock_out else '',
            r.hours_worked or '',
            r.get_status_display(), r.notes
        ])
    return response


@login_required
def export_pdf(request):
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet

    records = AttendanceRecord.objects.select_related('employee__user', 'employee__department').order_by('-date')[:100]
    if not is_admin(request.user):
        try:
            records = records.filter(employee=request.user.employee)
        except:
            records = AttendanceRecord.objects.none()

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4))
    styles = getSampleStyleSheet()
    elements = []
    elements.append(Paragraph("Attendance Report", styles['Title']))
    elements.append(Paragraph(f"Generated: {date.today()}", styles['Normal']))
    elements.append(Spacer(1, 12))

    data = [['Emp ID', 'Name', 'Department', 'Date', 'Clock In', 'Clock Out', 'Hours', 'Status']]
    for r in records:
        data.append([
            r.employee.employee_id, r.employee.full_name,
            r.employee.department.name if r.employee.department else '-',
            str(r.date),
            r.clock_in.strftime('%H:%M') if r.clock_in else '-',
            r.clock_out.strftime('%H:%M') if r.clock_out else '-',
            str(r.hours_worked or '-'),
            r.get_status_display()
        ])

    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1a1a2e')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8f9fa')]),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
    ]))
    elements.append(table)
    doc.build(elements)
    buffer.seek(0)
    response = HttpResponse(buffer, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="attendance_{date.today()}.pdf"'
    return response


# ── Leave Requests ─────────────────────────────────────────
@login_required
def leave_list(request):
    if is_admin(request.user):
        leaves = LeaveRequest.objects.select_related('employee__user').order_by('-created_at')
    else:
        try:
            leaves = request.user.employee.leave_requests.order_by('-created_at')
        except:
            leaves = LeaveRequest.objects.none()
    return render(request, 'attendance/leave_list.html', {'leaves': leaves})


@login_required
def leave_request(request):
    if request.method == 'POST':
        form = LeaveRequestForm(request.POST)
        if form.is_valid():
            try:
                leave = form.save(commit=False)
                leave.employee = request.user.employee
                leave.save()
                # Notify admins
                admin_emails = list(User.objects.filter(is_staff=True).values_list('email', flat=True))
                send_mail('New Leave Request', f"{leave.employee.full_name} has requested {leave.leave_type} leave from {leave.start_date} to {leave.end_date}.", settings.DEFAULT_FROM_EMAIL, admin_emails, fail_silently=True)
                messages.success(request, 'Leave request submitted.')
                return redirect('leave_list')
            except Employee.DoesNotExist:
                messages.error(request, 'Employee profile not found.')
    else:
        form = LeaveRequestForm()
    return render(request, 'attendance/leave_form.html', {'form': form})


@login_required
@user_passes_test(is_admin)
def leave_review(request, pk):
    leave = get_object_or_404(LeaveRequest, pk=pk)
    if request.method == 'POST':
        action = request.POST.get('action')
        if action in ['approved', 'rejected']:
            leave.status = action
            leave.reviewed_by = request.user
            leave.reviewed_at = timezone.now()
            leave.save()
            Notification.objects.create(employee=leave.employee, message=f"Your leave request ({leave.leave_type}) from {leave.start_date} to {leave.end_date} has been {action}.")
            send_notification_email(leave.employee, f'Leave Request {action.title()}', f"Hi {leave.employee.full_name},\n\nYour leave request has been {action}.\n\nLeave Type: {leave.leave_type}\nFrom: {leave.start_date}\nTo: {leave.end_date}\n\nHR Team")
            messages.success(request, f'Leave request {action}.')
        return redirect('leave_list')
    return render(request, 'attendance/leave_review.html', {'leave': leave})


# ── Departments ────────────────────────────────────────────
@login_required
@user_passes_test(is_admin)
def department_list(request):
    departments = Department.objects.annotate(emp_count=Count('employee')).all()
    return render(request, 'attendance/department_list.html', {'departments': departments})


@login_required
@user_passes_test(is_admin)
def department_create(request):
    if request.method == 'POST':
        form = DepartmentForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Department created.')
            return redirect('department_list')
    else:
        form = DepartmentForm()
    return render(request, 'attendance/department_form.html', {'form': form})


# ── Profile / PIN ──────────────────────────────────────────
@login_required
def profile(request):
    try:
        employee = request.user.employee
    except Employee.DoesNotExist:
        return redirect('dashboard')
    return render(request, 'attendance/profile.html', {'employee': employee})


@login_required
def change_pin(request):
    try:
        employee = request.user.employee
    except Employee.DoesNotExist:
        return redirect('dashboard')
    if request.method == 'POST':
        form = ChangePINForm(request.POST)
        if form.is_valid():
            if employee.biometric_pin != form.cleaned_data['current_pin']:
                messages.error(request, 'Current PIN is incorrect.')
            else:
                employee.biometric_pin = form.cleaned_data['new_pin']
                employee.save()
                messages.success(request, 'PIN changed successfully.')
                return redirect('profile')
    else:
        form = ChangePINForm()
    return render(request, 'attendance/change_pin.html', {'form': form})


# ── AJAX ───────────────────────────────────────────────────
@login_required
def mark_notifications_read(request):
    if request.method == 'POST':
        try:
            request.user.employee.notifications.update(is_read=True)
        except:
            pass
    return JsonResponse({'status': 'ok'})
