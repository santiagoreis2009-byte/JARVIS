"""
Ferramenta do Agent: GitHub, através do GitHub MCP Server oficial.
https://github.com/github/github-mcp-server

Usa o servidor alojado pelo GitHub (MCP sobre HTTP), sem Docker.

.env:
    GITHUB_TOKEN        token pessoal (de preferência fine-grained)
    GITHUB_REPO         repositório por defeito, "dono/nome" (opcional)
    GITHUB_ALLOW_WRITE  1 para permitir escrita (por defeito: 0)
    GITHUB_MCP_URL      outro servidor MCP (opcional)

Escrita: a ferramenta nunca escreve quando o modelo a chama. Guarda o
pedido e o Agent só o executa se a mensagem SEGUINTE do utilizador for
"confirmo". O modelo não consegue confirmar por ele.
"""

import json
import time
from collections.abc import Mapping
from urllib.parse import urlsplit

import httpx

from app.tools.base_tool import BaseTool
from app.tools.implementations.web_search_tool import read_setting

DEFAULT_URL = "https://api.githubcopilot.com/mcp/"
PROTOCOL_VERSION = "2025-06-18"
TIMEOUT_SECONDS = 20.0
CONFIRM_SECONDS = 300

# Limites pensados para o contexto de um modelo pequeno
MAX_OUTPUT_CHARS = 2500
MAX_ITEMS = 8
MAX_TEXT_CHARS = 200

READ_ACTIONS = (
    "my_repos", "search_repos", "read_file", "commits", "branches",
    "issues", "issue", "pull_requests", "pull_request",
)

WRITE_ACTIONS = (
    "create_issue", "comment", "create_branch", "create_pull_request",
)

# Campos das respostas do GitHub que interessam
KEEP = {
    "items", "name", "full_name", "description", "number", "title", "state",
    "sha", "commit", "message", "author", "login", "date", "body", "user",
    "path", "type", "size", "html_url", "url", "head", "base", "ref",
    "default_branch", "private", "language", "updated_at", "created_at",
    "issues", "pull_requests", "branches", "commits", "total_count",
    "content", "merged", "draft",
}


class GitHubError(Exception):
    """Erro com uma mensagem pronta para o modelo e para o utilizador."""


# =========================================================
# CLIENTE MCP (JSON-RPC sobre HTTP)
# =========================================================

class MCPClient:

    def __init__(self, url: str, token: str, read_only: bool):
        self.url = url
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
            "X-MCP-Toolsets": "context,repos,issues,pull_requests",
        }

        if read_only:
            self.headers["X-MCP-Readonly"] = "true"

        self._id = 0

    def _post(self, client, payload: dict):
        response = client.post(self.url, json=payload, headers=self.headers)

        if response.status_code in (401, 403):
            raise GitHubError(
                "O GitHub recusou o acesso. Confirma o GITHUB_TOKEN e as "
                "permissões dele."
            )

        if response.status_code >= 400:
            raise GitHubError(
                f"O servidor do GitHub devolveu um erro ({response.status_code})."
            )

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
                raise GitHubError(
                    f"O GitHub recusou o pedido: {data['error'].get('message')}"
                )

            return data.get("result") or {}

        raise GitHubError("Não consegui ler a resposta do GitHub.")

    def _request(self, client, method: str, params: dict):
        self._id += 1

        return self._post(
            client,
            {"jsonrpc": "2.0", "id": self._id, "method": method, "params": params},
        )

    def call(self, calls: list[tuple[str, dict]]) -> list[dict]:
        """Abre uma sessão e executa as ferramentas pedidas."""

        try:
            with httpx.Client(timeout=TIMEOUT_SECONDS) as client:
                started = self._request(
                    client,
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

                self._post(
                    client,
                    {"jsonrpc": "2.0", "method": "notifications/initialized"},
                )

                return [
                    self._request(
                        client,
                        "tools/call",
                        {"name": name, "arguments": arguments},
                    )
                    for name, arguments in calls
                ]

        except httpx.TimeoutException as error:
            raise GitHubError("O GitHub demorou demasiado a responder.") from error

        except httpx.HTTPError as error:
            raise GitHubError("Não consegui ligar ao GitHub.") from error


# =========================================================
# RESPOSTAS
# =========================================================

def _prune(value):
    """Tira o que não interessa e encurta textos e listas."""

    if isinstance(value, dict):
        return {
            key: _prune(item)
            for key, item in value.items()
            if key in KEEP and item not in (None, "", [], {})
        }

    if isinstance(value, list):
        return [_prune(item) for item in value[:MAX_ITEMS]]

    if isinstance(value, str) and len(value) > MAX_TEXT_CHARS:
        return value[:MAX_TEXT_CHARS] + "…"

    return value


def result_text(result: dict, is_file: bool = False) -> str:

    texts, resources = [], []

    for block in result.get("content") or []:
        if block.get("type") == "text":
            texts.append(block.get("text", ""))
        elif block.get("type") == "resource":
            resources.append((block.get("resource") or {}).get("text", ""))

    if result.get("isError"):
        raise GitHubError(f"GitHub: {' '.join(texts)[:300]}")

    if is_file and resources:
        output = "\n".join(resources)
    else:
        output = "\n".join(texts + resources)

        try:
            output = json.dumps(_prune(json.loads(output)), ensure_ascii=False)
        except ValueError:
            pass

    if not output.strip() or output in ("[]", "{}"):
        return "O GitHub não devolveu resultados."

    limit = MAX_OUTPUT_CHARS + (500 if is_file else 0)

    if len(output) > limit:
        output = output[:limit] + "\n[...cortado...]"

    return output


# =========================================================
# FERRAMENTA
# =========================================================

class GitHubTool(BaseTool):

    name = "github"

    description = (
        "GitHub: repositórios, ficheiros, commits, branches, issues e pull "
        "requests. Ações de criar ou comentar ficam à espera que o "
        "utilizador confirme."
    )

    parameters = {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": [*READ_ACTIONS, *WRITE_ACTIONS]},
            "repo": {"type": "string", "description": "dono/nome"},
            "path": {"type": "string", "description": "read_file: caminho"},
            "number": {"type": "integer", "description": "issue ou PR"},
            "query": {"type": "string", "description": "search_repos"},
            "title": {"type": "string"},
            "body": {"type": "string"},
            "branch": {"type": "string"},
            "base": {"type": "string", "description": "branch de destino"},
        },
        "required": ["action"],
    }

    keywords = []

    def __init__(self, settings=read_setting, client_factory=MCPClient):
        # Injetáveis para os testes (sem rede nem token)
        self._setting = settings
        self._client_factory = client_factory
        self.pending: dict | None = None

    def can_handle(self, message: str) -> bool:
        return False

    # -----------------------------------------------------
    # LIGAÇÃO
    # -----------------------------------------------------

    def _write_allowed(self) -> bool:
        return self._setting("GITHUB_ALLOW_WRITE") == "1"

    def _call(self, calls, write: bool = False) -> list[dict]:
        token = self._setting("GITHUB_TOKEN")

        if not token:
            raise GitHubError(
                "O GitHub não está configurado: falta o GITHUB_TOKEN no .env."
            )

        url = self._setting("GITHUB_MCP_URL") or DEFAULT_URL
        parts = urlsplit(url)

        # O token nunca vai em claro para fora do computador
        if parts.scheme != "https" and parts.hostname not in ("127.0.0.1", "localhost"):
            raise GitHubError("O GITHUB_MCP_URL tem de usar https.")

        return self._client_factory(url, token, not write).call(calls)

    # -----------------------------------------------------
    # ARGUMENTOS
    # -----------------------------------------------------

    def _repo(self, arguments) -> dict:
        repo = str(arguments.get("repo") or self._setting("GITHUB_REPO")).strip()
        repo = repo.removeprefix("https://github.com/").strip("/")
        owner, _, name = repo.removesuffix(".git").partition("/")

        if not owner or not name or "/" in name:
            raise GitHubError("Indica o repositório no formato dono/nome.")

        return {"owner": owner, "repo": name}

    def _build(self, action: str, arguments) -> tuple[str, dict]:
        """Ação do JARVIS -> (ferramenta MCP, argumentos)."""

        text = lambda key: str(arguments.get(key) or "").strip()

        def need(*keys):
            missing = [key for key in keys if not text(key)]

            if missing:
                raise GitHubError(f"Falta indicar: {', '.join(missing)}.")

        def number() -> int:
            try:
                return int(arguments.get("number"))
            except (TypeError, ValueError):
                raise GitHubError("Falta o número da issue ou do pull request.") from None

        if action == "search_repos":
            need("query")
            return "search_repositories", {"query": text("query"), "perPage": MAX_ITEMS}

        repo = self._repo(arguments)

        if action == "read_file":
            extra = {"path": text("path").lstrip("/") or "/"}
            if text("branch"):
                extra["ref"] = f"refs/heads/{text('branch')}"
            return "get_file_contents", {**repo, **extra}

        if action == "commits":
            extra = {"perPage": MAX_ITEMS}
            if text("branch"):
                extra["sha"] = text("branch")
            return "list_commits", {**repo, **extra}

        if action == "branches":
            return "list_branches", {**repo, "perPage": MAX_ITEMS}

        if action == "issues":
            return "list_issues", {**repo, "perPage": MAX_ITEMS}

        if action == "pull_requests":
            return "list_pull_requests", {**repo, "perPage": MAX_ITEMS}

        if action == "issue":
            return "issue_read", {**repo, "method": "get", "issue_number": number()}

        if action == "pull_request":
            return "pull_request_read", {**repo, "method": "get", "pullNumber": number()}

        if action == "create_issue":
            need("title")
            return "issue_write", {
                **repo, "method": "create",
                "title": text("title"), "body": text("body"),
            }

        if action == "comment":
            need("body")
            return "add_issue_comment", {
                **repo, "issue_number": number(), "body": text("body"),
            }

        if action == "create_branch":
            need("branch")
            extra = {"branch": text("branch")}
            if text("base"):
                extra["from_branch"] = text("base")
            return "create_branch", {**repo, **extra}

        if action == "create_pull_request":
            need("title", "branch", "base")
            return "create_pull_request", {
                **repo, "title": text("title"), "body": text("body"),
                "head": text("branch"), "base": text("base"),
            }

        raise GitHubError("Ação do GitHub desconhecida.")

    # -----------------------------------------------------
    # EXECUTAR
    # -----------------------------------------------------

    def execute(self, arguments):

        if not isinstance(arguments, Mapping):
            raise GitHubError("Indica a ação do GitHub.")

        action = str(arguments.get("action") or "").strip().lower()

        if action == "my_repos":
            me = result_text(self._call([("get_me", {})])[0])

            try:
                login = json.loads(me)["login"]
            except (ValueError, KeyError, TypeError):
                raise GitHubError("Não consegui saber o teu utilizador.") from None

            results = self._call(
                [("search_repositories", {"query": f"user:{login}", "perPage": MAX_ITEMS})]
            )
            return result_text(results[0])

        name, params = self._build(action, arguments)

        if action in WRITE_ACTIONS:
            return self._request_confirmation(name, params)

        results = self._call([(name, params)])

        return result_text(results[0], is_file=action == "read_file")

    # -----------------------------------------------------
    # ESCRITA COM AUTORIZAÇÃO
    # -----------------------------------------------------

    def _request_confirmation(self, name: str, params: dict) -> str:

        if not self._write_allowed():
            raise GitHubError(
                "A escrita no GitHub está desligada. Para permitir, define "
                "GITHUB_ALLOW_WRITE=1 no .env."
            )

        if self.pending is not None:
            raise GitHubError("Já há uma operação à espera de confirmação.")

        self.pending = {"name": name, "params": params, "time": time.monotonic()}

        details = "\n".join(
            f"- {key}: {value}"
            for key, value in params.items()
            if key != "method" and value != ""
        )

        return (
            f"Vou fazer esta operação no GitHub ({name}):\n\n{details}\n\n"
            "Escreve **confirmo** para avançar. Qualquer outra mensagem cancela."
        )

    def take_pending(self) -> dict | None:
        """Retira o pedido pendente (None se não houver ou se expirou)."""

        pending, self.pending = self.pending, None

        if pending and time.monotonic() - pending["time"] <= CONFIRM_SECONDS:
            return pending

        return None

    def run_confirmed(self, pending: dict) -> str:

        if not self._write_allowed():
            raise GitHubError("A escrita no GitHub foi desligada.")

        results = self._call([(pending["name"], pending["params"])], write=True)

        return result_text(results[0])
