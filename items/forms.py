import os
from django import forms
from django.core.files.uploadedfile import UploadedFile
from django.utils import timezone
from .models import Item, Category, CategorySuggestion, ItemImage

class ItemForm(forms.ModelForm):
    class Meta:
        model = Item
        exclude = ["user", "status", "type"]

        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}),
            "description": forms.Textarea(attrs={"style": "resize:None;", "rows":4})
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["date"].widget.attrs["max"] = timezone.localdate().isoformat()

# form validation for items
    def clean_title(self):
        title = (self.cleaned_data.get("title") or "").strip()

        if len(title) < 2:
            raise forms.ValidationError("invalid title")
        return title.title()

    def clean_description(self):
        description = (self.cleaned_data.get("description") or "").strip()

        if len(description) < 5:
            raise forms.ValidationError("description must be longer")

        return description

    def clean_district(self):
        district = (self.cleaned_data.get("district") or "").strip()

        if len(district) < 3:
            raise forms.ValidationError("district name must be longer")

        return district.title()

    def clean_city(self):
        city = (self.cleaned_data.get("city") or "").strip()

        if len(city) < 3:
            raise forms.ValidationError("city name must be longer")

        return city.title()

    def clean_specific_location(self):
        specific_location = (self.cleaned_data.get("specific_location") or "").strip()

        if specific_location and len(specific_location) < 5:
            raise forms.ValidationError("specific location name must be longer")

        return specific_location

    def clean_date(self):
        date = self.cleaned_data.get("date")

        if date and date > timezone.localdate():
            raise forms.ValidationError("date cannot be in the future")

        return date


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = "__all__"

# form validation for category
    def clean_name(self):
        name = (self.cleaned_data.get("name") or "").strip()

        if len(name) < 2:
            raise forms.ValidationError("category name must be longer")

        return name.title()


class CategorySuggestionForm(forms.ModelForm):
    class Meta:
        model = CategorySuggestion
        fields = ["name", "reason"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "e.g., Musical Instruments"}),
            "reason": forms.Textarea(
                attrs={
                    "rows": 3,
                    "style": "resize:none;",
                    "placeholder": "Optional note explaining why this category is helpful...",
                }
            ),
        }

    def clean_name(self):
        name = (self.cleaned_data.get("name") or "").strip().title()
        if len(name) < 2:
            raise forms.ValidationError("Category name must be at least 2 characters.")
        if Category.objects.filter(name__iexact=name).exists():
            raise forms.ValidationError(f'The category "{name}" already exists.')
        if CategorySuggestion.objects.filter(name__iexact=name, status="pending").exists():
            raise forms.ValidationError(f'"{name}" is already pending admin review.')
        return name

    def clean_reason(self):
        return (self.cleaned_data.get("reason") or "").strip()

class ItemImageForm(forms.ModelForm):
    image = forms.ImageField(required=False)

    class Meta:
        model = ItemImage
        fields = ["image"]

    def __init__(self, *args, require_image=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_image = require_image

# form validation for image
    def clean_image(self):
        image = self.cleaned_data.get("image")

        if not image:
            if self.require_image:
                raise forms.ValidationError("please include an image")
            return image

        if isinstance(image, UploadedFile):
            valid_extensions = ["jpg", "jpeg", "png"]
            ext = os.path.splitext(image.name)[1].lstrip(".").lower()

            if ext not in valid_extensions:
                raise forms.ValidationError(f"invalid file uploaded | allowed extensions => {', '.join(valid_extensions)}")

            if image.size > 5*1024*1024:
                raise forms.ValidationError("image size must be 5MB or smaller")

        return image
