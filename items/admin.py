from django.contrib import admin, messages
from django.db import transaction
from . import models

@admin.register(models.Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ["title", "category", "type", "status", "date"]
    list_editable = ["category"]
    search_fields = ["title", "description", "specific_location", "district", "city"]
    list_filter = ["created_at", "city", "category"]
    list_per_page = 10

@admin.register(models.Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["name"]
    list_per_page = 15


@admin.register(models.CategorySuggestion)
class CategorySuggestionAdmin(admin.ModelAdmin):
    list_display = ["name", "suggested_by", "status", "reviewed_by", "created_at"]
    list_filter = ["status", "created_at"]
    search_fields = ["name", "reason", "suggested_by__username"]
    readonly_fields = ["suggested_by", "reviewed_by", "created_at", "updated_at"]
    actions = ["approve_suggestions", "reject_suggestions"]

    @admin.action(description="Approve selected suggestions and create categories")
    def approve_suggestions(self, request, queryset):
        approved_count = 0
        with transaction.atomic():
            for suggestion in queryset.filter(status="pending"):
                existing = models.Category.objects.filter(
                    name__iexact=suggestion.name
                ).first()
                if not existing:
                    models.Category.objects.create(name=suggestion.name.title())
                suggestion.status = "approved"
                suggestion.reviewed_by = request.user
                suggestion.save(update_fields=["status", "reviewed_by", "updated_at"])
                approved_count += 1
        self.message_user(
            request,
            f"Approved {approved_count} category suggestion(s).",
            level=messages.SUCCESS,
        )

    @admin.action(description="Reject selected suggestions")
    def reject_suggestions(self, request, queryset):
        rejected_count = queryset.filter(status="pending").update(
            status="rejected", reviewed_by=request.user
        )
        self.message_user(
            request,
            f"Rejected {rejected_count} category suggestion(s).",
            level=messages.INFO,
        )


admin.site.register(models.ItemImage)
