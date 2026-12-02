from django.contrib import admin

from .models import Tool


@admin.register(Tool)
class ToolAdmin(admin.ModelAdmin):
    list_display = ('order', 'name', 'slug', 'status')
    list_display_links = ('name',)
    list_editable = ('order', 'status')
    list_filter = ('status',)
    search_fields = ('name', 'slug', 'description')
    prepopulated_fields = {'slug': ('name',)}
