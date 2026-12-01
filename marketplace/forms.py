from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Course, Listing, Message


User = get_user_model()


class CourseForm(forms.ModelForm):
    class Meta:
        model = Course
        fields = ("course_code", "course_name", "subject")

    def clean_course_code(self):
        return self.cleaned_data["course_code"].strip().upper()


class ListingForm(forms.ModelForm):
    def __init__(self, *args, seller, **kwargs):
        self.seller = seller
        super().__init__(*args, **kwargs)
        if self.instance._state.adding:
            self.instance.seller = seller
        self.fields["course"].queryset = Course.objects.all()

    class Meta:
        model = Listing
        fields = ("course", "title", "edition", "condition", "price", "photo_url")
        widgets = {
            "title": forms.TextInput(attrs={"autocomplete": "off"}),
            "edition": forms.TextInput(attrs={"autocomplete": "off"}),
            "price": forms.NumberInput(attrs={"min": "0.01", "step": "0.01"}),
            "photo_url": forms.URLInput(attrs={"autocomplete": "url"}),
        }

    def clean_price(self):
        price = self.cleaned_data["price"]
        if price <= 0:
            raise ValidationError("Price must be greater than zero.")
        return price

    def save(self, commit=True):
        listing = super().save(commit=False)
        listing.seller = self.seller
        if commit:
            with transaction.atomic():
                self.seller = User.objects.select_for_update().get(pk=self.seller.pk)
                listing.seller = self.seller
                listing.full_clean()
                listing.save()
        return listing


class MessageForm(forms.ModelForm):
    message_text = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 4}),
    )

    def __init__(self, *args, conversation, sender, recipient, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.conversation = conversation
        self.instance.listing = conversation.listing
        self.instance.sender = sender
        self.instance.recipient = recipient

    class Meta:
        model = Message
        fields = ("message_text",)

    def clean_message_text(self):
        message_text = self.cleaned_data["message_text"].strip()
        if not message_text:
            raise ValidationError("Message text cannot contain only spaces.")
        return message_text


class ListingStatusForm(forms.Form):
    status = forms.ChoiceField(choices=(
        (Listing.Status.AVAILABLE, Listing.Status.AVAILABLE.label),
        (Listing.Status.RESERVED, Listing.Status.RESERVED.label),
        (Listing.Status.SOLD, Listing.Status.SOLD.label),
    ))

    def __init__(self, *args, listing, **kwargs):
        self.listing = listing
        super().__init__(*args, **kwargs)
        self.initial.setdefault("status", listing.status)

    def clean_status(self):
        new_status = self.cleaned_data["status"]
        allowed_transitions = {
            Listing.Status.AVAILABLE: {
                Listing.Status.AVAILABLE,
                Listing.Status.RESERVED,
                Listing.Status.SOLD,
            },
            Listing.Status.RESERVED: {
                Listing.Status.AVAILABLE,
                Listing.Status.RESERVED,
                Listing.Status.SOLD,
            },
            Listing.Status.SOLD: {Listing.Status.SOLD},
            Listing.Status.REMOVED: {Listing.Status.REMOVED},
        }
        if new_status not in allowed_transitions[self.listing.status]:
            raise ValidationError("Sold or removed listings cannot return to an active status.")
        return new_status


class ListingFilterForm(forms.Form):
    course = forms.ModelChoiceField(queryset=Course.objects.all(), required=False)
    subject = forms.CharField(max_length=100, required=False)
    edition = forms.CharField(max_length=50, required=False)
    condition = forms.ChoiceField(
        choices=(("", "Any condition"),) + tuple(Listing.Condition.choices),
        required=False,
    )
    min_price = forms.DecimalField(min_value=0, max_digits=10, decimal_places=2, required=False)
    max_price = forms.DecimalField(min_value=0, max_digits=10, decimal_places=2, required=False)

    def clean(self):
        cleaned_data = super().clean()
        minimum = cleaned_data.get("min_price")
        maximum = cleaned_data.get("max_price")
        if minimum is not None and maximum is not None and minimum > maximum:
            raise ValidationError("Minimum price cannot be greater than maximum price.")
        return cleaned_data


class ActivitySummaryForm(forms.Form):
    group_by = forms.ChoiceField(
        choices=(("course", "Course"), ("subject", "Subject")),
        initial="course",
    )
