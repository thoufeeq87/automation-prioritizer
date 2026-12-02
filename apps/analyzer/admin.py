from django.contrib import admin

from .models import Analysis, TaskResult


class TaskResultInline(admin.TabularInline):
    model = TaskResult
    extra = 0
    fields = ('rank', 'name', 'hours_per_week', 'automation_score', 'hours_saved_per_week')
    show_change_link = True


@admin.register(Analysis)
class AnalysisAdmin(admin.ModelAdmin):
    list_display = ('business_type', 'user', 'status', 'total_hours_saved', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('business_type', 'user__username', 'user__email')
    readonly_fields = ('created_at',)
    date_hierarchy = 'created_at'
    inlines = [TaskResultInline]


@admin.register(TaskResult)
class TaskResultAdmin(admin.ModelAdmin):
    list_display = ('name', 'analysis', 'rank', 'automation_score', 'hours_per_week', 'hours_saved_per_week')
    list_filter = ('analysis__status',)
    search_fields = ('name', 'analysis__business_type')
    list_select_related = ('analysis',)
