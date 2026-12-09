from allauth.account.adapter import DefaultAccountAdapter
from django.http import HttpRequest


class NoSignupAccountAdapter(DefaultAccountAdapter):
    """Disable self-registration; members are provisioned by admins or migrated."""

    def is_open_for_signup(self, request: HttpRequest) -> bool:
        return False
