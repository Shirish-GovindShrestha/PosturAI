import os

from django import forms

from core.models import Report


class ReportUploadForm(forms.ModelForm):
    class Meta:
        model = Report
        fields = ('report_file', 'description')
        widgets = {
            'description': forms.Textarea(attrs={
                'rows': 3,
                'placeholder': 'Optional notes about this report...',
            }),
        }

    def clean_report_file(self):
        report_file = self.cleaned_data['report_file']
        content_type = (report_file.content_type or '').lower()
        extension = os.path.splitext(report_file.name)[1].lower()

        allowed_content_types = {
            'application/pdf',
            'image/jpeg',
            'image/jpg',
            'image/png',
        }
        allowed_extensions = {'.pdf', '.jpg', '.jpeg', '.png'}

        if extension not in allowed_extensions:
            raise forms.ValidationError('Only PDF, JPG, JPEG, and PNG files are allowed.')

        if content_type and content_type not in allowed_content_types:
            raise forms.ValidationError('Unsupported file type. Please upload a PDF, JPG, or PNG file.')

        max_size_bytes = 10 * 1024 * 1024
        if report_file.size > max_size_bytes:
            raise forms.ValidationError('File size must be 10 MB or smaller.')

        return report_file