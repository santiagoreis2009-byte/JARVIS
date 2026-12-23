"""
Cliente MCP mínimo sobre HTTP (JSON-RPC, "Streamable HTTP").
https://modelcontextprotocol.io/

Abre uma sessão, executa uma ou mais ferramentas e fecha.
"""

import json

import httpx

PROTOCOL_VERSION = "2025-06-18"


class MCPError(Exception):
    """Erro com uma mensagem pronta para o modelo e para o utilizador."""


class MCPSession:

    def __init__(
        self,
        url: str,
        headers: dict | None = None,
        service: str = "MCP",
        timeout: float = 20.0,
    ):
        self.url = url
        self.service = service
        self.headers = {
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
            **(headers or {}),
        }
        self._id = 0
        self._client = httpx.Client(timeout=timeout)

    def __enter__(self):
        try:
            started = self._request(
                "initialize",
                {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "JARVIS", "version": "1.0"},
                },
            )
            self.headers["MCP-Protocol-Version"] = started.get(
                "protocolVersion", PROTOCOL_VERSION
            )
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})

        except BaseException:
            self._client.close()
            raise

        return self

    def __exit__(self, *exc):
        self._client.close()

    def call_tool(self, name: str, arguments: dict) -> str:
        """Executa uma ferramenta e devolve o texto da resposta."""

        result = self._request(
            "tools/call", {"name": name, "arguments": arguments}
        )

        text = "\n".join(
            block.get("text", "")
            for block in result.get("content") or []
            if block.get("type") == "text"
        ).strip()

        if result.get("isError"):
            raise MCPError(f"{self.service}: {text[:300]}")

        return text

    def _request(self, method: str, params: dict) -> dict:
        self._id += 1

        return self._post(
            {"jsonrpc": "2.0", "id": self._id, "method": method, "params": params}
        )

    def _post(self, payload: dict):
        try:
            response = self._client.post(
                self.url, json=payload, headers=self.headers
            )

        except httpx.TimeoutException as error:
            raise MCPError(
                f"O {self.service} demorou demasiado a responder."
            ) from error

        except httpx.HTTPError as error:
            raise MCPError(f"Não consegui ligar ao {self.service}.") from error

        except (UnicodeError, ValueError):
            # Sem o texto original: podia conter a chave
            raise MCPError(
                f"A chave do {self.service} tem caracteres inválidos."
            ) from None

        status = response.status_code

        if status in (401, 403):
            raise MCPError(
                f"O {self.service} recusou o acesso. Confirma a chave no .env."
            )

        if status == 429:
            raise MCPError(
                f"Limite de pedidos do {self.service} atingido. "
                "Tenta mais tarde ou define uma chave."
            )

        if status >= 400:
            raise MCPError(f"O {self.service} devolveu um erro ({status}).")

        session = response.headers.get("mcp-session-id")

        if session:
            self.headers["Mcp-Session-Id"] = session

        # Uma notificação não tem resposta
        if "id" not in payload:
            return None

        if "text/event-stream" in response.headers.get("content-type", ""):
            messages = [
                line[5:].strip()
                for line in response.text.splitlines()
                if line.startswith("data:")
            ]
        else:
            messages = [response.text]

        for message in messages:
            try:
                data = json.loads(message)
            except ValueError:
                continue

            if data.get("id") != payload["id"]:
                continue

            if "error" in data:
                raise MCPError(
                    f"{self.service}: {data['error'].get('message')}"
                )

            return data.get("result") or {}

        raise MCPError(f"Não consegui ler a resposta do {self.service}.")
