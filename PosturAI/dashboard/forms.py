import os
import json

from django import forms

from core.models import ClassifierModelVersion, Exercise, Report, User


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


class ClassifierClassesConfigForm(forms.Form):
    classifier_classes = forms.CharField(
        required=False,
        label='Classifier classes',
        widget=forms.Textarea(attrs={'rows': 4}),
        help_text='Comma-separated labels, e.g. Jumping Jack, Push Up, Squat',
    )

    def clean_classifier_classes(self):
        raw_value = self.cleaned_data.get('classifier_classes', '')
        items = [item.strip() for item in raw_value.split(',') if item.strip()]

        deduplicated = []
        for item in items:
            if item not in deduplicated:
                deduplicated.append(item)

        normalized = ['idle']
        for item in deduplicated:
            if item.lower() != 'idle':
                normalized.append(item)

        if len(normalized) == 1:
            raise forms.ValidationError('Add at least one exercise class.')

        return normalized

    def to_storage_value(self):
        return json.dumps(self.cleaned_data['classifier_classes'])


class CareFeedbackForm(forms.Form):
    message = forms.CharField(
        label='Feedback',
        max_length=1000,
        widget=forms.Textarea(
            attrs={
                'rows': 3,
                'placeholder': 'Write your feedback...'
            }
        ),
    )

    def clean_message(self):
        message = (self.cleaned_data.get('message') or '').strip()
        if not message:
            raise forms.ValidationError('Feedback message cannot be empty.')
        return message


class ExerciseAdminForm(forms.ModelForm):
    OPERATOR_CHOICES = (
        ('gt', 'Greater than (>)'),
        ('lt', 'Less than (<)'),
        ('gte', 'Greater than or equal (>=)'),
        ('lte', 'Less than or equal (<=)'),
    )
    PHASE_CHOICES = (
        ('up', 'Up'),
        ('down', 'Down'),
        ('in', 'In'),
        ('out', 'Out'),
    )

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
    use_rule_based_counting = forms.BooleanField(
        required=False,
        initial=False,
        label='Use angle-based counting rules',
    )
    rep_metric = forms.CharField(
        required=False,
        label='Rep metric name',
        help_text='Example: knee_bend, elbow_bend, arm_open',
    )
    enter_operator = forms.ChoiceField(
        required=False,
        label='Enter active phase when metric is',
        choices=OPERATOR_CHOICES,
    )
    enter_threshold = forms.FloatField(
        required=False,
        label='Enter active threshold',
    )
    return_operator = forms.ChoiceField(
        required=False,
        label='Return to rest when metric is',
        choices=OPERATOR_CHOICES,
    )
    return_threshold = forms.FloatField(
        required=False,
        label='Return to rest threshold',
    )
    active_phase = forms.ChoiceField(
        required=False,
        label='Active phase label',
        choices=PHASE_CHOICES,
        initial='down',
    )
    rest_phase = forms.ChoiceField(
        required=False,
        label='Rest phase label',
        choices=PHASE_CHOICES,
        initial='up',
    )
    cooldown_ms = forms.IntegerField(
        required=False,
        label='Rep cooldown (milliseconds)',
        min_value=100,
        initial=800,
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
            rep_counter = (self.instance.motion_rules or {}).get('rep_counter') or {}
            if rep_counter:
                self.fields['use_rule_based_counting'].initial = True
                self.fields['rep_metric'].initial = rep_counter.get('metric', '')
                self.fields['enter_operator'].initial = (rep_counter.get('enter_active') or {}).get('operator', 'gt')
                self.fields['enter_threshold'].initial = (rep_counter.get('enter_active') or {}).get('threshold')
                self.fields['return_operator'].initial = (rep_counter.get('return_rest') or {}).get('operator', 'lt')
                self.fields['return_threshold'].initial = (rep_counter.get('return_rest') or {}).get('threshold')
                self.fields['active_phase'].initial = rep_counter.get('active_phase', 'down')
                self.fields['rest_phase'].initial = rep_counter.get('rest_phase', 'up')
                self.fields['cooldown_ms'].initial = rep_counter.get('cooldown_ms', 800)

    def clean(self):
        cleaned_data = super().clean()

        if not cleaned_data.get('use_rule_based_counting'):
            return cleaned_data

        required_fields = (
            'rep_metric',
            'enter_operator',
            'enter_threshold',
            'return_operator',
            'return_threshold',
            'active_phase',
            'rest_phase',
        )

        missing = [field for field in required_fields if cleaned_data.get(field) in (None, '')]
        if missing:
            raise forms.ValidationError('Complete all rep counting rule fields, or disable rule-based counting.')

        return cleaned_data

    def _build_motion_rules(self):
        if not self.cleaned_data.get('use_rule_based_counting'):
            return {}

        return {
            'feedback': {
                'bad_rep_threshold': 0.4,
                'classifier_grace_ms': 3000,
            },
            'rep_counter': {
                'metric': self.cleaned_data['rep_metric'].strip(),
                'rest_phase': self.cleaned_data['rest_phase'],
                'active_phase': self.cleaned_data['active_phase'],
                'enter_active': {
                    'operator': self.cleaned_data['enter_operator'],
                    'threshold': self.cleaned_data['enter_threshold'],
                },
                'return_rest': {
                    'operator': self.cleaned_data['return_operator'],
                    'threshold': self.cleaned_data['return_threshold'],
                },
                'cooldown_ms': self.cleaned_data.get('cooldown_ms') or 800,
            },
        }

    def save(self, commit=True):
        instance = super().save(commit=False)
        muscles_raw = self.cleaned_data.get('target_muscle_groups_text', '')
        landmarks_raw = self.cleaned_data.get('required_pose_landmarks_text', '')
        motion_rules = self._build_motion_rules()

        instance.target_muscle_groups = [m.strip() for m in muscles_raw.split(',') if m.strip()]
        instance.required_pose_landmarks = [l.strip() for l in landmarks_raw.split(',') if l.strip()]
        instance.motion_rules = motion_rules

        if commit:
            instance.save()
        return instance