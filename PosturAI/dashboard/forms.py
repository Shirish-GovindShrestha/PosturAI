import os
import json

from django import forms

from core.models import ClassifierModelVersion, Exercise, Report, SystemConfig, User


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


class ClassifierModelUploadForm(forms.ModelForm):
    class Meta:
        model = ClassifierModelVersion
        fields = ('version_label', 'model_file', 'notes')
        widgets = {
            'notes': forms.Textarea(attrs={'rows': 3}),
        }

    def clean_version_label(self):
        value = self.cleaned_data['version_label'].strip()
        if not value:
            raise forms.ValidationError('Version label is required.')
        return value

    def clean_model_file(self):
        model_file = self.cleaned_data['model_file']
        extension = os.path.splitext(model_file.name)[1].lower()
        if extension != '.onnx':
            raise forms.ValidationError('Only .onnx model files are allowed.')

        if model_file.size <= 0:
            raise forms.ValidationError('Uploaded model file is empty.')

        try:
            import onnx
            model_proto = onnx.load_model_from_string(model_file.read())
            onnx.checker.check_model(model_proto)
            model_file.seek(0)
        except ImportError as exc:
            raise forms.ValidationError('ONNX validation dependency is missing on server. Install the onnx package.') from exc
        except Exception as exc:  # pragma: no cover - library specific parsing exceptions
            raise forms.ValidationError(f'Invalid ONNX file: {exc}') from exc

        return model_file


class AdminUserUpdateForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ('name', 'email', 'user_type', 'is_active')


class SystemConfigForm(forms.ModelForm):
    class Meta:
        model = SystemConfig
        fields = ('key', 'value')


class ExerciseAdminForm(forms.ModelForm):
    target_muscle_groups_text = forms.CharField(
        required=False,
        label='Target muscle groups',
        help_text='Comma-separated list, e.g. glutes, hamstrings, core',
    )
    required_pose_landmarks_text = forms.CharField(
        required=False,
        label='Required pose landmarks',
        help_text='Comma-separated list, e.g. LEFT_HIP, RIGHT_HIP, LEFT_KNEE',
    )
    motion_rules_json = forms.CharField(
        required=False,
        label='Motion rules JSON',
        widget=forms.Textarea(attrs={'rows': 16}),
        help_text='JSON that controls rep counting and form feedback in the exercise runtime.',
    )

    class Meta:
        model = Exercise
        fields = (
            'name',
            'description',
            'video_url',
            'image_url',
            'priority',
            'difficulty_level',
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields['target_muscle_groups_text'].initial = ', '.join(self.instance.target_muscle_groups or [])
            self.fields['required_pose_landmarks_text'].initial = ', '.join(self.instance.required_pose_landmarks or [])
            self.fields['motion_rules_json'].initial = json.dumps(self.instance.motion_rules or {}, indent=2)

    def clean_motion_rules_json(self):
        raw = (self.cleaned_data.get('motion_rules_json') or '').strip()
        if not raw:
            return {}
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise forms.ValidationError(f'Invalid JSON: {exc.msg}') from exc
        if not isinstance(parsed, dict):
            raise forms.ValidationError('Motion rules JSON must be an object.')
        return parsed

    def save(self, commit=True):
        instance = super().save(commit=False)
        muscles_raw = self.cleaned_data.get('target_muscle_groups_text', '')
        landmarks_raw = self.cleaned_data.get('required_pose_landmarks_text', '')
        motion_rules = self.cleaned_data.get('motion_rules_json', {})

        instance.target_muscle_groups = [m.strip() for m in muscles_raw.split(',') if m.strip()]
        instance.required_pose_landmarks = [l.strip() for l in landmarks_raw.split(',') if l.strip()]
        instance.motion_rules = motion_rules

        if commit:
            instance.save()
        return instance