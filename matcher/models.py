import uuid
from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class ScreeningRun(models.Model):
    class Status(models.TextChoices):
        COMPLETED = 'completed', 'Completed'
        FAILED = 'failed', 'Failed'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='screening_runs',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    job_description_name = models.CharField(max_length=255)
    resume_zip_name = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.COMPLETED)
    total_candidates = models.PositiveIntegerField(default=0)
    average_score = models.DecimalField(
        max_digits=5,
        decimal_places=4,
        default=Decimal('0.0000'),
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('1'))],
    )
    good_match_count = models.PositiveIntegerField(default=0)
    bad_match_count = models.PositiveIntegerField(default=0)
    report_text = models.TextField(blank=True, default='')

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['owner', '-created_at']),
        ]

    def __str__(self):
        return f"{self.job_description_name} ({self.created_at:%Y-%m-%d %H:%M})"


class ResumeResult(models.Model):
    screening_run = models.ForeignKey(
        ScreeningRun,
        on_delete=models.CASCADE,
        related_name='results',
    )
    resume_name = models.CharField(max_length=255)
    score = models.DecimalField(
        max_digits=5,
        decimal_places=4,
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('1'))],
    )
    match_label = models.CharField(max_length=50)
    resume_experience_years = models.PositiveIntegerField(default=0)
    required_experience_years = models.PositiveIntegerField(default=0)
    degree_match = models.BooleanField(default=False)
    experience_match = models.BooleanField(default=False)
    location_match = models.BooleanField(default=False)
    matched_skills = models.JSONField(default=list, blank=True)
    missing_skills = models.JSONField(default=list, blank=True)
    rank = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['rank', '-score']
        indexes = [
            models.Index(fields=['screening_run', 'rank']),
        ]

    def __str__(self):
        return f"{self.resume_name} ({self.score})"
