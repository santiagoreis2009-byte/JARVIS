"""
Roteamento de ferramentas (Tool RAG): em cada pedido, o modelo recebe só
as ferramentas que fazem sentido, escolhidas pelo significado com o mesmo
modelo de embeddings das notas.

Uma ferramenta é enviada se: for essencial, aparecer pelo nome no pedido,
tiver sido usada há pouco, ou estiver entre as mais parecidas. Se o modelo
de embeddings falhar ou nada for parecido, vão todas (como antes).

.env / variáveis de ambiente (opcionais):
    JARVIS_TOOL_ROUTER   0 desliga (envia sempre todas)
    JARVIS_TOOL_TOP_K    máximo escolhido pelo significado (por defeito: 5)
    JARVIS_TOOL_RATIO    fração da melhor pontuação que é preciso atingir
                         (por defeito: 0.5; mais alto = menos ferramentas)
    JARVIS_TOOL_MIN      semelhança mínima de confiança (por defeito: 0.25)

Ver o que seria escolhido (na pasta backend):
    python -m app.tools.router "vai chover amanhã?"
"""

import re
import sys
import time

from app.knowledge.semantic import (
    INDEX_TIMEOUT,
    QUERY_TIMEOUT,
    _prompts,
    _unit,
    ollama_embed,
)
from app.tools.implementations.web_search_tool import read_setting

TOP_K = 5
# Vão sempre as duas melhores, para o caso de a primeira falhar
AT_LEAST = 2
RATIO = 0.5
# Empates com a última escolhida também entram
NEAR = 0.03
MINIMUM = 0.25
# Com poucas ferramentas não compensa escolher
ROUTE_ABOVE = 7
RETRY_SECONDS = 60
# A memória e as notas fazem falta em quase tudo
ESSENTIAL = {"memory", "knowledge"}

# Frases de exemplo das ferramentas atuais. Uma ferramenta nova traz as
# suas no atributo "examples" (ver implementations/_template_tool.py).
EXAMPLES = {
    "time": ["que horas são", "que dia é hoje"],
    "memory": ["lembra-te que gosto de café", "o que sabes sobre mim"],
    "calculator": ["quanto é 25 vezes 8", "calcula 15% de 80"],
    "system_info": ["como está a RAM e a GPU", "o computador está lento"],
    "weather": ["vai chover amanhã", "preciso de casaco"],
    "knowledge": ["cria uma nota sobre Docker", "o que dizem as minhas notas"],
    "web_search": ["pesquisa na Internet", "notícias de hoje"],
    "read_page": ["abre este link e resume", "lê esta página https://"],
    "github": ["mostra os issues do repositório", "abre um pull request"],
    "library_docs": ["como se usa o FastAPI", "documentação do React"],
    "run_code": ["corre este código Python", "testa este script"],
    "reminder": ["lembra-me às 18h", "avisa-me amanhã de manhã"],
    "document": ["resume o PDF", "lê o meu documento"],
    "open_app": ["abre o Spotify", "inicia o Chrome"],
    "screen_analyze": ["o que está no meu ecrã", "que erro aparece aqui"],
}


def _number(name: str, default):
    try:
        return type(default)(read_setting(name) or default)
    except ValueError:
        return default


def examples_of(tool) -> list[str]:
    return list(getattr(tool, "examples", None) or EXAMPLES.get(tool.name, []))


class ToolRouter:

    def __init__(self, embed=ollama_embed):
        self.embed = embed
        # texto -> vetor: uma ferramenta nova ou alterada é calculada sozinha
        self._cache: dict = {}
        self._failed_at = 0.0

    def _cards(self, tools, schemas) -> list[tuple[str, str, str]]:
        """(ferramenta, texto a indexar, título)."""

        described = {
            s["function"]["name"]: s["function"]["description"] for s in schemas
        }
        cards = []

        for tool in tools:
            name = tool.name
            texts = [described.get(name, tool.description), *examples_of(tool)]
            cards += [(name, text, name) for text in texts if text]

        return cards

    def index(self, tools, schemas) -> list:
        cards = self._cards(tools, schemas)
        missing = [(title, text) for _, text, title in cards
                   if (title, text) not in self._cache]

        if missing:
            vectors = self.embed(_prompts(missing, False), INDEX_TIMEOUT)

            for key, vector in zip(missing, vectors):
                self._cache[key] = _unit(vector)

        return cards

    def scores(self, query: str, tools, schemas) -> list[tuple[float, str]]:
        """A melhor semelhança de cada ferramenta, da maior para a menor."""

        cards = self.index(tools, schemas)
        wanted = _unit(self.embed(_prompts([("", query)], True), QUERY_TIMEOUT)[0])
        best: dict[str, float] = {}

        for name, text, title in cards:
            score = sum(a * b for a, b in zip(wanted, self._cache[(title, text)]))
            best[name] = max(score, best.get(name, -1.0))

        return sorted(((s, n) for n, s in best.items()), reverse=True)

    @staticmethod
    def _recent_tools(messages) -> set[str]:
        """Ferramentas das duas últimas trocas, para o "e amanhã?"."""

        found, users = set(), 0

        for message in reversed(messages):
            for call in message.get("tool_calls") or []:
                found.add(call["function"]["name"])

            if message.get("role") == "user":
                users += 1

                if users == 3:
                    break

        return found

    def select(self, message: str, messages: list, tools, schemas) -> list:
        """Os schemas a enviar, pela ordem original (ajuda a cache do Ollama)."""

        if (
            read_setting("JARVIS_TOOL_ROUTER") == "0"
            or len(schemas) <= ROUTE_ABOVE
            or time.time() - self._failed_at < RETRY_SECONDS
        ):
            return schemas

        # Um pedido muito curto só se percebe com o anterior
        query = message

        if len(message) < 30:
            previous = [
                m["content"] for m in messages
                if m.get("role") == "user" and m.get("content") != message
            ]
            query = f"{previous[-1][-200:]}\n{message}" if previous else message

        try:
            ranked = self.scores(query, tools, schemas)
        except Exception as error:  # noqa: BLE001
            self._failed_at = time.time()
            print(f"[ferramentas] sem roteamento, vão todas: {error}")
            return schemas

        text = f" {message.lower()} "
        named = {
            tool.name for tool in tools
            if any(
                re.search(rf"(?<!\w){re.escape(word.lower())}(?!\w)", text)
                for word in [tool.name, *(tool.keywords or [])]
            )
        }

        if not named and (not ranked or ranked[0][0] < _number("JARVIS_TOOL_MIN", MINIMUM)):
            return schemas

        top = max(1, _number("JARVIS_TOOL_TOP_K", TOP_K))
        # Uma vencedora clara leva poucas; pontuações próximas levam mais
        cut = ranked[0][0] * _number("JARVIS_TOOL_RATIO", RATIO)
        chosen = {
            name for position, (score, name) in enumerate(ranked[:top])
            if position < AT_LEAST or score >= cut
        }
        last = min(score for score, name in ranked if name in chosen)
        chosen |= {
            name for score, name in ranked
            if score >= max(cut, last - NEAR)
        }

        chosen |= named | ESSENTIAL | self._recent_tools(messages)
        chosen |= {t.name for t in tools if getattr(t, "always", False)}

        selected = [s for s in schemas if s["function"]["name"] in chosen]

        print(
            f"[ferramentas] {len(selected)} de {len(schemas)}: "
            + ", ".join(s["function"]["name"] for s in selected)
        )

        return selected

    def warm_up(self, tools, schemas) -> None:
        try:
            self.index(tools, schemas)
        except Exception as error:  # noqa: BLE001
            print(f"[ferramentas] índice não preparado: {error}")


router = ToolRouter()


if __name__ == "__main__":
    from app.memory.conversation_memory import ConversationMemory
    from app.tools.tool_manager import ToolManager

    manager = ToolManager(ConversationMemory())
    question = " ".join(sys.argv[1:])
    ranked = router.scores(question, manager.tools, manager.schemas())

    for score, name in ranked:
        print(f"{score:.3f}  {name}")

    chosen = router.select(question, [], manager.tools, manager.schemas())
    print("Enviadas:", ", ".join(s["function"]["name"] for s in chosen))