from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class EmailOrUsernameModelBackend(ModelBackend):
    """Authenticate with a username or an e-mail, case-insensitively.

    Usernames cannot contain "@", so the identifier is looked up as an e-mail
    when it has one and as a username otherwise.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        user_model = get_user_model()
        if username is None:
            username = kwargs.get(user_model.USERNAME_FIELD)
        if username is None or password is None:
            return None

        lookup = "email__iexact" if "@" in username else "username__iexact"

        candidates = user_model._default_manager.filter(**{lookup: username})
        found = False
        for user in candidates.order_by("pk"):
            found = True
            if user.check_password(password) and self.user_can_authenticate(user):
                return user

        if not found:
            # Hash anyway so response time does not reveal whether the account exists.
            user_model().set_password(password)
        return None
