from django import forms
from django.contrib.auth.models import User
from .models import Employee, Department, AttendanceRecord, LeaveRequest


class EmployeeRegistrationForm(forms.ModelForm):
    first_name = forms.CharField(max_length=50)
    last_name = forms.CharField(max_length=50)
    email = forms.EmailField()
    username = forms.CharField(max_length=50)
    password = forms.CharField(widget=forms.PasswordInput)
    confirm_password = forms.CharField(widget=forms.PasswordInput, label='Confirm Password')

    class Meta:
        model = Employee
        fields = ['employee_id', 'department', 'position', 'phone', 'photo', 'biometric_pin', 'notify_on_checkin']
        widgets = {
            'biometric_pin': forms.PasswordInput(attrs={'placeholder': '4-6 digit PIN', 'maxlength': 6}),
        }

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('password') != cleaned.get('confirm_password'):
            raise forms.ValidationError("Passwords do not match.")
        pin = cleaned.get('biometric_pin', '')
        if not pin.isdigit() or not (4 <= len(pin) <= 6):
            raise forms.ValidationError("PIN must be 4-6 digits.")
        return cleaned

    def clean_username(self):
        username = self.cleaned_data.get('username')
        if User.objects.filter(username=username).exists():
            raise forms.ValidationError("Username already exists.")
        return username

    def clean_email(self):
        email = self.cleaned_data.get('email')
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("Email already in use.")
        return email


class EmployeeEditForm(forms.ModelForm):
    first_name = forms.CharField(max_length=50)
    last_name = forms.CharField(max_length=50)
    email = forms.EmailField()

    class Meta:
        model = Employee
        fields = ['department', 'position', 'phone', 'photo', 'status', 'notify_on_checkin']


class BiometricClockForm(forms.Form):
    employee_id = forms.CharField(max_length=20, label='Employee ID')
    pin = forms.CharField(max_length=6, widget=forms.PasswordInput, label='Biometric PIN')

    def clean(self):
        cleaned = super().clean()
        emp_id = cleaned.get('employee_id')
        pin = cleaned.get('pin')
        if emp_id and pin:
            try:
                employee = Employee.objects.get(employee_id=emp_id, status='active')
                if employee.biometric_pin != pin:
                    raise forms.ValidationError("Invalid Employee ID or PIN.")
                cleaned['employee'] = employee
            except Employee.DoesNotExist:
                raise forms.ValidationError("Invalid Employee ID or PIN.")
        return cleaned


class LeaveRequestForm(forms.ModelForm):
    class Meta:
        model = LeaveRequest
        fields = ['leave_type', 'start_date', 'end_date', 'reason']
        widgets = {
            'start_date': forms.DateInput(attrs={'type': 'date'}),
            'end_date': forms.DateInput(attrs={'type': 'date'}),
        }


class AttendanceFilterForm(forms.Form):
    employee = forms.ModelChoiceField(queryset=Employee.objects.all(), required=False, empty_label="All Employees")
    department = forms.ModelChoiceField(queryset=Department.objects.all(), required=False, empty_label="All Departments")
    start_date = forms.DateField(required=False, widget=forms.DateInput(attrs={'type': 'date'}))
    end_date = forms.DateField(required=False, widget=forms.DateInput(attrs={'type': 'date'}))
    status = forms.ChoiceField(choices=[('', 'All')] + AttendanceRecord.STATUS_CHOICES, required=False)


class DepartmentForm(forms.ModelForm):
    class Meta:
        model = Department
        fields = ['name', 'description']


class ChangePINForm(forms.Form):
    current_pin = forms.CharField(max_length=6, widget=forms.PasswordInput)
    new_pin = forms.CharField(max_length=6, widget=forms.PasswordInput)
    confirm_pin = forms.CharField(max_length=6, widget=forms.PasswordInput)

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('new_pin') != cleaned.get('confirm_pin'):
            raise forms.ValidationError("New PINs do not match.")
        pin = cleaned.get('new_pin', '')
        if not pin.isdigit() or not (4 <= len(pin) <= 6):
            raise forms.ValidationError("PIN must be 4-6 digits.")
        return cleaned
