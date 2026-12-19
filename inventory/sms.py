"""Sparrow SMS. Sends one text to a Nepali mobile number."""
import json
import re
from urllib import error, parse, request

from django.conf import settings

MOBILE = re.compile(r"^9[678]\d{8}$")  # Nepali mobile numbers start 96, 97 or 98


class SmsError(Exception):
    pass


def configured():
    return bool(settings.SPARROW_TOKEN and settings.SPARROW_FROM)


def valid_mobile(number):
    return bool(MOBILE.match(number or ""))


def send_sms(number, text):
    """Raise SmsError unless Sparrow accepts the message."""
    if not valid_mobile(number):
        raise SmsError("The shop phone number is not a Nepali mobile number.")
    data = parse.urlencode({"token": settings.SPARROW_TOKEN, "from": settings.SPARROW_FROM,
                            "to": number, "text": text}).encode()
    try:
        with request.urlopen(request.Request(settings.SPARROW_URL, data=data), timeout=15) as response:
            reply = json.load(response)
    except error.HTTPError as problem:
        try:
            detail = json.load(problem).get("response", "")
        except ValueError:
            detail = ""
        raise SmsError(f"Sparrow refused the message ({problem.code}). {detail}".strip())
    except (OSError, ValueError):
        raise SmsError("Sparrow could not be reached.")
    if reply.get("response_code") != 200:
        raise SmsError(f"Sparrow refused the message. {reply.get('response', '')}".strip())