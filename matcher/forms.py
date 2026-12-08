from django import forms
from django.conf import settings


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
