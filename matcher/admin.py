from django.contrib import admin

from .models import ResumeResult, ScreeningRun


class ResumeResultInline(admin.TabularInline):
    model = ResumeResult
    extra = 0
    can_delete = False
    fields = ('rank', 'resume_name', 'score', 'match_label', 'experience_match', 'degree_match', 'location_match')
    readonly_fields = fields
    show_change_link = True


@admin.register(ScreeningRun)
class ScreeningRunAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'owner', 'job_description_name', 'status', 'total_candidates', 'average_score', 'good_match_count', 'bad_match_count')
    list_filter = ('status', 'created_at')
    search_fields = ('job_description_name', 'resume_zip_name', 'owner__username')
    readonly_fields = ('id', 'created_at', 'owner', 'job_description_name', 'resume_zip_name', 'status', 'total_candidates', 'average_score', 'good_match_count', 'bad_match_count')
    exclude = ('report_text',)
    inlines = [ResumeResultInline]
    ordering = ('-created_at',)


@admin.register(ResumeResult)
class ResumeResultAdmin(admin.ModelAdmin):
    list_display = ('screening_run', 'rank', 'resume_name', 'score', 'match_label')
    list_filter = ('match_label', 'degree_match', 'experience_match', 'location_match')
    search_fields = ('resume_name', 'screening_run__job_description_name', 'screening_run__owner__username')
    readonly_fields = ('screening_run', 'rank', 'resume_name', 'score', 'match_label', 'resume_experience_years', 'required_experience_years', 'degree_match', 'experience_match', 'location_match', 'matched_skills', 'missing_skills')
