"""
Ferramenta do Agent: executar código Python ou JavaScript isolado em Docker.
https://docs.docker.com/

Isolamento de cada execução:
  - sem rede (--network none)
  - nenhuma pasta do computador montada: o código entra por um arquivo tar
  - sistema só de leitura, utilizador sem privilégios, sem capabilities
  - limites de memória, CPU, processos, disco temporário e tempo
  - o contentor é apagado no fim

Dependências (só Python): instaladas numa fase à parte, com rede, apenas
pacotes já compilados (wheels) e sem correr código do utilizador. Desligado
por defeito.

.env (tudo opcional):
    SANDBOX_ALLOW_INSTALL   1 para permitir instalar pacotes (por defeito: 0)
    SANDBOX_TIMEOUT         segundos por execução (por defeito: 30)
    SANDBOX_MEMORY          memória máxima (por defeito: 512m)
    SANDBOX_PROJECTS_DIR    pasta dos projetos (por defeito:
                            backend/sandbox_projects)
"""

import io
import re
import subprocess
import tarfile
import threading
import uuid
from collections.abc import Mapping
from pathlib import Path

from app.tools.base_tool import BaseTool
from app.tools.implementations.web_search_tool import read_setting

IMAGES = {
    "python": "jarvis-sandbox-python",
    "javascript": "node:24-slim",
}

DEFAULT_TIMEOUT_SECONDS = 30
MAX_TIMEOUT_SECONDS = 300
INSTALL_TIMEOUT_SECONDS = 180

MAX_CODE_CHARS = 20_000
MAX_OUTPUT_CHARS = 2500
MAX_OUTPUT_BYTES = 20_000
MAX_PACKAGES = 10

MAX_FILE_BYTES = 1_000_000
MAX_PROJECT_BYTES = 20_000_000
MAX_PROJECT_FILES = 500

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__"}

# Nome do pacote, extras e versão. Sem URLs, caminhos nem opções do pip.
_PACKAGE = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._-]*"
    r"(\[[A-Za-z0-9,._-]+\])?"
    r"((==|>=|<=|~=|!=|<|>)[A-Za-z0-9.*+!_-]+)?$"
)

_PROJECT_NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")


class SandboxError(Exception):
    """Erro com uma mensagem pronta para o modelo e para o utilizador."""


def _setting_int(name: str, default: int, maximum: int) -> int:
    try:
        value = int(read_setting(name) or default)
    except ValueError:
        return default

    return min(value, maximum) if value > 0 else default


def default_runner(command: list[str], data: bytes, timeout: int):
    """
    Corre o comando do Docker. Devolve (código, saída, excedeu_o_tempo).
    Só guarda o fim da saída, para um ciclo infinito não encher a memória.
    """

    try:
        process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
    except FileNotFoundError as error:
        raise SandboxError(
            "O Docker não está instalado ou não está no PATH."
        ) from error

    tail = bytearray()

    def read():
        while chunk := process.stdout.read(4096):
            tail.extend(chunk)
            del tail[:-MAX_OUTPUT_BYTES]

    def write():
        try:
            process.stdin.write(data)
            process.stdin.close()
        except OSError:
            pass

    reader = threading.Thread(target=read, daemon=True)
    writer = threading.Thread(target=write, daemon=True)
    reader.start()
    writer.start()

    timed_out = False

    try:
        process.wait(timeout=timeout)

    except subprocess.TimeoutExpired:
        timed_out = True

        # Matar o cliente não pára o contentor: tem de ser o Docker
        if "--name" in command:
            name = command[command.index("--name") + 1]
            subprocess.run(
                ["docker", "kill", name], capture_output=True, timeout=30
            )

        process.kill()
        process.wait()

    reader.join(timeout=5)

    return (
        process.returncode,
        bytes(tail).decode("utf-8", errors="replace"),
        timed_out,
    )


class SandboxTool(BaseTool):

    name = "run_code"

    description = (
        "Executa código Python ou JavaScript num ambiente isolado e sem "
        "Internet, e devolve a saída e os erros. Usa para correr ou testar "
        "código. Se falhar, corrige o código e volta a executar."
    )

    parameters = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["run", "test"],
                "description": "run: executar; test: correr testes.",
            },
            "language": {
                "type": "string",
                "enum": list(IMAGES),
                "description": "Por defeito python.",
            },
            "code": {
                "type": "string",
                "description": (
                    "Código completo. Usa print para mostrar resultados."
                ),
            },
            "project": {
                "type": "string",
                "description": (
                    "Nome de uma pasta em sandbox_projects (em vez de code)."
                ),
            },
            "entry": {
                "type": "string",
                "description": "Ficheiro do projeto a executar.",
            },
            "packages": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Pacotes pip necessários.",
            },
        },
        "required": ["action"],
    }

    keywords = []

    def __init__(self, runner=None, projects_dir=None, allow_install=None):
        # Injetáveis para os testes (sem Docker)
        self._runner = runner or default_runner
        self._projects_dir = projects_dir
        self._allow_install = allow_install

    # Só o Agent a chama
    def can_handle(self, message: str) -> bool:
        return False

    # =====================================================
    # EXECUÇÃO
    # =====================================================

    def execute(self, arguments):
        if not isinstance(arguments, Mapping):
            raise SandboxError("Falta indicar o código ou o projeto.")

        action = str(arguments.get("action") or "run").strip().lower()
        language = str(arguments.get("language") or "python").strip().lower()

        if action not in ("run", "test"):
            raise SandboxError("A ação tem de ser run ou test.")

        if language not in IMAGES:
            raise SandboxError("Só sei executar python ou javascript.")

        packages = self._packages(arguments.get("packages"), language)

        files, entry = self._files(arguments, action, language)
        command = self._command(action, language, entry)
        archive = self._archive(files)

        volume = None

        try:
            if packages:
                volume = f"jarvis-deps-{uuid.uuid4().hex[:12]}"
                self._install(packages, volume)

            return self._run(language, command, archive, volume)

        finally:
            if volume:
                self._runner(["docker", "volume", "rm", "-f", volume], b"", 30)

    def _base_command(self, memory: str, tmp_size: str) -> list[str]:
        return [
            "docker", "run", "--rm", "-i", "--init",
            "--name", f"jarvis-sbx-{uuid.uuid4().hex[:12]}",
            "--pull", "never",
            "--log-driver", "none",
            "--read-only",
            "--user", "65534:65534",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "--memory", memory,
            "--memory-swap", memory,
            "--cpus", "1",
            "--pids-limit", "128",
            "--ulimit", "nofile=1024:1024",
            "--tmpfs", f"/tmp:rw,nosuid,nodev,size={tmp_size},mode=1777",
            "--env", "HOME=/tmp",
        ]

    def _install(self, packages: list[str], volume: str):
        command = self._base_command("1g", "256m") + [
            "--network", "bridge",
            "--volume", f"{volume}:/deps",
            IMAGES["python"],
            "pip", "install", "--no-cache-dir", "--disable-pip-version-check",
            "--only-binary=:all:", "--target", "/deps", "--", *packages,
        ]

        code, output, timed_out = self._runner(
            command, b"", INSTALL_TIMEOUT_SECONDS
        )

        if timed_out:
            raise SandboxError("A instalação dos pacotes demorou demasiado.")

        if code != 0:
            self._check_docker(code, output)
            raise SandboxError(
                f"Falhou a instalação dos pacotes:\n{output[-800:]}"
            )

    def _run(self, language, command, archive, volume) -> str:
        timeout = _setting_int(
            "SANDBOX_TIMEOUT", DEFAULT_TIMEOUT_SECONDS, MAX_TIMEOUT_SECONDS
        )
        memory = read_setting("SANDBOX_MEMORY") or "512m"

        docker = self._base_command(memory, "64m") + [
            "--network", "none",
            "--tmpfs", "/work:rw,nosuid,nodev,size=64m,mode=1777",
            "--workdir", "/work",
            "--env", "PYTHONPATH=/work:/deps",
            "--env", "PYTHONDONTWRITEBYTECODE=1",
        ]

        if volume:
            docker += ["--volume", f"{volume}:/deps:ro"]

        # O código chega pelo stdin e é extraído dentro do contentor.
        # "timeout" é uma segunda proteção, caso o JARVIS seja fechado.
        docker += [
            IMAGES[language],
            "sh", "-c",
            f'tar -xf - -C /work && exec timeout {timeout + 5} "$@"',
            "sandbox", *command,
        ]

        code, output, timed_out = self._runner(docker, archive, timeout)

        if not timed_out:
            self._check_docker(code, output)

        output = output.strip() or "(sem saída)"

        if len(output) > MAX_OUTPUT_CHARS:
            # O fim é o que interessa: é lá que aparece o erro
            output = "[...cortado...]\n" + output[-MAX_OUTPUT_CHARS:]

        if timed_out:
            header = f"FALHOU: passou o limite de {timeout} segundos."
        elif code == 0:
            header = "SUCESSO (código 0)"
        elif code == 137:
            header = "FALHOU (código 137): provavelmente excedeu a memória."
        else:
            header = f"FALHOU (código {code})"

        return f"{header}\n{output}"

    @staticmethod
    def _check_docker(code: int, output: str):
        """Distingue um problema do Docker de um erro no código."""

        lower = output.lower()

        if code != 0 and (
            "cannot connect to the docker daemon" in lower
            or "error during connect" in lower
            or "failed to connect to the docker api" in lower
        ):
            raise SandboxError(
                "O Docker não está a correr. Abre o Docker Desktop."
            )

        if code == 125:
            if "no such image" in lower:
                raise SandboxError(
                    "Falta a imagem da sandbox. Vê backend/sandbox/Dockerfile."
                )

            raise SandboxError(f"Erro do Docker:\n{output[-500:]}")

    # =====================================================
    # ENTRADAS
    # =====================================================

    def _packages(self, value, language) -> list[str]:
        if not value:
            return []

        if isinstance(value, str):
            value = value.replace(",", " ").split()

        packages = [str(item).strip() for item in value if str(item).strip()]

        if not packages:
            return []

        if language != "python":
            raise SandboxError("Só instalo pacotes para Python.")

        allowed = (
            self._allow_install
            if self._allow_install is not None
            else read_setting("SANDBOX_ALLOW_INSTALL") == "1"
        )

        if not allowed:
            raise SandboxError(
                "Instalar pacotes está desligado (precisa de rede). "
                "Para permitir, põe SANDBOX_ALLOW_INSTALL=1 no .env."
            )

        if len(packages) > MAX_PACKAGES:
            raise SandboxError(f"No máximo {MAX_PACKAGES} pacotes.")

        for package in packages:
            if not _PACKAGE.match(package):
                raise SandboxError(f"Nome de pacote não aceite: {package}")

        return packages

    def _files(self, arguments, action, language):
        code = arguments.get("code")
        project = str(arguments.get("project") or "").strip()
        python = language == "python"

        if project:
            entry = str(arguments.get("entry") or "").strip()
            entry = entry or ("main.py" if python else "main.js")
            files = self._project_files(project)

            if action == "run" and entry not in files:
                raise SandboxError(f"O projeto não tem o ficheiro {entry}.")

            return files, entry

        if not isinstance(code, str) or not code.strip():
            raise SandboxError("Falta o código ou o nome do projeto.")

        if len(code) > MAX_CODE_CHARS:
            raise SandboxError("O código é demasiado grande.")

        if action == "test":
            entry = "test_main.py" if python else "main.test.js"
        else:
            entry = "main.py" if python else "main.js"

        return {entry: code.encode("utf-8")}, entry

    def _project_root(self) -> Path:
        custom = self._projects_dir or read_setting("SANDBOX_PROJECTS_DIR")

        if custom:
            return Path(custom).resolve()

        return Path(__file__).resolve().parents[3] / "sandbox_projects"

    def _project_files(self, name: str) -> dict[str, bytes]:
        root = self._project_root()

        if not _PROJECT_NAME.match(name):
            raise SandboxError("Nome de projeto inválido.")

        folder = (root / name).resolve()

        if folder.parent != root.resolve() or not folder.is_dir():
            raise SandboxError(f"Não existe o projeto «{name}» em {root}.")

        files, total = {}, 0

        for path in sorted(folder.rglob("*")):
            relative = path.relative_to(folder)

            if (
                SKIP_DIRS.intersection(relative.parts)
                or relative.name.startswith(".env")
                or path.is_symlink()
                or not path.is_file()
                # Ligações que apontem para fora do projeto
                or not path.resolve().is_relative_to(folder)
            ):
                continue

            size = path.stat().st_size

            if size > MAX_FILE_BYTES:
                continue

            total += size

            if total > MAX_PROJECT_BYTES or len(files) >= MAX_PROJECT_FILES:
                raise SandboxError("O projeto é demasiado grande.")

            files[relative.as_posix()] = path.read_bytes()

        if not files:
            raise SandboxError(f"O projeto «{name}» está vazio.")

        return files

    @staticmethod
    def _command(action, language, entry) -> list[str]:
        if language == "python":
            if action == "test":
                return ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]

            return ["python", f"./{entry}"]

        if action == "test":
            return ["node", "--test"]

        return ["node", f"./{entry}"]

    @staticmethod
    def _archive(files: dict[str, bytes]) -> bytes:
        buffer = io.BytesIO()

        with tarfile.open(fileobj=buffer, mode="w") as tar:
            for name, content in files.items():
                info = tarfile.TarInfo(name)
                info.size = len(content)
                info.mode = 0o644
                tar.addfile(info, io.BytesIO(content))

        return buffer.getvalue()
