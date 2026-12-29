"""OAuth 2.1 for the official Upwork MCP server. Tokens are stored encrypted, one row per user, and never logged.

Connect an account:  python -m apps.api.auth.oauth u1
NOT YET TESTED against the real Upwork server: that needs a real account.
"""
import asyncio
import json
import sys
from urllib.parse import parse_qs, urlparse

from mcp.client.auth import OAuthClientProvider, TokenStorage
from mcp.shared.auth import OAuthClientInformationFull, OAuthClientMetadata, OAuthToken
from sqlalchemy import delete, insert, select

from apps.api import db
from apps.api.auth.security import fernet

REDIRECT = "http://localhost:8765/callback"


class EncryptedStorage(TokenStorage):
    def __init__(self, user_key: str, provider: str = "upwork"):
        self.user_key, self.provider = user_key, provider

    def _get(self) -> dict:
        t = db.oauth_tokens
        r = db.one(select(t).where(t.c.user_key == self.user_key, t.c.provider == self.provider))
        return json.loads(fernet().decrypt(r["blob"].encode())) if r else {}

    def _put(self, **kw) -> None:
        t, blob = db.oauth_tokens, fernet().encrypt(json.dumps({**self._get(), **kw}).encode()).decode()
        with db.engine().begin() as c:
            c.execute(delete(t).where(t.c.user_key == self.user_key, t.c.provider == self.provider))
            c.execute(insert(t).values(user_key=self.user_key, provider=self.provider, blob=blob))

    async def get_tokens(self) -> OAuthToken | None:
        d = self._get().get("tokens")
        return OAuthToken(**d) if d else None

    async def set_tokens(self, tokens: OAuthToken) -> None:
        self._put(tokens=tokens.model_dump(mode="json"))

    async def get_client_info(self) -> OAuthClientInformationFull | None:
        d = self._get().get("client")
        return OAuthClientInformationFull(**d) if d else None

    async def set_client_info(self, info: OAuthClientInformationFull) -> None:
        self._put(client=info.model_dump(mode="json"))


async def _wait_for_callback() -> tuple[str, str | None]:
    done = asyncio.get_running_loop().create_future()

    async def on(reader, writer):
        q = parse_qs(urlparse((await reader.readline()).decode().split(" ")[1]).query)
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n\r\nGigBid is connected. You can close this tab.")
        await writer.drain()
        writer.close()
        if "code" in q and not done.done():
            done.set_result((q["code"][0], q.get("state", [None])[0]))

    server = await asyncio.start_server(on, "127.0.0.1", 8765)
    async with server:
        return await asyncio.wait_for(done, 300)


async def _open(url: str) -> None:
    print("Open this address in your browser to connect Upwork:\n", url)


def upwork_provider(user_key: str, url: str) -> OAuthClientProvider:
    meta = OAuthClientMetadata(client_name="GigBid", redirect_uris=[REDIRECT], grant_types=["authorization_code", "refresh_token"], response_types=["code"])
    return OAuthClientProvider(server_url=url, client_metadata=meta, storage=EncryptedStorage(user_key), redirect_handler=_open, callback_handler=_wait_for_callback)


if __name__ == "__main__":
    from mcp_servers.marketplace.adapters.upwork_live import UpworkLiveAdapter

    print("Connected. Tools:", asyncio.run(UpworkLiveAdapter(sys.argv[1]).check_tools()))
