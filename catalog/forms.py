from django import forms
from catalog.models import NewsletterSubscriber, ProductReview


class ReviewForm(forms.ModelForm):
    class Meta:
        model = ProductReview
        fields = ["rating", "title", "comment"]
        widgets = {
            "rating": forms.Select(choices=[(i, f"{i} Star{'s' if i > 1 else ''}") for i in range(5, 0, -1)]),
            "title": forms.TextInput(attrs={"placeholder": "Summarize your experience"}),
            "comment": forms.Textarea(attrs={"rows": 3, "placeholder": "Share fabric quality, embroidery finish, and fit..."}),
        }


class NewsletterForm(forms.ModelForm):
    class Meta:
        model = NewsletterSubscriber
        fields = ["email", "consented"]
        widgets = {
            "email": forms.EmailInput(attrs={"placeholder": "Enter your email for exclusive offers"}),
        }
