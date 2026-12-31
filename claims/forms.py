import os
from django import forms
from django.core.files.uploadedfile import UploadedFile
from .models import Claim


class ClaimForm(forms.ModelForm):
    proof_image = forms.ImageField(required=False, label="Proof image (optional)")

    class Meta:
        model = Claim
        fields = ["message", "proof_image"]
        labels = {
            "message": "Proof of ownership",
        }
        widgets = {
            "message": forms.Textarea(
                attrs={
                    "rows": 4,
                    "style": "resize:none;",
                    "placeholder": "Describe unique marks, contents, serial number, or where/when you lost it...",
                }
            )
        }

    def clean_message(self):
        message = (self.cleaned_data.get("message") or "").strip()
        if len(message) < 10:
            raise forms.ValidationError(
                "Please provide a short proof description (at least 10 characters)."
            )
        return message

    def clean_proof_image(self):
        image = self.cleaned_data.get("proof_image")
        if not image:
            return image

        if isinstance(image, UploadedFile):
            valid_extensions = ["jpg", "jpeg", "png"]
            ext = os.path.splitext(image.name)[1].lstrip(".").lower()

            if ext not in valid_extensions:
                raise forms.ValidationError(
                    f"invalid file uploaded | allowed extensions => {', '.join(valid_extensions)}"
                )

            if image.size > 5 * 1024 * 1024:
                raise forms.ValidationError("image size must be 5MB or smaller")

        return image
