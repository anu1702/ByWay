from django.contrib.auth.models import User
from django.core import signing

SALT = "byway-mobile"
MAX_AGE = 60 * 60 * 24 * 30


def issue_token(user):
    return signing.dumps({"uid": user.pk}, salt=SALT)


def user_from_bearer(request):
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return None
    token = header[7:].strip()
    if not token:
        return None
    try:
        data = signing.loads(token, salt=SALT, max_age=MAX_AGE)
    except signing.BadSignature:
        return None
    except signing.SignatureExpired:
        return None
    user_id = data.get("uid") if isinstance(data, dict) else None
    if not isinstance(user_id, int):
        return None
    return User.objects.filter(pk=user_id).first()
