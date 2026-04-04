from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth import get_user_model

User = get_user_model()

class CustomUserCreationForm(UserCreationForm):
    class Meta:
        model = User
        fields = ('email', 'name', 'user_type', 'age', 'gender', 'phone_number')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['user_type'].choices = [
            ('patient', 'Patient'),
            ('therapist', 'Therapist'),
        ]

    def clean_password2(self):
        password2 = self.cleaned_data.get('password2')
        self.validate_password_strength(password2)
        return password2

    def validate_password_strength(self, password):
        import re
        errors = []
        if len(password) < 8:
            errors.append('Password must be at least 8 characters long.')
        if not re.search(r'[A-Z]', password):
            errors.append('Password must contain at least one uppercase letter.')
        if not re.search(r'[a-z]', password):
            errors.append('Password must contain at least one lowercase letter.')
        if not re.search(r'\d', password):
            errors.append('Password must contain at least one number.')
        if not re.search(r'[^A-Za-z0-9]', password):
            errors.append('Password must contain at least one special character.')
        if errors:
            raise forms.ValidationError(errors)


class ProfileUpdateForm(forms.ModelForm):
    """Form for updating user profile information"""
    class Meta:
        model = User
        fields = ('name', 'email', 'phone_number', 'age', 'gender', 'height', 'weight')
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Your full name'}),
            'email': forms.EmailInput(attrs={'class': 'form-input', 'placeholder': 'your@email.com'}),
            'phone_number': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '+1 234 567 8900'}),
            'age': forms.NumberInput(attrs={'class': 'form-input', 'placeholder': 'Your age', 'min': 1, 'max': 120}),
            'gender': forms.Select(attrs={'class': 'form-input'}),
            'height': forms.NumberInput(attrs={'class': 'form-input', 'placeholder': 'Height in cm', 'step': '0.1'}),
            'weight': forms.NumberInput(attrs={'class': 'form-input', 'placeholder': 'Weight in kg', 'step': '0.1'}),
        }


class PasswordChangeForm(forms.Form):
    """Form for changing password"""
    current_password = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-input', 'placeholder': 'Current password'}),
        label='Current Password'
    )
    new_password = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-input', 'placeholder': 'New password'}),
        label='New Password',
        min_length=8
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-input', 'placeholder': 'Confirm new password'}),
        label='Confirm New Password'
    )

    def clean(self):
        cleaned_data = super().clean()
        new_password = cleaned_data.get('new_password')
        confirm_password = cleaned_data.get('confirm_password')

        if new_password and confirm_password and new_password != confirm_password:
            raise forms.ValidationError("New passwords don't match")

        # Password strength validation
        if new_password:
            import re
            errors = []
            if len(new_password) < 8:
                errors.append('Password must be at least 8 characters long.')
            if not re.search(r'[A-Z]', new_password):
                errors.append('Password must contain at least one uppercase letter.')
            if not re.search(r'[a-z]', new_password):
                errors.append('Password must contain at least one lowercase letter.')
            if not re.search(r'\d', new_password):
                errors.append('Password must contain at least one number.')
            if not re.search(r'[^A-Za-z0-9]', new_password):
                errors.append('Password must contain at least one special character.')
            if errors:
                raise forms.ValidationError(errors)

        return cleaned_data
