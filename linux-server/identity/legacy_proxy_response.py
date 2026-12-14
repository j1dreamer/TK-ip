"""Parser for the legacy provider loginproxy's semicolon response.

This only decodes the response shape. It does not validate provider sessions,
change account credentials, or authorize a game login.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class LegacyProxyResponse:
    status: str
    account: str | None = field(default=None, repr=False)
    password: str | None = field(default=None, repr=False)
    extra_info: dict[str, str] | None = field(default=None, repr=False)

    @property
    def successful(self) -> bool:
        return self.status == "0" and self.account is not None and self.password is not None


def parse_legacy_proxy_response(body: str) -> LegacyProxyResponse:
    """Decode ``error=<status>;<account>;<password>;<key=value>...``.

    The IPA searches for ``error=`` and checks the next byte for ``0`` before
    splitting on semicolons. The archived PHP handler emits the marker first,
    so this parser requires it at offset zero and requires an exact zero code.
    Nonzero codes are returned without interpreting trailing fields.
    """
    if not isinstance(body, str):
        raise TypeError("legacy proxy response must be text")
    if not body.startswith("error="):
        raise ValueError("missing legacy proxy error marker")

    fields = body.split(";")
    if len(fields) < 2 or not fields[0].startswith("error="):
        raise ValueError("malformed legacy proxy response")
    status = fields[0][len("error="):]
    if not status or "=" in status:
        raise ValueError("malformed legacy proxy status")
    if status.startswith('0') and status != '0':
        raise ValueError('ambiguous legacy proxy status')
    if status != "0":
        return LegacyProxyResponse(status=status)
    if len(fields) < 4:
        raise ValueError("successful legacy proxy response is missing fields")

    account, password = fields[1], fields[2]
    extra_info: dict[str, str] = {}
    for item in fields[3:]:
        if not item:
            continue
        if "=" not in item:
            raise ValueError("malformed legacy proxy extra_info entry")
        key, value = item.split("=", 1)
        if not key:
            raise ValueError("legacy proxy extra_info key is empty")
        # The IPA inserts a key only when it is not already present.
        extra_info.setdefault(key, value)

    return LegacyProxyResponse(status=status, account=account,
                               password=password, extra_info=extra_info)
