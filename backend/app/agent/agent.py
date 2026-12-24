import json
import re
import unicodedata
import asyncio
from collections.abc import AsyncIterator, Mapping
from app.tools.permission import is_approval
from app.knowledge.context import build_knowledge
from app.agent.reflection import (
    CODE_FAILED,
    CODE_NOT_TESTED,
    CODE_NUDGE,
    CODE_OK,
    Reflection,
    missing_arguments,
)
from app.observability.tracing import span

from app.memory.instructions import (
    INSTRUCTIONS_CATEGORY,
    build_instruction_block,
    find_instruction_key,
    instruction_key,
    is_instruction_category,
    looks_like_instruction,
    resolve_instruction_key,
)

# Linha que o chat junta à mensagem quando há um anexo
_ATTACHMENT = re.compile(r"\[Ficheiro anexado: (.+)\]")

# Máximo de anexos por mensagem (igual ao do ChatInput.tsx)
MAX_ATTACHMENTS = 5

# Texto total dos anexos enviado ao modelo, repartido entre eles
# (o contexto é pequeno: ver NUM_CTX em llm/ollama.py)
ATTACHMENT_CHARS = 9000

# Ferramentas de perceção: demoram, por isso correm fora do ciclo principal
PERCEPTION_TOOLS = {"screen_analyze"}

# Ferramentas lentas (modelo de visão, rede): correm noutra thread
SLOW_TOOLS = PERCEPTION_TOOLS | {
    "web_search", "read_page", "github", "library_docs", "run_code",
    "document", "knowledge", "spotify",
}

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

# O utilizador pediu para esquecer/apagar e o modelo nem tentou
NUDGE_MISSED_DELETE = (
    "[Aviso do sistema] O utilizador pediu para esquecer ou apagar "
    "alguma coisa, mas não chamaste a ferramenta, por isso nada foi "
    "apagado. Se for uma informação ou uma regra da memória, chama agora "
    "a ferramenta memory com action=delete e a key certa (se não a "
    "souberes, usa primeiro action=search). Só dizes que apagaste depois "
    "de a ferramenta confirmar. Se o pedido não for sobre a memória, "
    "responde normalmente."
)

NUDGES = {
    "leaked": NUDGE_LEAKED,
    "skipped_memory": NUDGE_SKIPPED_MEMORY,
    "missed_instruction": NUDGE_MISSED_INSTRUCTION,
    "missed_delete": NUDGE_MISSED_DELETE,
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

# Juntada à resposta quando o modelo disse que apagou sem sequer tentar
DELETE_NOT_DONE_NOTE = "\n\n(Nota: não apaguei nada da memória.)"

# Confirmações que a ferramenta de memória devolve
SAVE_CONFIRMATION = "Memória guardada com sucesso"
DELETE_CONFIRMATION = "Memória apagada com sucesso"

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
    r"|\"name\"\s*:\s*\"(memory|calculator|time|system_info|weather|web_search|read_page|github|library_docs|run_code|reminder|document|open_app|spotify)\""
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


# O utilizador pediu código (e não apenas um resultado)?
_WANTS_CODE = re.compile(r"\b(codigo|script|programa|jogo|funcao)\b")


def _plain_text(text: str) -> str:

    """Minúsculas e sem acentos, para comparar texto."""

    text = unicodedata.normalize("NFD", str(text).lower())

    return "".join(
        char for char in text
        if unicodedata.category(char) != "Mn"
    )


class Agent:

    # Sem roteador, o modelo recebe todas as ferramentas
    router = None

    def __init__(
        self,
        tool_manager,
        llm,
        memory,
        router=None
    ):

        self.tool_manager = tool_manager
        self.llm = llm
        self.memory = memory
        self.router = router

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
        # Uma escrita à espera de confirmação? Só a mensagem seguinte
        # do utilizador a pode autorizar; o modelo não entra nisto.
        writer = self._pending_tool()
        approved = None

        if writer is not None:

            pending = writer.take_pending()

            # Resolver um problema: basta um "sim", e o agente continua
            if pending and pending.get("question"):

                if is_approval(_plain_text(message)):
                    approved = (writer, pending)

            elif pending and _plain_text(message).strip(" .!") == "confirmo":

                async for event in self._run_confirmed(writer, pending):
                    yield event

                return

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
        # Memória híbrida: regras SQLite/Obsidian e notas relevantes
        # Noutra thread: calcular o significado da pergunta demora
        knowledge, notes = await asyncio.to_thread(build_knowledge, message)

        if knowledge:

            _debug("CONHECIMENTO (OBSIDIAN)", knowledge)

            messages.insert(
                1 if instructions else 0,
                {"role": "system", "content": knowledge}
            )

            # Só se mostra o passo se houver mesmo notas relevantes
            # (o bloco traz sempre as regras da memória)
            if "\n### " in knowledge:

                yield {
                    "type": "tool_start",
                    "name": "context",
                    "arguments": {"notes": [hit.title for hit in notes]},
                }

                yield {
                    "type": "tool_end",
                    "name": "context",
                    "ok": True,
                    "result": "\n".join(
                        f"{hit.title} (encontrada por {hit.via})"
                        for hit in notes
                    ),
                }
        # Anexos: o texto vai já para o modelo, sem depender de ele
        # se lembrar de chamar a ferramenta document
        attached = self._has_attachment(message, messages)

        if attached:

            yield {
                "type": "tool_start",
                "name": "attachment",
                "arguments": {},
            }

        # Noutra thread: ler um PDF grande demora, e assim o aviso
        # chega ao ecrã antes de a leitura acabar
        with span("memory", "anexos") as step:

            attachment = await asyncio.to_thread(
                self._attachment_block,
                message,
                messages
            )

            step["files"] = _ATTACHMENT.findall(message)

        if attached:

            yield {
                "type": "tool_end",
                "name": "attachment",
                "ok": "Erro ao executar a ferramenta" not in attachment,
                "result": "",
            }

        if attachment:

            last = len(messages)

            if messages and messages[-1].get("role") == "user":
                last -= 1

            messages.insert(
                last,
                {"role": "system", "content": attachment}
            )

        # Tudo o que for acrescentado depois deste ponto é "rasto"
        base = len(messages)

        # Mensagens que ajudam o modelo neste pedido mas não devem
        # ficar no histórico (avisos do sistema e respostas rejeitadas)
        skip: set[int] = set()

        # Schemas das ferramentas e argumentos que cada uma aceita
        all_schemas = self.tool_manager.schemas()
        allowed = self._allowed_arguments(all_schemas)
        schemas = all_schemas

        # Só as ferramentas que interessam a este pedido
        if self.router is not None:
            with span("router", "ferramentas") as step:

                schemas = await asyncio.to_thread(
                    self.router.select,
                    message,
                    messages,
                    self.tool_manager.tools,
                    all_schemas,
                )

                step["tools"] = [s["function"]["name"] for s in schemas]
                step["available"] = len(all_schemas)

        # Depois de uma correção ou falha, o modelo recebe todas
        widen = False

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

        # O modelo tentou apagar da memória? E conseguiu?
        delete_attempted = False
        deleted_ok = False

        used_tool = False

        # Falhas de ferramentas e de código neste pedido
        reflection = Reflection()
        verified: set[str] = set()

        # Quando o modelo repete uma ferramenta, a ronda seguinte
        # é feita sem ferramentas, para ele ter de responder.
        force_answer = False

        # Resultados já obtidos neste pedido (nome + argumentos)
        executed: dict[str, str] = {}

        # Último código corrido neste pedido: (linguagem, código)
        ran_code: tuple[str, str] | None = None

        if approved is not None:

            tool, pending = approved
            used_tool = True
            arguments = pending["arguments"]
            ran_code = self._code_of(tool.name, arguments) or ran_code

            yield {
                "type": "tool_start",
                "name": tool.name,
                "arguments": self._plain(arguments),
            }

            try:
                result = await asyncio.to_thread(
                    tool.run_confirmed,
                    pending,
                    "sempre" in _plain_text(message),
                )
                ok = True

            except Exception as error:
                result, ok = str(error), False

            yield {
                "type": "tool_end",
                "name": tool.name,
                "ok": self._succeeded(tool.name, arguments, result, ok),
                "result": result,
            }

            messages.append(
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {"function": {"name": tool.name, "arguments": arguments}}
                    ],
                }
            )
            messages.append(
                {"role": "tool", "tool_name": tool.name, "content": result}
            )

            # Pode surgir um segundo problema: volta a perguntar
            if getattr(tool, "pending", None) is not None:

                yield {
                    "type": "done",
                    "response": tool.pending["question"],
                    "options": tool.pending["options"],
                    "trace": self._trace(messages, base, skip),
                }
                return

        for iteration in range(1, MAX_ITERATIONS + 1):

            _debug(f"ITERAÇÃO {iteration}")

            yield {
                "type": "status",
                "state": "thinking",
                "iteration": iteration,
            }

            if widen or corrected:
                schemas = all_schemas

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
                    wants_delete,
                    delete_attempted,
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

                if (
                    "missed_delete" in corrected
                    and not delete_attempted
                ):

                    # Foi avisado e continua sem tentar apagar: se a
                    # resposta diz "feito", o utilizador tem de saber.
                    content = f"{content}{DELETE_NOT_DONE_NOTE}"

                # Antes de entregar código, testa-o na sandbox
                # Depois de um "sim", o pedido de código está mais atrás:
                # ter corrido código neste pedido chega para testar
                found = self._code_to_test(
                    message, content, verified, ran_code is not None
                )

                if found is not None:

                    language, code, tool = found

                    if reflection.untestable(language, code):

                        content += CODE_NOT_TESTED.format(
                            reason="precisa de ecrã, rede ou não termina sozinho."
                        )

                    else:

                        arguments = reflection.arguments_for(language, code)

                        yield {
                            "type": "tool_start",
                            "name": "run_code",
                            "arguments": arguments,
                        }

                        result, tested = await asyncio.to_thread(
                            self._test_code, tool, arguments
                        )
                        passed = result.startswith("SUCESSO")

                        yield {
                            "type": "tool_end",
                            "name": "run_code",
                            "ok": passed,
                            "result": result,
                        }

                        if passed:

                            content += CODE_OK

                        elif not tested:

                            content += CODE_NOT_TESTED.format(reason=result)

                        elif (
                            iteration < MAX_ITERATIONS
                            and reflection.retry_code()
                        ):

                            if streamed:
                                yield {"type": "reset"}

                            rejected = {"role": "assistant", "content": content}
                            nudge = {
                                "role": "user",
                                "content": CODE_NUDGE.format(error=result[-800:]),
                            }

                            skip.update((id(rejected), id(nudge)))
                            messages.extend((rejected, nudge))

                            continue

                        else:

                            content += CODE_FAILED.format(error=result[-400:])

                if not tool_calls and ran_code and found is None:
                    content = self._with_code(
                        content,
                        ran_code,
                        [m for m in messages if id(m) not in skip],
                    )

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

            # Erros desta ronda, para o modelo corrigir
            hints = []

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

                missing = missing_arguments(all_schemas, name, arguments)
                run = True

                if reflection.exhausted(name):

                    result, ok, run = (
                        f"A ferramenta {name} já não é executada neste pedido: "
                        "falhou demasiadas vezes."
                    ), False, False

                elif missing:

                    result, ok, run = (
                        "Faltam parâmetros obrigatórios: " + ", ".join(missing)
                    ), False, False

                if run:

                    if name in SLOW_TOOLS:

                        result, ok = await asyncio.to_thread(
                            self._execute_tool,
                            name,
                            arguments
                        )

                    else:

                        result, ok = self._execute_tool(
                            name,
                            arguments
                        )

                executed[key] = result
                ran_code = self._code_of(name, arguments) or ran_code

                if name == "memory":

                    used_memory = True

                    if self._is_delete(name, arguments):

                        delete_attempted = True

                        if ok and result.startswith(DELETE_CONFIRMATION):
                            deleted_ok = True

                    if ok and result.startswith(SAVE_CONFIRMATION):

                        saved_ok = True

                        if is_instruction_category(
                            arguments.get("category")
                        ):
                            saved_instruction = True

                # Erro verdadeiro (não um "não encontrei"): volta ao modelo
                errored = not ok or (
                    name == "run_code" and result.startswith("FALHOU")
                )

                if errored:
                    hints.append(reflection.tool_failed(name, result))

                elif name == "run_code" and result.startswith("SUCESSO"):
                    verified.add(str(arguments.get("code") or "").strip())

                # O cartão só diz "feito" se a ferramenta o confirmou
                ok = self._succeeded(name, arguments, result, ok)
                widen = widen or not ok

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

            # O utilizador tem de ver exatamente o que vai ser feito:
            # a pergunta é escrita pela ferramenta, não pelo modelo.
            writer = self._pending_tool()

            if writer is not None:

                preview = writer.pending.get("question") or next(
                    m["content"] for m in reversed(messages)
                    if m.get("tool_name") == writer.name
                    and "confirmo" in m["content"]
                )

                yield {
                    "type": "done",
                    "response": preview,
                    "options": writer.pending.get("options", []),
                    "trace": self._trace(messages, base, skip),
                }
                return

            if hints:

                nudge = {"role": "user", "content": "\n\n".join(hints)}
                skip.add(id(nudge))
                messages.append(nudge)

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

    @staticmethod
    def _code_of(name, arguments) -> tuple[str, str] | None:

        code = arguments.get("code") if name == "run_code" else None

        if not isinstance(code, str) or not code.strip():
            return None

        return str(arguments.get("language") or "python"), code.strip()

    def _code_to_test(
        self, message: str, content: str, verified: set, ran: bool = False
    ):

        """(linguagem, código, ferramenta) se houver código por testar."""

        if not ran and not _WANTS_CODE.search(_plain_text(message)):
            return None

        tool = next(
            (
                t for t in getattr(self.tool_manager, "tools", [])
                if t.name == "run_code"
            ),
            None,
        )
        found = Reflection.code_in(content)

        if tool is None or found is None or found[1] in verified:
            return None

        return found[0], found[1], tool

    @staticmethod
    def _test_code(tool, arguments: dict) -> tuple[str, bool]:

        """Devolve (resultado, foi_testado). Nunca pede autorizações."""

        try:
            result = str(tool.execute(arguments))
        except Exception as error:  # noqa: BLE001
            return str(error), False

        # Docker parado, imagem ou biblioteca em falta: fica por testar
        if getattr(tool, "pending", None) is not None:
            tool.take_pending()

            return result, False

        return result, result.startswith(("SUCESSO", "FALHOU"))

    @staticmethod
    def _with_code(content: str, ran_code, messages: list) -> str:

        """Quem pede código tem de o ver, mesmo que o modelo o omita."""

        asked = [
            _plain_text(m.get("content") or "")
            for m in messages
            if m.get("role") == "user"
        ][-3:]

        if "```" in content or not any(map(_WANTS_CODE.search, asked)):
            return content

        language, code = ran_code

        return f"{content}\n\n```{language}\n{code}\n```"

    def _pending_tool(self):

        """A ferramenta com uma escrita à espera de confirmação."""

        for tool in getattr(self.tool_manager, "tools", []):

            if getattr(tool, "pending", None) is not None:
                return tool

        return None

    async def _run_confirmed(self, tool, pending) -> AsyncIterator[dict]:

        """Executa a escrita que o utilizador acabou de confirmar."""

        arguments = {"action": pending["name"]}

        yield {"type": "tool_start", "name": tool.name, "arguments": arguments}

        try:
            result = await asyncio.to_thread(tool.run_confirmed, pending)
            ok = True
            response = f"Feito no GitHub.\n\n```\n{result}\n```"

        except Exception as error:
            result, ok = str(error), False
            response = f"Não foi possível concluir: {error}"

        yield {"type": "tool_end", "name": tool.name, "ok": ok, "result": result}

        yield {"type": "done", "response": response, "trace": []}

    @staticmethod
    def _has_attachment(message: str, history: list) -> bool:

        """Há algum ficheiro anexado nesta conversa?"""

        return bool(_ATTACHMENT.search(message)) or any(
            _ATTACHMENT.search(str(item.get("content") or ""))
            for item in history
            if item.get("role") == "user"
        )

    def _attachment_block(self, message: str, history: list) -> str:

        """Texto do anexo mais recente desta conversa (ou vazio)."""

        texts = [message] + [
            str(m.get("content") or "")
            for m in reversed(history)
            if m.get("role") == "user"
        ]

        for text in texts:

            names = _ATTACHMENT.findall(text)

            if not names:
                continue

            # Sem repetidos, pela ordem em que foram anexados
            names = list(dict.fromkeys(name.strip() for name in names))
            ignored = names[MAX_ATTACHMENTS:]
            names = names[:MAX_ATTACHMENTS]

            share = ATTACHMENT_CHARS // len(names)
            blocks = []

            for name in names:

                result, ok = self._execute_tool(
                    "document",
                    {"action": "read", "name": name}
                )

                if ok:
                    result = self._shorten_attachment(result, share)

                blocks.append(result)

            notice = ""

            if ignored:

                notice = (
                    f"Só podes analisar {MAX_ATTACHMENTS} anexos por "
                    "mensagem. Começa a resposta por avisar que estes "
                    f"ficheiros NÃO foram lidos: {', '.join(ignored)}.\n\n"
                )

            return (
                "O utilizador anexou ficheiros. O conteúdo está abaixo: "
                "responde com base em todos e nunca digas que não tens "
                "acesso. Se houver mais partes ou texto cortado, lê com a "
                "ferramenta document.\n\n"
                + notice
                + "\n\n".join(blocks)
            )

        return ""

    @staticmethod
    def _shorten_attachment(result: str, limit: int) -> str:

        """Corta o texto de um anexo, mantendo o cabeçalho."""

        header, separator, text = result.partition("\n\n")

        if len(text) <= limit:
            return result

        return (
            header + separator + text[:limit]
            + "\n[...texto cortado: lê a parte 1 com a ferramenta document]"
        )

    def _memories(self) -> list:

        """
        Memórias guardadas (categoria, chave, valor). Se a memória
        falhar, devolve uma lista vazia e o JARVIS continua sem elas.
        """

        getter = getattr(self.memory, "get_all_memories", None)

        if getter is None:
            return []

        try:
            return list(getter())

        except Exception as error:

            _debug("ERRO NA MEMÓRIA", str(error))

            return []

    def _instruction_block(self) -> str:

        """Instruções permanentes guardadas, em texto para o prompt."""

        with span("memory", "sqlite") as step:

            memories = self._memories()

            step["instructions"] = [
                key for category, key, _ in memories
                if is_instruction_category(category)
            ]

        return build_instruction_block(memories)

    def _normalize_instruction(self, name, arguments: dict) -> dict:

        """
        Mantém as instruções arrumadas:

        - ao guardar, garante a categoria certa (com acentos) e a chave
          com prefixo, para uma instrução nunca substituir um facto
          (por exemplo, o 'nome');
        - ao consultar ou apagar, acha a instrução pelo nome que o modelo
          usou ("tratamento", "regra do tratamento"...), mesmo que ele não
          indique a categoria, a não ser que exista um facto com esse nome.
        """

        if name != "memory":
            return arguments

        action = str(arguments.get("action", "")).strip().lower()

        if action not in ("save", "get", "delete"):
            return arguments

        key = arguments.get("key")

        # Chamada para a categoria das instruções
        if is_instruction_category(arguments.get("category")):

            fixed = dict(arguments)

            fixed["category"] = INSTRUCTIONS_CATEGORY

            if key:

                found = (
                    find_instruction_key(self._memories(), key)
                    if action != "save"
                    else None
                )

                fixed["key"] = found or instruction_key(key)

            elif action == "save":

                fixed["key"] = instruction_key("geral")

            return fixed

        # Consultar ou apagar sem indicar a categoria das instruções
        if action in ("get", "delete") and key:

            found = resolve_instruction_key(self._memories(), key)

            if found:

                fixed = dict(arguments)

                fixed["category"] = INSTRUCTIONS_CATEGORY
                fixed["key"] = found

                return fixed

        return arguments

    @staticmethod
    def _succeeded(name, arguments, result: str, ok: bool) -> bool:

        """
        A ferramenta fez mesmo o que foi pedido? ("ok" só quer dizer que
        não houve erro: apagar uma memória que não existe devolve texto,
        mas não apagou nada.)
        """

        if not ok:
            return False

        # Código que falhou não pode aparecer como "feito"
        if name == "run_code":
            return result.startswith("SUCESSO")

        if name != "memory" or not isinstance(arguments, Mapping):
            return True

        action = str(arguments.get("action", "")).strip().lower()

        if action == "save":
            return result.startswith(SAVE_CONFIRMATION)

        if action == "delete":
            return result.startswith(DELETE_CONFIRMATION)

        return True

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
        saved_instruction: bool = False,
        wants_delete: bool = False,
        delete_attempted: bool = False
    ):

        """
        Devolve o tipo de correção a fazer ao modelo, ou None.

        leaked              escreveu "action = save..." em vez de chamar
                            a ferramenta (e nada foi guardado)
        missed_instruction  o utilizador deu uma regra permanente
                            ("a partir de agora...") e nada ficou guardado
                            na categoria das instruções
        missed_delete       o utilizador pediu para esquecer/apagar e o
                            modelo nem chamou a ferramenta
        skipped_memory      respondeu "não tenho" a uma pergunta sobre o
                            utilizador sem consultar a memória
        """

        if not saved_ok and Agent._looks_leaked(content):
            return "leaked"

        if not saved_instruction and looks_like_instruction(message):
            return "missed_instruction"

        if wants_delete and not delete_attempted:
            return "missed_delete"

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
            key: (
                "".join(value.split())
                # No código os espaços contam (indentação)
                if isinstance(value, str) and key != "code"
                else value
            )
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