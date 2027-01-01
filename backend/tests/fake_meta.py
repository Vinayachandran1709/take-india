"""A small Meta for tests. Nothing here opens a connection."""

import json
from functools import partial
from types import SimpleNamespace
from urllib.parse import parse_qsl

import httpx
from cryptography.fernet import Fernet
from pydantic import SecretStr

from app.core.config import get_settings
from app.services import meta_api

SECRETS = {
    "instagram_app_secret": "instagram-app-secret",
    "instagram_meta_app_secret": "instagram-meta-app-secret",
    "whatsapp_app_secret": "whatsapp-app-secret",
    "instagram_webhook_verify_token": "verify-me",
}
LONG = "long-token-"


def error(code, subcode=None, status=400):
    return httpx.Response(status, json={"error": {
        "message": "private words from Meta", "code": code, "error_subcode": subcode,
    }})


class FakeMeta:
    """Holds accounts and records every call. `answers` replaces an answer by path ending."""

    def __init__(self):
        self.calls, self.answers, self.accounts = [], {}, {}
        self.media, self.comments, self.permissions = {}, {}, None
        self.count = 0
        # Token (the same word as the login code) to the WhatsApp account of one owner.
        self.numbers, self.templates, self.first_state = {}, {}, "APPROVED"
        self.health = "AVAILABLE"

    def number(self, name, account, phone, display, on_app=True):
        self.numbers[name] = {"account": account, "phone": phone, "row": {
            "id": phone, "display_phone_number": display, "is_on_biz_app": on_app}}

    def install(self, monkeypatch):
        client = partial(httpx.AsyncClient, transport=httpx.MockTransport(self.handle))
        proxy = SimpleNamespace(**{name: getattr(httpx, name) for name in (
            "ConnectError", "ConnectTimeout", "PoolTimeout", "HTTPError",
        )}, AsyncClient=client)
        monkeypatch.setattr(meta_api, "httpx", proxy)
        return self

    def account(self, name, number, kind="Business"):
        """The login code, the token and the username are made from the name."""
        self.accounts[name] = {
            "user_id": number, "id": f"9{number}", "username": name, "account_type": kind,
        }

    def sent(self, ending):
        return [call for call in self.calls if call.path.endswith(ending)
                and call.method == "POST"]

    def handle(self, request):
        body = request.content.decode()
        form = "json" not in request.headers.get("content-type", "json")
        call = SimpleNamespace(
            method=request.method, host=request.url.host, path=request.url.path,
            query=dict(request.url.params), token=request.headers.get(
                "authorization", "").removeprefix("Bearer "),
            data=(dict(parse_qsl(body)) if form else json.loads(body)) if body else {},
        )
        self.calls.append(call)
        for ending, answer in self.answers.items():
            if call.path.endswith(ending):
                if isinstance(answer, list):
                    answer = answer.pop(0) if answer else None
                if answer is not None:
                    if isinstance(answer, Exception):
                        raise answer
                    return answer
        return self.facebook(call) if call.host == "graph.facebook.com" else self.instagram(call)

    def facebook(self, call):
        parts = call.path.split("/")[2:]
        if parts == ["oauth", "access_token"]:
            if call.query["code"] not in self.numbers:
                return error(100)
            return httpx.Response(200, json={"access_token": call.query["code"]})
        if call.token not in self.numbers:
            return error(190)
        own = self.numbers[call.token]
        # An access never works for the account or the number of another owner.
        assert parts[0] in {own["account"], own["phone"], *(
            row["id"] for row in self.templates.get(own["account"], {}).values())}, call.path
        last = parts[-1]
        if last == "phone_numbers":
            return httpx.Response(200, json={"data": [own["row"]]})
        if last == "subscribed_apps":
            return httpx.Response(200, json={"success": True})
        if last == "smb_app_data":
            assert parts[0] == own["phone"] and call.method == "POST"
            return httpx.Response(200, json={
                "messaging_product": "whatsapp", "request_id": "r1"})
        if last == "message_templates":
            rows = self.templates.setdefault(own["account"], {})
            if call.method == "GET":
                return httpx.Response(200, json={"data": list(rows.values())})
            self.count += 1
            rows[call.data["name"]] = {
                **call.data, "id": f"t{self.count}", "status": self.first_state}
            return httpx.Response(200, json={
                "id": f"t{self.count}", "status": self.first_state, "category": "UTILITY"})
        if last == "messages":
            self.count += 1
            return httpx.Response(200, json={"messages": [{"id": f"wamid.{self.count}"}]})
        if last == own["phone"]:
            return httpx.Response(200, json={
                "health_status": {"can_send_message": self.health}})
        for row in self.templates[own["account"]].values():
            if row["id"] == last:
                row.update(call.data, status="PENDING")
        return httpx.Response(200, json={"success": True})

    def instagram(self, call):
        last = call.path.rsplit("/", 1)[-1]
        if call.host == "api.instagram.com":
            if call.data["code"] not in self.accounts:
                return httpx.Response(400, json={
                    "error_type": "OAuthException", "code": 400, "error_message": "no"})
            return httpx.Response(200, json={"data": [{
                "access_token": call.data["code"], "user_id": "1",
                "permissions": self.permissions or ",".join((
                    "instagram_business_basic", "instagram_business_manage_comments",
                    "instagram_business_manage_messages",
                )),
            }]})
        assert call.host == "graph.instagram.com", call.host
        if last in ("access_token", "refresh_access_token"):
            name = call.query["access_token"].removeprefix(LONG).split("+")[0]
            self.count += 1
            return httpx.Response(200, json={
                "access_token": f"{LONG}{name}+{self.count}", "token_type": "bearer",
                "expires_in": 5184000,
            })
        name = call.token.removeprefix(LONG).split("+")[0]
        if name not in self.accounts:
            return error(190)
        own = self.accounts[name]
        if last == "me":
            return httpx.Response(200, json={"data": [own]})
        if last == "subscribed_apps":
            return httpx.Response(200, json={"success": True})
        if last == "media":
            return httpx.Response(200, json={"data": self.media.get(own["user_id"], [])})
        if last == "comments":
            return httpx.Response(200, json={
                "data": self.comments.get(call.path.split("/")[-2], [])})
        if last == "messages":
            assert call.path.split("/")[-2] == own["user_id"], "sent as another account"
            self.count += 1
            return httpx.Response(200, json={
                "recipient_id": "5", "message_id": f"m{self.count}"})
        if last == "replies":
            self.count += 1
            return httpx.Response(200, json={"id": f"r{self.count}"})
        raise AssertionError(call.path)


def feature_settings(monkeypatch, **changes):
    """Both switches on, with made-up values."""
    values = {
        "instagram_dm_enabled": True, "customer_messages_enabled": True,
        "instagram_app_id": "111", "meta_app_id": "222", "whatsapp_signup_config_id": "333",
        "public_storefront_url": "https://typein.co", "whatsapp_phone_number_id": "9999",
        "credential_encryption_key": SecretStr(Fernet.generate_key().decode()),
        **{name: SecretStr(value) for name, value in SECRETS.items()}, **changes,
    }
    for name, value in values.items():
        monkeypatch.setattr(get_settings(), name, value)
