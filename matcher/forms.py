from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User


class ResumeMatchForm(forms.Form):
    job_description = forms.FileField(
        label="Upload Job Description (.txt)",
        widget=forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': '.txt'}),
    )
    resume_zip = forms.FileField(
        label="Upload Resumes as ZIP Folder",
        widget=forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': '.zip'}),
    )

    def clean_job_description(self):
        uploaded = self.cleaned_data['job_description']
        name = (uploaded.name or '').lower()
        if not name.endswith('.txt'):
            raise forms.ValidationError('Job description must be a .txt file.')
        max_size = getattr(settings, 'MAX_JOB_DESCRIPTION_UPLOAD_SIZE', 2 * 1024 * 1024)
        if uploaded.size > max_size:
            raise forms.ValidationError(f'Job description file is too large (max {max_size // (1024 * 1024)} MB).')
        return uploaded

    def clean_resume_zip(self):
        uploaded = self.cleaned_data['resume_zip']
        name = (uploaded.name or '').lower()
        if not name.endswith('.zip'):
            raise forms.ValidationError('Resumes must be uploaded as a .zip file.')
        max_size = getattr(settings, 'MAX_RESUME_ZIP_UPLOAD_SIZE', 20 * 1024 * 1024)
        if uploaded.size > max_size:
            raise forms.ValidationError(f'ZIP file is too large (max {max_size // (1024 * 1024)} MB).')
        return uploaded


class RegisterForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'password1', 'password2')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            css = field.widget.attrs.get('class', '')
            field.widget.attrs['class'] = (css + ' form-control').strip()
            field.widget.attrs.setdefault('autocomplete', 'off')
        self.fields['username'].widget.attrs.setdefault('autofocus', True)

    def clean_username(self):
        username = (self.cleaned_data.get('username') or '').strip()
        if not username:
            raise forms.ValidationError('Username is required.')
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError('A user with that username already exists.')
        return username


class LoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            css = field.widget.attrs.get('class', '')
            field.widget.attrs['class'] = (css + ' form-control').strip()
        self.fields['username'].widget.attrs.setdefault('autofocus', True)
