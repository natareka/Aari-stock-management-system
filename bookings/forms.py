import os
from django import forms
from django.conf import settings
from PIL import Image

from bookings.models import CustomBlouseBooking


class CustomBlouseBookingForm(forms.ModelForm):
    class Meta:
        model = CustomBlouseBooking
        fields = [
            "design_template",
            "request_mode",
            "reference_image",
            "fabric",
            "sleeve_pattern",
            "color_preference",
            "bust_in",
            "waist_in",
            "shoulder_in",
            "blouse_length_in",
            "sleeve_length_in",
            "armhole_in",
            "front_neck_depth_in",
            "back_neck_depth_in",
            "occasion_date",
            "custom_notes",
        ]
        widgets = {
            "occasion_date": forms.DateInput(attrs={"type": "date"}),
            "custom_notes": forms.Textarea(
                attrs={"rows": 3, "placeholder": "Mention bridal motifs, initials, tassel details, or lining requests..."}
            ),
        }

    def clean_reference_image(self):
        img = self.cleaned_data.get("reference_image")
        if not img:
            return img
        ext = os.path.splitext(img.name)[1].lower()
        if ext not in settings.ALLOWED_IMAGE_EXTENSIONS:
            raise forms.ValidationError("Allowed image types: JPG, JPEG, PNG, WEBP.")
        if img.size > settings.MAX_UPLOAD_IMAGE_BYTES:
            raise forms.ValidationError("Reference image must be under 5 MB.")
        try:
            pil_img = Image.open(img)
            pil_img.verify()
            img.seek(0)
        except Exception:
            raise forms.ValidationError("Uploaded file is not a valid image.")
        return img
