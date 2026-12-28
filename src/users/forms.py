import logging

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.forms import PasswordChangeForm as OrigPasswordChangeForm
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.utils.translation import gettext_lazy as _

from .choices import COUNTRY_CHOICES

log = logging.getLogger(__name__)

User = get_user_model()

USERNAME_MAX_LENGTH = 20


def _other_users(user):
    users = User.objects.all()
    if user is not None and user.pk is not None:
        users = users.exclude(pk=user.pk)
    return users


def clean_username_for(username, user=None):
    """Rules every form that sets a username must apply.

    "@" is reserved so that login can tell usernames and e-mails apart.
    """
    if not username:
        return username
    if "@" in username:
        raise forms.ValidationError(_("Username cannot contain @"))
    if _other_users(user).filter(username__iexact=username).exists():
        raise forms.ValidationError(_("Username already in use"))
    return username


def clean_email_for(email, user=None):
    if email and _other_users(user).filter(email__iexact=email).exists():
        raise forms.ValidationError(_("E-mail taken"))
    return email


def username_field():
    return forms.CharField(
        max_length=USERNAME_MAX_LENGTH,
        validators=[UnicodeUsernameValidator()],
        help_text=_("Your username"),
    )


class SignupForm(UserCreationForm):
    """
    Form to register a new user
    """

    email = forms.EmailField(
        max_length=254,
        help_text=_("Your e-mail address"),
    )

    username = username_field()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["email"].widget.attrs["placeholder"] = _("email")
        self.fields["username"].widget.attrs["placeholder"] = _("chosen username")
        self.fields["password1"].widget.attrs["placeholder"] = _("password")
        self.fields["password2"].widget.attrs["placeholder"] = _("confirm password")

    class Meta:
        model = User
        fields = ["email", "username", "password1", "password2"]

    def clean_username(self):
        return clean_username_for(self.cleaned_data.get("username"))

    def clean_email(self):
        return clean_email_for(self.cleaned_data.get("email"))


class PasswordChangeForm(OrigPasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["old_password"].widget.attrs["placeholder"] = _("Old Password")
        self.fields["new_password1"].widget.attrs["placeholder"] = _("New Password")
        self.fields["new_password2"].widget.attrs["placeholder"] = _(
            "New Password Again"
        )


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["username", "email", "bio", "country", "personal_site"]

    field_order = ["email", "username", "personal_site", "country", "bio"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial["username"] = self.instance.user.username
        self.initial["email"] = self.instance.user.email
        self.initial["bio"] = self.instance.bio
        self.initial["country"] = self.instance.country
        self.initial["personal_site"] = self.instance.personal_site
        self.fields["email"].widget.attrs["placeholder"] = _("E-mail")
        self.fields["username"].widget.attrs["placeholder"] = _("Username")
        self.fields["bio"].widget.attrs["placeholder"] = _("Personal Bio / Description")
        self.fields["personal_site"].widget.attrs["placeholder"] = _("Personal Website")

    email = forms.EmailField(
        max_length=254,
        help_text=_("Your e-mail address"),
    )
    username = username_field()
    country = forms.ChoiceField(choices=COUNTRY_CHOICES, required=False)
    bio = forms.CharField(
        max_length=500,
        required=False,
        widget=forms.Textarea,
        help_text=_("Personal Bio / Description"),
    )
    personal_site = forms.URLField(
        required=False,
        help_text=_("Personal Website"),
        assume_scheme=True,
    )

    def clean_username(self):
        return clean_username_for(self.cleaned_data.get("username"), self.instance.user)

    def clean_email(self):
        return clean_email_for(self.cleaned_data.get("email"), self.instance.user)


class LoginForm(AuthenticationForm):
    # The same message for unknown accounts and wrong passwords, so the form
    # does not reveal which accounts exist.
    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": _("Incorrect username/email or password."),
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs["placeholder"] = _("username / email")
        self.fields["password"].widget.attrs["placeholder"] = _("password")
