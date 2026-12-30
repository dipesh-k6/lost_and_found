from django.shortcuts import get_object_or_404, render, redirect
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views import View
from .forms import ItemForm, ItemImageForm
from .models import Item, ItemImage


class FoundItemView(LoginRequiredMixin, View):
    """logic to handle submitted found item"""

    def get(self, request):
        formitem = ItemForm()
        formimage = ItemImageForm(require_image=True)
        return render(
            request,
            "core/dashboard.html",
            {"submit_found_form": formitem, "image_form": formimage},
        )

    def post(self, request):
        formitem = ItemForm(request.POST)
        formimage = ItemImageForm(request.POST, request.FILES, require_image=True)

        if formitem.is_valid() and formimage.is_valid():
            item_data = formitem.save(commit=False)
            item_data.user = request.user
            item_data.type = "found"

            image_data = formimage.save(commit=False)
            image_data.item = item_data

            item_data.save()
            image_data.save()
            return redirect("dashboard_page")
        return render(
            request,
            "core/dashboard.html",
            {"submit_found_form": formitem, "image_form": formimage},
        )


class LostItemView(LoginRequiredMixin, View):
    """logic to handle reported lost item"""

    def get(self, request):
        formitem = ItemForm()
        formimage = ItemImageForm()
        return render(
            request,
            "core/dashboard.html",
            {"report_lost_form": formitem, "image_form": formimage},
        )

    def post(self, request):
        formitem = ItemForm(request.POST)
        formimage = ItemImageForm(request.POST, request.FILES)

        if formitem.is_valid() and formimage.is_valid():
            item_data = formitem.save(commit=False)
            item_data.user = request.user
            item_data.type = "lost"
            item_data.save()

            if formimage.cleaned_data.get("image"):
                image_data = formimage.save(commit=False)
                image_data.item = item_data
                image_data.save()

            return redirect("dashboard_page")
        return render(
            request,
            "core/dashboard.html",
            {"report_lost_form": formitem, "image_form": formimage},
        )


class EditItem(LoginRequiredMixin, View):
    """logic to handle editing items and images"""

    def get(self, request, item_id):
        item = get_object_or_404(Item, id=item_id, user=request.user)
        item_image = ItemImage.objects.filter(item=item).first()

        formitem = ItemForm(instance=item)
        formimage = ItemImageForm(
            instance=item_image,
            require_image=(item.type == "found"),
        )

        return render(
            request,
            "core/dashboard.html",
            {"edit_item_form": formitem, "image_form": formimage, "item": item},
        )

    def post(self, request, item_id):
        item = get_object_or_404(Item, id=item_id, user=request.user)
        existing_image = ItemImage.objects.filter(item=item).first()

        formitem = ItemForm(request.POST, instance=item)
        formimage = ItemImageForm(
            request.POST,
            request.FILES,
            instance=existing_image,
            require_image=(item.type == "found"),
        )

        if formitem.is_valid() and formimage.is_valid():
            item_data = formitem.save()

            if "image" in formimage.changed_data:
                if formimage.cleaned_data.get("image"):
                    image_data = formimage.save(commit=False)
                    image_data.item = item_data
                    image_data.save()
                elif existing_image:
                    existing_image.delete()

            return redirect("dashboard_page")

        return render(
            request,
            "core/dashboard.html",
            {"edit_item_form": formitem, "image_form": formimage, "item": item},
        )


class DeleteItem(LoginRequiredMixin, View):
    """logic to handle deleting items"""

    def post(self, request, item_id):
        item = get_object_or_404(Item, id=item_id, user=request.user)
        item.delete()
        return redirect("dashboard_page")
