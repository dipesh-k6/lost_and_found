from django.contrib import admin
from .models import Claim, ItemBlock, ItemReturn


@admin.register(Claim)
class ClaimAdmin(admin.ModelAdmin):
    list_display = ["item", "claimant", "status", "created_at"]
    list_filter = ["status", "created_at"]
    search_fields = ["item__title", "claimant__username", "message"]


@admin.register(ItemReturn)
class ItemReturnAdmin(admin.ModelAdmin):
    list_display = ["claim", "finder_confirmed", "owner_confirmed", "status", "returned_at"]
    list_filter = ["status"]


@admin.register(ItemBlock)
class ItemBlockAdmin(admin.ModelAdmin):
    list_display = ["item", "user", "blocked_by", "created_at"]
    search_fields = ["item__title", "user__username"]
