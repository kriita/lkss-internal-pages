import factory
from django.contrib.auth.hashers import make_password

from members.models import Member, MembershipStatus, VoicePart


class MemberFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Member

    first_name = factory.Faker("first_name", locale="sv_SE")
    last_name = factory.Faker("last_name", locale="sv_SE")
    email = factory.Sequence(lambda n: f"medlem{n}@lkss.test")
    password = factory.LazyFunction(lambda: make_password("devpass123"))
    membership_status = MembershipStatus.ACTIVE
    voice_part = VoicePart.T1
