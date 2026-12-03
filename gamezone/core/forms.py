import datetime

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone

from .models import Game, GamingStation, Review


User = get_user_model()


MAX_BOOKING_ADVANCE_DAYS = 60


class SignUpForm(UserCreationForm):
    email = forms.EmailField(
        required=False,
        widget=forms.EmailInput(
            attrs={
                "placeholder": "player@demonzone.gg (optional)",
                "autocomplete": "email",
            }
        ),
    )
    accept_terms = forms.BooleanField(
        required=True,
        label="I accept the Privacy Policy and Terms & Conditions (DPDP Act 2023 consent).",
        error_messages={
            "required": "You must accept the Privacy Policy and Terms & Conditions to create an account."
        },
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update(
            {"placeholder": "Choose your gamer tag", "autocomplete": "username"}
        )
        self.fields["password1"].widget.attrs.update(
            {"placeholder": "Create a strong password", "autocomplete": "new-password"}
        )
        self.fields["password2"].widget.attrs.update(
            {"placeholder": "Confirm password", "autocomplete": "new-password"}
        )


class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ["title", "score", "body"]
        widgets = {
            "title": forms.TextInput(
                attrs={"placeholder": "A quick headline for your review"}
            ),
            "score": forms.Select(
                choices=[
                    (5, "5 - Masterpiece"),
                    (4, "4 - Great"),
                    (3, "3 - Good"),
                    (2, "2 - Rough"),
                    (1, "1 - Skip"),
                ]
            ),
            "body": forms.Textarea(
                attrs={
                    "rows": 5,
                    "placeholder": "Tell other players what stood out, what hit hard, and what could be better.",
                }
            ),
        }

    def clean_title(self):
        title = self.cleaned_data["title"].strip()
        if len(title) < 3:
            raise forms.ValidationError("Headline must be at least 3 characters.")
        return title

    def clean_body(self):
        body = self.cleaned_data["body"].strip()
        if len(body) < 10:
            raise forms.ValidationError("Review must be at least 10 characters.")
        return body


class BookingForm(forms.Form):
    station = forms.ModelChoiceField(
        queryset=GamingStation.objects.filter(is_available=True),
        error_messages={"required": "Please select an available gaming station."},
    )
    game = forms.ModelChoiceField(
        queryset=Game.objects.all(),
        required=False,
    )
    booking_date = forms.DateField(
        input_formats=["%Y-%m-%d"],
        error_messages={"required": "Please pick a booking date."},
    )
    start_time = forms.TimeField(
        input_formats=["%H:%M", "%H:%M:%S"],
        error_messages={"required": "Please choose a start time."},
    )
    duration_hours = forms.IntegerField(min_value=1, max_value=12)

    def clean(self):
        cleaned = super().clean()
        booking_date = cleaned.get("booking_date")
        start_time = cleaned.get("start_time")
        if booking_date and start_time:
            now = timezone.localtime()
            max_date = now.date() + datetime.timedelta(days=MAX_BOOKING_ADVANCE_DAYS)
            if booking_date < now.date():
                self.add_error("booking_date", "Booking date cannot be in the past.")
            elif booking_date > max_date:
                self.add_error(
                    "booking_date",
                    f"Bookings can only be scheduled up to {MAX_BOOKING_ADVANCE_DAYS} days in advance.",
                )
            elif booking_date == now.date():
                slot_dt = timezone.make_aware(
                    datetime.datetime.combine(booking_date, start_time),
                    now.tzinfo,
                )
                if slot_dt < now - datetime.timedelta(minutes=5):
                    self.add_error(
                        "start_time",
                        "Start time cannot be in the past for today's bookings.",
                    )
        return cleaned


class CheckoutForm(forms.Form):
    table_or_station = forms.CharField(
        min_length=2,
        max_length=100,
        strip=True,
        error_messages={
            "required": "Please enter your station name or table number.",
            "min_length": "Please enter a valid station or table identifier.",
            "max_length": "Location name must be 100 characters or fewer.",
        },
    )


class DeleteAccountForm(forms.Form):
    password = forms.CharField(
        label="Confirm your password",
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
