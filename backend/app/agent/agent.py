import json
import re
import unicodedata
from collections.abc import AsyncIterator, Mapping

from app.memory.instructions import (
    INSTRUCTIONS_CATEGORY,
    build_instruction_block,
    instruction_key,
    is_instruction_category,
    looks_like_instruction,
)


# =========================================================
# CONFIGURAÇÃO
# =========================================================

MAX_ITERATIONS = 5

# Quantos pedidos recentes (pergunta + ferramentas usadas + resposta)
# são enviados ao modelo, e o teto de texto desses pedidos.
# O histórico completo continua guardado; isto só limita o que
# entra no contexto do modelo. Com um modelo maior e um contexto
# maior (PC novo), estes valores podem subir.
MAX_HISTORY_TURNS = 8
MAX_HISTORY_CHARS = 3000

# Quantas vezes, no máximo, o Agent corrige o modelo num pedido
MAX_CORRECTIONS = 2

DEBUG = True

# Fallback determinístico (comportamento antigo).
# Desligado por defeito para veres o comportamento real do modelo.
USE_FALLBACK = False

# Aviso enviado ao modelo (como mensagem do sistema) quando tenta
# apagar sem o utilizador ter pedido para apagar.
DELETE_NUDGE = (
    "[Aviso do sistema] Tentaste apagar a memória{subject}, mas o "
    "utilizador não pediu para apagar. Se ele quer mudar ou corrigir "
    "esse valor, chama agora a ferramenta memory com action=save, a "
    "mesma key e o valor novo que está na mensagem do utilizador "
    "acima (o valor antigo é substituído). Se não for preciso guardar "
    "nada, responde normalmente."
)

# O modelo escreveu os parâmetros da ferramenta como texto
NUDGE_LEAKED = (
    "[Aviso do sistema] Escreveste os parâmetros da ferramenta como "
    "texto (por exemplo 'action = save') em vez de chamares a "
    "ferramenta, por isso nada foi guardado. Chama agora a ferramenta "
    "memory a sério, com action=save, key, value e category, e só "
    "respondes ao utilizador depois de receberes a confirmação."
)

# O modelo disse "não tenho" sem consultar a memória
NUDGE_SKIPPED_MEMORY = (
    "[Aviso do sistema] Disseste que não tens essa informação sem teres "
    "consultado a memória. Chama agora a ferramenta memory: usa "
    "action=search com uma ou duas palavras-chave da pergunta (por "
    "exemplo 'quarto'), ou action=list. Só respondes depois de veres "
    "o resultado."
)

# O utilizador deu uma regra permanente e o modelo não a guardou
NUDGE_MISSED_INSTRUCTION = (
    "[Aviso do sistema] O utilizador parece ter dado uma instrução "
    "permanente sobre como deves falar ou comportar-te, mas nada foi "
    "guardado. Se for isso, chama agora a ferramenta memory com "
    "action=save, category=instruções, uma key curta (por exemplo "
    "'tratamento') e, como value, a instrução escrita como ordem para ti, "
    "numa frase (por exemplo: 'Trata o utilizador apenas por Sr.'). Só "
    "respondes depois de receberes a confirmação. Se não for uma "
    "instrução permanente, responde normalmente."
)

NUDGES = {
    "leaked": NUDGE_LEAKED,
    "skipped_memory": NUDGE_SKIPPED_MEMORY,
    "missed_instruction": NUDGE_MISSED_INSTRUCTION,
}

# Resposta quando o modelo insiste em "guardar" sem chamar a ferramenta
LEAK_FALLBACK = (
    "Não consegui guardar essa informação: o pedido não chegou a ser "
    "executado. Diz-me outra vez o que queres guardar."
)

# Juntada à resposta quando uma instrução não ficou guardada
INSTRUCTION_NOT_SAVED_NOTE = (
    "\n\n(Não consegui guardar isto como instrução permanente, por isso só "
    "vale para esta conversa. Diz-me outra vez se quiseres que fique guardado.)"
)

# Confirmação que a ferramenta de memória devolve ao guardar
SAVE_CONFIRMATION = "Memória guardada com sucesso"

# Palavras (sem acentos) que indicam intenção de apagar
_DELETE_INTENT = re.compile(
    r"\b(esquec\w*|apag\w*|remov\w*|elimin\w*|delet\w*|limp\w*)"
)

# "Não te esqueças disto" quer dizer GUARDAR, não apagar
_NOT_DELETE = re.compile(r"\bnao (te )?esquec\w*")

# Parâmetros de uma ferramenta escritos como texto na resposta
_LEAKED_CALL = re.compile(
    r"\baction\s*[=:]\s*['\"]?(save|get|search|list|delete)\b"
    r"|<tool_call>"
    r"|\"name\"\s*:\s*\"(memory|calculator|time|system_info|weather)\""
)

# Pergunta sobre o próprio utilizador
_PERSONAL = re.compile(r"\b(meu|minha|meus|minhas|me chamo|sobre mim)\b")

# "Não tenho / não encontrei..." na resposta
_NO_INFO = re.compile(r"\bnao (tenho|encontrei|possuo|sei|existe|ha)\b")


def _debug(title: str, content=None):

    if not DEBUG:
        return

    print()
    print(f"========== {title} ==========")

    if content is not None:
        print(content)

    print("=" * (22 + len(title)))
    print()


def _plain_text(text: str) -> str:

    """Minúsculas e sem acentos, para comparar texto."""

    text = unicodedata.normalize("NFD", str(text).lower())

    return "".join(
        char for char in text
        if unicodedata.category(char) != "Mn"
    )


class Agent:

    def __init__(
        self,
        tool_manager,
        llm,
        memory
    ):

        self.tool_manager = tool_manager
        self.llm = llm
        self.memory = memory

    # =====================================================
    # EXECUTAR AGENTE (devolve só a resposta final)
    # =====================================================

    async def run(
        self,
        message: str
    ) -> str:

        final = ""

        async for event in self.run_stream(message):

            if event["type"] == "done":
                final = event["response"]

        return final

    # =====================================================
    # EXECUTAR AGENTE EM STREAMING
    #
    # Eventos emitidos:
    #   status      {"state": "thinking", "iteration": n}
    #   token       {"text": "..."}
    #   reset       (apaga o texto já enviado nesta resposta)
    #   tool_start  {"name": "...", "arguments": {...}}
    #   tool_end    {"name": "...", "ok": bool, "result": "..."}
    #   done        {"response": "...", "trace": [...]}
    #
    # O "trace" são as mensagens intermédias deste pedido
    # (chamadas a ferramentas e resultados). Quem chama guarda-as
    # no histórico, para o modelo ver o que foi feito.
    # =====================================================

    async def run_stream(
        self,
        message: str
    ) -> AsyncIterator[dict]:

        # Cópia local do histórico recente: as mensagens intermédias
        # (tool calls e resultados) são acrescentadas aqui.
        messages = self._recent_history()

        _debug(
            "HISTÓRICO",
            f"{len(messages)} mensagens enviadas ao modelo "
            f"({sum(1 for m in messages if m.get('role') == 'user')} "
            "pedidos)"
        )

        # Instruções permanentes do utilizador: vão no início, como
        # mensagem do sistema, em todos os pedidos. Não ficam no
        # histórico (ficam antes do ponto "base" abaixo).
        instructions = self._instruction_block()

        if instructions:

            _debug("INSTRUÇÕES ATIVAS", instructions)

            messages.insert(
                0,
                {"role": "system", "content": instructions}
            )

        # Tudo o que for acrescentado depois deste ponto é "rasto"
        base = len(messages)

        # Mensagens que ajudam o modelo neste pedido mas não devem
        # ficar no histórico (avisos do sistema e respostas rejeitadas)
        skip: set[int] = set()

        # Schemas das ferramentas e argumentos que cada uma aceita
        schemas = self.tool_manager.schemas()
        allowed = self._allowed_arguments(schemas)

        # Só se pode apagar se o utilizador pediu para apagar
        wants_delete = self._wants_delete(message)

        # Houve tentativas de apagar bloqueadas neste pedido?
        blocked = False
        blocked_label = ""
        nudged = False

        # Correções já feitas ao modelo neste pedido
        corrected: set[str] = set()

        # Foi guardada alguma memória com sucesso neste pedido?
        saved_ok = False

        # E foi guardada uma instrução permanente?
        saved_instruction = False

        # A ferramenta de memória foi usada neste pedido?
        used_memory = False

        used_tool = False

        # Quando o modelo repete uma ferramenta, a ronda seguinte
        # é feita sem ferramentas, para ele ter de responder.
        force_answer = False

        # Resultados já obtidos neste pedido (nome + argumentos)
        executed: dict[str, str] = {}

        for iteration in range(1, MAX_ITERATIONS + 1):

            _debug(f"ITERAÇÃO {iteration}")

            yield {
                "type": "status",
                "state": "thinking",
                "iteration": iteration,
            }

            tools = [] if force_answer else schemas

            content = ""
            tool_calls = []
            streamed = False

            async for chunk in self.llm.decide_stream(
                messages,
                tools
            ):

                if chunk["type"] == "token":

                    streamed = True

                    yield {"type": "token", "text": chunk["text"]}

                elif chunk["type"] == "final":

                    content = (chunk.get("content") or "").strip()
                    tool_calls = chunk.get("tool_calls") or []

            # -----------------------------------------
            # SEM TOOL CALLS -> RESPOSTA FINAL
            # -----------------------------------------

            if not tool_calls:

                # Rede de segurança: só se estiver ativa
                # e nenhuma tool foi usada neste pedido.
                if USE_FALLBACK and not used_tool:

                    fallback = self._fallback(message)

                    if fallback is not None:

                        yield {
                            "type": "done",
                            "response": fallback,
                            "trace": self._trace(messages, base, skip),
                        }
                        return

                if not content:
                    content = await self.llm.generate(messages)

                if not content:
                    content = "Não consegui gerar uma resposta."

                # O modelo escreveu os parâmetros em vez de chamar a
                # ferramenta, disse "não tenho" sem consultar a
                # memória, ou deixou por guardar uma regra permanente?
                # Corrige-se uma vez cada.
                kind = self._needs_correction(
                    message,
                    content,
                    used_memory,
                    saved_ok,
                    saved_instruction,
                )

                if (
                    kind
                    and kind not in corrected
                    and len(corrected) < MAX_CORRECTIONS
                ):

                    corrected.add(kind)

                    _debug(
                        "CORREÇÃO",
                        f"{kind}\nResposta rejeitada: {content}"
                    )

                    # O texto já foi enviado em streaming: apaga-se
                    if streamed:
                        yield {"type": "reset"}

                    rejected = {
                        "role": "assistant",
                        "content": content,
                    }

                    nudge = {
                        "role": "user",
                        "content": NUDGES[kind],
                    }

                    skip.add(id(rejected))
                    skip.add(id(nudge))

                    messages.append(rejected)
                    messages.append(nudge)

                    continue

                if not saved_ok and self._looks_leaked(content):

                    # Insistiu em "guardar" sem chamar a ferramenta:
                    # não se deixa passar uma confirmação falsa.
                    content = LEAK_FALLBACK

                elif (
                    "missed_instruction" in corrected
                    and not saved_instruction
                ):

                    # Foi avisado e a regra continua sem ficar guardada:
                    # o utilizador tem de saber que só vale agora.
                    content = f"{content}{INSTRUCTION_NOT_SAVED_NOTE}"

                yield {
                    "type": "done",
                    "response": self._honest(
                        content,
                        blocked,
                        blocked_label,
                        saved_ok,
                    ),
                    "trace": self._trace(messages, base, skip),
                }
                return

            # -----------------------------------------
            # HÁ TOOL CALLS -> EXECUTAR
            # -----------------------------------------

            # Se o modelo escreveu texto antes de pedir a tool,
            # esse texto era só uma pré-visualização.
            if streamed:
                yield {"type": "reset"}

            used_tool = True

            # Chamadas idênticas na mesma ronda contam como uma só
            parsed_calls = []
            batch_seen = set()

            for call in tool_calls:

                name, arguments = self._parse_tool_call(call)

                # Só ficam os argumentos que a ferramenta declara
                arguments = self._filter_arguments(
                    name,
                    arguments,
                    allowed
                )

                # As instruções guardam-se sempre na sua categoria,
                # com uma chave própria
                arguments = self._normalize_instruction(
                    name,
                    arguments
                )

                key = self._call_key(name, arguments)

                if key in batch_seen:
                    continue

                batch_seen.add(key)

                parsed_calls.append((name, arguments, key))

            # Apagar só com pedido explícito do utilizador.
            # As tentativas bloqueadas não são executadas, não
            # aparecem como cartão e não ficam no histórico.
            allowed_calls = []

            for name, arguments, key in parsed_calls:

                if self._is_delete(name, arguments) and not wants_delete:

                    _debug(
                        "DELETE BLOQUEADO",
                        f"Tool: {name}\nArguments: {arguments}\n"
                        "O utilizador não pediu para apagar."
                    )

                    blocked = True

                    if not blocked_label:
                        blocked_label = str(
                            arguments.get("key") or ""
                        ).strip()

                    continue

                allowed_calls.append((name, arguments, key))

            parsed_calls = allowed_calls

            # Todas as chamadas desta ronda foram bloqueadas
            if not parsed_calls:

                if nudged:

                    # Já foi avisado uma vez: agora tem de responder
                    force_answer = True

                else:

                    nudged = True

                    nudge = {
                        "role": "user",
                        "content": DELETE_NUDGE.format(
                            subject=(
                                f" '{blocked_label}'"
                                if blocked_label
                                else ""
                            )
                        ),
                    }

                    skip.add(id(nudge))

                    messages.append(nudge)

                continue

            # O modelo precisa de ver o seu próprio pedido
            # antes dos resultados.
            messages.append(
                {
                    "role": "assistant",
                    "content": content,
                    "tool_calls": [
                        {
                            "function": {
                                "name": name,
                                "arguments": arguments,
                            }
                        }
                        for name, arguments, _ in parsed_calls
                    ],
                }
            )

            for name, arguments, key in parsed_calls:

                # Ferramenta já executada com os mesmos argumentos:
                # não volta a correr, o modelo tem de usar o resultado.
                if key in executed:

                    _debug(
                        "TOOL REPETIDA (ignorada)",
                        f"Tool: {name}\nArguments: {arguments}"
                    )

                    force_answer = True

                    messages.append(
                        {
                            "role": "tool",
                            "tool_name": name,
                            "content": (
                                f"{executed[key]}\n"
                                "(Este resultado já foi obtido. Usa-o "
                                "para responder ao utilizador, sem "
                                "voltar a chamar a ferramenta.)"
                            ),
                        }
                    )

                    continue

                _debug(
                    "TOOL CALL",
                    f"Tool: {name}\nArguments: {arguments}"
                )

                yield {
                    "type": "tool_start",
                    "name": name,
                    "arguments": self._plain(arguments),
                }

                result, ok = self._execute_tool(
                    name,
                    arguments
                )

                executed[key] = result

                if name == "memory":

                    used_memory = True

                    if ok and result.startswith(SAVE_CONFIRMATION):

                        saved_ok = True

                        if is_instruction_category(
                            arguments.get("category")
                        ):
                            saved_instruction = True

                _debug("TOOL RESPONSE", result)

                yield {
                    "type": "tool_end",
                    "name": name,
                    "ok": ok,
                    "result": result,
                }

                messages.append(
                    {
                        "role": "tool",
                        "tool_name": name,
                        "content": result,
                    }
                )

        # -------------------------------------------------
        # LIMITE DE ITERAÇÕES ATINGIDO
        # -------------------------------------------------

        _debug("LIMITE DE ITERAÇÕES ATINGIDO")

        response = await self.llm.generate(messages)

        yield {
            "type": "done",
            "response": self._honest(
                response or "Não consegui concluir o pedido.",
                blocked,
                blocked_label,
                saved_ok,
            ),
            "trace": self._trace(messages, base, skip),
        }

    # =====================================================
    # AUXILIARES
    # =====================================================

    def _instruction_block(self) -> str:

        """
        Instruções permanentes guardadas na memória, em texto para o
        prompt. Se a memória falhar, o JARVIS continua sem elas.
        """

        getter = getattr(self.memory, "get_all_memories", None)

        if getter is None:
            return ""

        try:
            return build_instruction_block(getter())

        except Exception as error:

            _debug("ERRO NAS INSTRUÇÕES", str(error))

            return ""

    @staticmethod
    def _normalize_instruction(name, arguments: dict) -> dict:

        """
        Quando a chamada é para a categoria das instruções, garante a
        categoria certa (com acentos) e a chave com prefixo. Assim uma
        instrução nunca substitui um facto (por exemplo, o 'nome').
        """

        if name != "memory":
            return arguments

        if not is_instruction_category(arguments.get("category")):
            return arguments

        action = str(arguments.get("action", "")).strip().lower()

        if action not in ("save", "get", "delete"):
            return arguments

        fixed = dict(arguments)

        fixed["category"] = INSTRUCTIONS_CATEGORY

        if fixed.get("key"):
            fixed["key"] = instruction_key(fixed["key"])
        elif action == "save":
            fixed["key"] = instruction_key("geral")

        return fixed

    @staticmethod
    def _looks_leaked(content: str) -> bool:

        """A resposta tem parâmetros de ferramenta escritos como texto?"""

        return bool(_LEAKED_CALL.search(_plain_text(content)))

    @staticmethod
    def _needs_correction(
        message: str,
        content: str,
        used_memory: bool,
        saved_ok: bool,
        saved_instruction: bool = False
    ):

        """
        Devolve o tipo de correção a fazer ao modelo, ou None.

        leaked              escreveu "action = save..." em vez de chamar
                            a ferramenta (e nada foi guardado)
        missed_instruction  o utilizador deu uma regra permanente
                            ("a partir de agora...") e nada ficou guardado
                            na categoria das instruções
        skipped_memory      respondeu "não tenho" a uma pergunta sobre o
                            utilizador sem consultar a memória
        """

        if not saved_ok and Agent._looks_leaked(content):
            return "leaked"

        if not saved_instruction and looks_like_instruction(message):
            return "missed_instruction"

        if (
            not used_memory
            and _PERSONAL.search(_plain_text(message))
            and _NO_INFO.search(_plain_text(content))
        ):
            return "skipped_memory"

        return None

    @staticmethod
    def _honest(
        response: str,
        blocked: bool,
        label: str,
        saved_ok: bool
    ) -> str:

        """
        Se o modelo tentou apagar sem ser pedido e nada foi guardado
        a seguir, a resposta dele não é de confiança (costuma dizer
        "atualizei" sem ter atualizado). Diz-se a verdade.
        """

        if not blocked or saved_ok:
            return response

        subject = (
            label.replace("_", " ")
            if label
            else "essa informação"
        )

        return (
            f"Não alterei a memória: «{subject}» continua com o valor "
            "anterior. Se queres mudá-lo, diz-me outra vez o valor novo."
        )

    @staticmethod
    def _wants_delete(message: str) -> bool:

        """O utilizador pediu para esquecer ou apagar alguma coisa?"""

        text = _plain_text(message)

        # "Não te esqueças disto" é um pedido para guardar
        text = _NOT_DELETE.sub("", text)

        return bool(_DELETE_INTENT.search(text))

    @staticmethod
    def _is_delete(name, arguments) -> bool:

        """A chamada é um apagar da memória?"""

        if name != "memory" or not isinstance(arguments, Mapping):
            return False

        return str(arguments.get("action", "")).strip().lower() == "delete"

    @staticmethod
    def _trace(messages: list, base: int, skip: set[int]) -> list:

        """
        Mensagens acrescentadas durante este pedido, sem os avisos
        do sistema (que só serviam para corrigir o modelo).
        """

        return [
            dict(message)
            for message in messages[base:]
            if id(message) not in skip
        ]

    @staticmethod
    def _size(message: dict) -> int:

        """Tamanho aproximado de uma mensagem, em caracteres."""

        size = len(str(message.get("content") or ""))

        calls = message.get("tool_calls")

        if calls:

            size += len(
                json.dumps(calls, default=str, ensure_ascii=False)
            )

        return size

    def _recent_history(self) -> list:

        """
        Os pedidos mais recentes da conversa, inteiros: cada pedido é
        a pergunta do utilizador, as ferramentas usadas e a resposta.
        Nunca se parte um pedido a meio (um resultado de ferramenta
        sem a respetiva chamada confunde o modelo).

        Limites: MAX_HISTORY_TURNS pedidos e MAX_HISTORY_CHARS de texto.
        O pedido mais recente fica sempre, mesmo que seja grande.
        """

        turns: list[list[dict]] = []

        for message in self.memory.history():

            if message.get("role") == "user" or not turns:
                turns.append([])

            turns[-1].append(message)

        kept: list[list[dict]] = []
        size = 0

        for turn in reversed(turns):

            turn_size = sum(self._size(message) for message in turn)

            if kept and (
                len(kept) >= MAX_HISTORY_TURNS
                or size + turn_size > MAX_HISTORY_CHARS
            ):
                break

            kept.append(turn)
            size += turn_size

        kept.reverse()

        history = [message for turn in kept for message in turn]

        # Tem de começar numa mensagem do utilizador
        while history and history[0].get("role") != "user":
            history.pop(0)

        return history

    @staticmethod
    def _plain(arguments) -> dict:

        """Argumentos como dicionário simples (serializável em JSON)."""

        if isinstance(arguments, Mapping):
            return dict(arguments)

        return {}

    @staticmethod
    def _allowed_arguments(schemas: list) -> dict[str, set[str]]:

        """Nome da ferramenta -> nomes dos parâmetros que ela declara."""

        allowed = {}

        for schema in schemas:

            function = schema.get("function", {})

            name = function.get("name")

            properties = function.get("parameters", {}).get(
                "properties",
                {}
            )

            if name:
                allowed[name] = set(properties.keys())

        return allowed

    @classmethod
    def _filter_arguments(
        cls,
        name,
        arguments,
        allowed: dict[str, set[str]]
    ) -> dict:

        """
        Remove argumentos que a ferramenta não declara.
        Modelos pequenos às vezes inventam parâmetros.
        """

        plain = cls._plain(arguments)

        if name not in allowed:
            return plain

        return {
            key: value
            for key, value in plain.items()
            if key in allowed[name]
        }

    @classmethod
    def _call_key(cls, name, arguments) -> str:

        """
        Identificador de uma chamada: nome + argumentos.
        Os espaços em texto são ignorados ("25*8" == "25 * 8").
        """

        normalized = {
            key: "".join(value.split()) if isinstance(value, str) else value
            for key, value in cls._plain(arguments).items()
        }

        return (
            f"{name}:"
            f"{json.dumps(normalized, sort_keys=True, default=str, ensure_ascii=False)}"
        )

    @staticmethod
    def _parse_tool_call(tool_call):

        function = tool_call.get("function", {})

        name = function.get("name")
        arguments = function.get("arguments")

        # Algumas versões devolvem os argumentos como texto JSON
        if isinstance(arguments, str):

            try:
                arguments = json.loads(arguments)
            except json.JSONDecodeError:
                arguments = {}

        if arguments is None:
            arguments = {}

        return name, arguments

    def _execute_tool(
        self,
        name: str,
        arguments
    ) -> tuple[str, bool]:

        """
        Executa a tool e devolve (texto, correu_bem).
        Os erros também voltam ao modelo, para ele os poder
        explicar ou tentar outra abordagem.
        """

        try:
            result = self.tool_manager.execute(
                name,
                arguments
            )

        except Exception as error:

            return (
                f"Erro ao executar a ferramenta '{name}': {error}",
                False,
            )

        if result is None:

            return (
                f"A ferramenta '{name}' não existe "
                f"ou não devolveu resultado.",
                False,
            )

        return str(result), True

    def _fallback(self, message: str):

        """
        Fallback determinístico (comportamento antigo).
        Mantido apenas como rede de segurança.
        """

        for tool in self.tool_manager.tools:

            try:

                if tool.can_handle(message):

                    result = tool.execute(message)

                    if result is not None:
                        return str(result)

            except Exception as error:

                _debug(
                    "ERRO NO FALLBACK",
                    f"{tool.name}: {error}"
                )

        return None