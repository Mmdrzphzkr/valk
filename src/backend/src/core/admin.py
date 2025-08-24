from django.conf import settings
from django.contrib import admin
from core.models import (PamType, 
                         DataSource,
                         Settings,
                         Language,
                        )
import logging

logger = logging.getLogger(__name__)

@admin.register(PamType)
class PamTypeAdmin(admin.ModelAdmin):
    list_display = ['id', 'slug', 'active', 'has_sitemap_added_questions', 'domain_knowledge', 'custom', 'maintainers_list', 'date_created', 'date_updated']
    search_fields = ['id', 'slug', 'domain_knowledge', 'date_created', 'date_updated', 'maintainers__email']
    list_filter = ('active', 'custom', 'has_sitemap_added_questions')
    ordering = ('-id',)
    readonly_fields = ('id', 'slug', 'milvus_collection_name')
    filter_horizontal = ('maintainers',)

    def maintainers_list(self, obj):
        maintainers = obj.maintainers.all()[:3]  # Limit to first 3
        maintainer_list = ", ".join([user.email for user in maintainers])
        if obj.maintainers.count() > 3:
            maintainer_list += f" (+{obj.maintainers.count() - 3} more)"
        return maintainer_list
    maintainers_list.short_description = 'Maintainers'

@admin.register(DataSource)
class DataSourceAdmin(admin.ModelAdmin):
    list_display = ['id', 'title', 'url', 'pam_type', 'type', 'status', 'in_milvus', 'private', 'reindex_count', 'initial_summarizations_created', 'final_summarization_created', 'date_created', 'date_updated']
    list_filter = ('type', 'status', 'in_milvus', 'content_rewritten', 'initial_summarizations_created', 'final_summarization_created', 'pam_type__slug', 'reindex_count', 'private')
    search_fields = ['id', 'title', 'pam_type__slug', 'type', 'url']
    ordering = ('-id',)
    actions = ['write_to_milvus', 'delete_from_milvus', 'change_status_to_not_processed', 'reset_initial_summarizations_created', 'reset_final_summarization_created']

    def write_to_milvus(self, request, queryset):
        for obj in queryset:
            if obj.status == DataSource.Status.NOT_PROCESSED:
                try:
                    obj.write_to_milvus()
                except Exception as e:
                    logger.error(f"Error while writing to milvus: {e}", exc_info=True)

    write_to_milvus.short_description = "Write to Milvus"

    def delete_from_milvus(self, request, queryset):
        for obj in queryset:
            if obj.in_milvus:
                obj.delete_from_milvus()

    delete_from_milvus.short_description = "Delete from Milvus"

    def change_status_to_not_processed(self, request, queryset):
        queryset.update(status=DataSource.Status.NOT_PROCESSED)
    change_status_to_not_processed.short_description = "Change status to not processed"

    def reset_initial_summarizations_created(self, request, queryset):
        queryset.update(initial_summarizations_created=False)
    reset_initial_summarizations_created.short_description = "Reset initial summarizations created"
    
    def reset_final_summarization_created(self, request, queryset):
        queryset.update(final_summarization_created=False)
    reset_final_summarization_created.short_description = "Reset final summarization created"

@admin.register(Settings)
class SettingsAdmin(admin.ModelAdmin):
    list_display = ['id', 'rerank_threshold', 'rerank_threshold_llm_eval', 'trust_score_threshold', 'widget_answer_max_length']
    ordering = ('-id',)


@admin.register(Language)
class LanguageAdmin(admin.ModelAdmin):
    list_display = ['name', 'code', 'iso_code']
    ordering = ['name']