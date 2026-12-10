import re
import unicodedata

from app.tools.base_tool import BaseTool


def _norm(text) -> str:

    """
    Normaliza texto para comparação: minúsculas, sem acentos e com
    espaços tratados como underscore ("Preferências" == "preferencias",
    "animal favorito" == "animal_favorito").
    """

    text = str(text).strip().lower()

    text = unicodedata.normalize("NFD", text)

    text = "".join(
        char for char in text
        if unicodedata.category(char) != "Mn"
    )

    return text.replace(" ", "_")


def _words(text) -> list[str]:

    """
    Palavras de um texto, em minúsculas e sem acentos. O "_" separa
    palavras: "cor_quarto" -> ["cor", "quarto"].
    """

    text = unicodedata.normalize("NFD", str(text).lower())

    text = "".join(
        char for char in text
        if unicodedata.category(char) != "Mn"
    )

    return re.findall(r"[a-z0-9]+", text)


# Palavras que não ajudam a encontrar uma memória
_STOPWORDS = {
    "de", "do", "da", "dos", "das", "o", "a", "os", "as",
    "um", "uma", "meu", "minha", "meus", "minhas",
    "teu", "tua", "e", "em", "no", "na", "nos", "nas",
    "que", "qual", "como", "se", "chama", "ao", "por",
    "para", "com", "sobre", "mim", "me",
}


class MemoryTool(BaseTool):

    name = "memory"

    description = (
        "Gere a memória persistente de longo prazo do utilizador. "
        "Pode guardar, consultar, pesquisar, listar, atualizar "
        "e apagar informações relevantes para conversas futuras."
    )

    keywords = [

        # =================================================
        # MEMÓRIA / GUARDAR
        # =================================================

        "guardar",
        "guarda",
        "memoriza",
        "memorizar",
        "lembra",
        "lembrar",
        "recorda",
        "recordar",
        "memória",

        # =================================================
        # APAGAR
        # =================================================

        "apaga",
        "apagar",
        "esquece",
        "esquecer",

        # =================================================
        # CONSULTAS GERAIS
        # =================================================

        "o que sabes sobre mim",
        "o que te lembras",
        "o que te lembras sobre mim",
        "informações sobre mim",
        "que informações tens sobre mim",
        "o que tens guardado sobre mim",

        # =================================================
        # CONSULTAS ESPECÍFICAS
        # =================================================

        "qual é a minha",
        "qual a minha",
        "qual é o meu",
        "qual o meu",
        "como me chamo",
        "onde moro",
        "onde vivo",

        # =================================================
        # HARDWARE
        # =================================================

        "gpu",
        "placa gráfica",
        "placa de vídeo",
        "cpu",
        "processador",
        "ram",
        "computador",
        "pc",

        # =================================================
        # PREFERÊNCIAS
        # =================================================

        "preferência",
        "preferências",
        "favorita",
        "favorito",
        "preferida",
        "preferido",
        "idioma",
    ]

    def __init__(self, memory):

        self.memory = memory

    # =====================================================
    # TOOL RELEVANCE
    # =====================================================

    def can_handle(self, message: str) -> bool:

        if not isinstance(message, str):
            return False

        message_lower = message.lower()

        return any(
            keyword in message_lower
            for keyword in self.keywords
        )

    # =====================================================
    # EXECUTE
    # =====================================================

    def execute(self, arguments):

        # =================================================
        # ARGUMENTOS ESTRUTURADOS DO LLM
        # =================================================

        if isinstance(arguments, dict):

            return self._execute_action(
                action=arguments.get("action"),
                key=arguments.get("key"),
                value=arguments.get("value"),
                category=arguments.get("category"),
                query=arguments.get("query"),
            )

        # =================================================
        # TEXTO NORMAL
        # =================================================

        if isinstance(arguments, str):

            return self._execute_text(arguments)

        return None

    # =====================================================
    # PROCURAR UMA MEMÓRIA
    #
    # O LLM nem sempre acerta na categoria (ex.: envia "geral"
    # quando a memória está em "preferências"). Por isso a
    # procura é tolerante: primeiro na categoria indicada
    # (sem acentos nem maiúsculas) e, se não houver, em todas.
    #
    # Devolve (matches, exact_category), onde matches é uma lista
    # de (category, key, value) e exact_category indica se a
    # categoria pedida foi mesmo encontrada.
    # =====================================================

    def _find(self, key, category=None):

        wanted_key = _norm(key)

        all_matches = [
            (stored_category, stored_key, stored_value)
            for stored_category, stored_key, stored_value
            in self.memory.get_all_memories()
            if _norm(stored_key) == wanted_key
        ]

        if category:

            wanted_category = _norm(category)

            in_category = [
                match for match in all_matches
                if _norm(match[0]) == wanted_category
            ]

            if in_category:
                return in_category, True

            return all_matches, False

        return all_matches, False

    # =====================================================
    # PESQUISA POR PALAVRAS
    #
    # Ignora acentos, maiúsculas, "_" e palavras vazias
    # ("do", "meu"...). Todas as palavras relevantes da pesquisa
    # têm de aparecer na categoria, na chave ou no valor:
    #   "cor do quarto"  -> encontra  cor_quarto
    #   "amigo favorito" -> encontra  amigo_favorito
    # Não há correspondências aproximadas: é preferível não
    # encontrar nada a devolver uma memória que não é a pedida.
    # =====================================================

    def _search(self, query):

        words = _words(query)

        significant = [
            word for word in words
            if word not in _STOPWORDS
        ] or words

        if not significant:
            return []

        results = []
        seen = set()

        for category, key, value in self.memory.get_all_memories():

            haystack = " ".join(
                _words(f"{category} {key} {value}")
            )

            if not all(word in haystack for word in significant):
                continue

            identifier = (
                category.lower(),
                key.lower(),
                value.lower(),
            )

            if identifier in seen:
                continue

            seen.add(identifier)

            results.append((category, key, value))

        return results

    @staticmethod
    def _format_results(query, results):

        lines = [
            f"Memórias relacionadas com '{query}':"
        ]

        for category, key, value in results:

            lines.append(
                f"[{category}] "
                f"{key} = {value}"
            )

        return "\n".join(lines)

    # =====================================================
    # ONDE GUARDAR UMA MEMÓRIA
    #
    # Evita desarrumação: reaproveita a grafia da categoria e da
    # chave que já existem (sem acentos nem maiúsculas) e, se a
    # chave já existir noutra categoria, atualiza essa em vez de
    # criar uma segunda memória.
    #
    # Devolve (key, category).
    # =====================================================

    def _resolve_target(self, key, category=None):

        memories = self.memory.get_all_memories()

        clean_key = str(key).strip().lower().replace(" ", "_")

        wanted_key = _norm(clean_key)

        # Grafia da chave que já está guardada (se existir)
        for _, stored_key, _ in memories:

            if _norm(stored_key) == wanted_key:

                clean_key = stored_key
                break

        # Categorias em que esta chave já existe
        key_categories = sorted({
            stored_category
            for stored_category, stored_key, _ in memories
            if _norm(stored_key) == wanted_key
        })

        # Categorias existentes, pela forma normalizada
        known = {}

        for stored_category, _, _ in memories:

            known.setdefault(_norm(stored_category), stored_category)

        # Sem categoria indicada: onde a chave já está, ou "geral"
        if not category or not str(category).strip():

            if key_categories:
                return clean_key, key_categories[0]

            return clean_key, known.get("geral", "geral")

        requested = known.get(
            _norm(category),
            str(category).strip().lower()
        )

        # A chave já existe na categoria pedida
        if requested in key_categories:
            return clean_key, requested

        # A chave existe só noutra categoria: atualiza essa
        if len(key_categories) == 1:
            return clean_key, key_categories[0]

        return clean_key, requested

    # =====================================================
    # AÇÕES ESTRUTURADAS
    # =====================================================

    def _execute_action(
        self,
        action=None,
        key=None,
        value=None,
        category=None,
        query=None,
    ):

        if not action:
            return None

        action = str(action).strip().lower()

        # =================================================
        # SAVE
        # =================================================

        if action == "save":

            if (
                not key
                or not value
                or not str(key).strip()
                or not str(value).strip()
            ):

                return (
                    "Não foi possível guardar a memória: "
                    "faltam key ou value."
                )

            value = str(value).strip()

            key, category = self._resolve_target(
                key,
                category,
            )

            try:

                self.memory.save_memory(
                    key,
                    value,
                    category,
                )

                # -----------------------------------------
                # CONFIRMAR QUE FOI REALMENTE GUARDADA
                # -----------------------------------------

                saved_value = self.memory.get_memory(
                    key,
                    category,
                )

                if saved_value == value:

                    return (
                        "Memória guardada com sucesso: "
                        f"{key} = {value} "
                        f"[{category}]"
                    )

                return (
                    "A memória foi enviada para gravação, "
                    "mas não foi possível confirmar o valor."
                )

            except Exception as exc:

                return (
                    "Não foi possível guardar "
                    f"a memória: {exc}"
                )

        # =================================================
        # GET
        # =================================================

        if action == "get":

            if not key:

                return (
                    "É necessário indicar "
                    "a memória a consultar."
                )

            key = str(key).strip().lower()

            matches, _ = self._find(key, category)

            if not matches:

                # A chave exata não existe: tenta uma procura por
                # palavras (o modelo nem sempre acerta na chave).
                related = self._search(key)

                if related:

                    return self._format_results(key, related)

                return (
                    f"Não encontrei nenhuma memória "
                    f"com a chave '{key}'."
                )

            if len(matches) == 1:

                return f"{key} = {matches[0][2]}"

            # Mesma chave em várias categorias
            lines = [
                f"{key} = {stored_value} [{stored_category}]"
                for stored_category, _, stored_value in matches
            ]

            return "\n".join(lines)

        # =================================================
        # SEARCH
        # =================================================

        if action == "search":

            if not query:

                return (
                    "É necessário indicar "
                    "o que deve ser pesquisado."
                )

            return self._search_memories(
                str(query)
            )

        # =================================================
        # LIST
        # =================================================

        if action == "list":

            return self._list_memories()

        # =================================================
        # DELETE
        # =================================================

        if action == "delete":

            if not key:

                return (
                    "É necessário indicar "
                    "a memória a apagar."
                )

            key = str(key).strip().lower()

            # -----------------------------------------
            # CONFIRMAR QUE EXISTE
            # -----------------------------------------

            matches, exact = self._find(key, category)

            if not matches:

                return (
                    f"Não encontrei a memória "
                    f"'{key}' para apagar."
                )

            # Várias categorias e nenhuma coincide com a indicada:
            # não se apaga nada às cegas.
            if len(matches) > 1 and not exact:

                categories = ", ".join(
                    sorted({match[0] for match in matches})
                )

                return (
                    f"A memória '{key}' existe em várias "
                    f"categorias ({categories}). "
                    "Indica qual deve ser apagada."
                )

            # -----------------------------------------
            # APAGAR (na categoria exata onde existe)
            # -----------------------------------------

            target_category = matches[0][0]
            target_key = matches[0][1]

            self.memory.delete_memory(
                target_key,
                target_category,
            )

            # -----------------------------------------
            # CONFIRMAR ELIMINAÇÃO
            # -----------------------------------------

            deleted = self.memory.get_memory(
                target_key,
                target_category,
            )

            if deleted is None:

                return (
                    "Memória apagada com sucesso: "
                    f"{key}"
                )

            return (
                "Não foi possível confirmar "
                f"a eliminação da memória '{key}'."
            )

        # =================================================
        # AÇÃO DESCONHECIDA
        # =================================================

        return (
            "Ação de memória desconhecida: "
            f"{action}"
        )

    # =====================================================
    # TEXTO NORMAL
    # =====================================================

    def _execute_text(self, message: str):

        message_lower = (
            message
            .lower()
            .strip()
        )

        # =================================================
        # LISTAR TODA A MEMÓRIA
        # =================================================

        if (
            "o que sabes sobre mim" in message_lower
            or "o que te lembras sobre mim" in message_lower
            or "que informações tens sobre mim" in message_lower
            or "o que tens guardado sobre mim" in message_lower
        ):

            return self._list_memories()

        # =================================================
        # NOME
        # =================================================

        if (
            "qual é o meu nome" in message_lower
            or "qual o meu nome" in message_lower
            or "como me chamo" in message_lower
            or "lembras-te do meu nome" in message_lower
        ):

            value = self.memory.get_memory(
                "nome",
                "identidade",
            )

            if value is None:

                value = self.memory.get_memory(
                    "nome"
                )

            if value:

                return (
                    f"O teu nome é {value}."
                )

            return (
                "Ainda não sei o teu nome."
            )

        # =================================================
        # GPU
        # =================================================

        if (
            "qual é a minha gpu" in message_lower
            or "qual a minha gpu" in message_lower
            or "qual é a minha placa gráfica" in message_lower
            or "qual a minha placa gráfica" in message_lower
            or "qual é a minha placa de vídeo" in message_lower
            or "qual a minha placa de vídeo" in message_lower
        ):

            value = self.memory.get_memory(
                "gpu",
                "hardware",
            )

            if value:

                return f"gpu = {value}"

            return (
                "Ainda não tenho a tua GPU guardada."
            )

        # =================================================
        # CPU
        # =================================================

        if (
            "qual é o meu cpu" in message_lower
            or "qual o meu cpu" in message_lower
            or "qual é a minha cpu" in message_lower
            or "qual a minha cpu" in message_lower
            or "qual é o meu processador" in message_lower
            or "qual o meu processador" in message_lower
        ):

            value = self.memory.get_memory(
                "cpu",
                "hardware",
            )

            if value:

                return f"cpu = {value}"

            return (
                "Ainda não tenho o teu CPU guardado."
            )

        # =================================================
        # RAM
        # =================================================

        if (
            "qual é a minha ram" in message_lower
            or "qual a minha ram" in message_lower
            or "quanta ram tenho" in message_lower
            or "quanto de ram tenho" in message_lower
        ):

            value = self.memory.get_memory(
                "ram",
                "hardware",
            )

            if value:

                return f"RAM = {value}"

            return (
                "Ainda não tenho a tua RAM guardada."
            )

        # =================================================
        # COR FAVORITA
        # =================================================

        if (
            "qual é a minha cor favorita" in message_lower
            or "qual a minha cor favorita" in message_lower
            or "qual é a minha cor preferida" in message_lower
            or "qual a minha cor preferida" in message_lower
        ):

            value = self.memory.get_memory(
                "cor_favorita",
                "preferências",
            )

            if value is None:

                value = self.memory.get_memory(
                    "cor_favorita"
                )

            if value:

                return (
                    f"A tua cor favorita é {value}."
                )

            return (
                "Ainda não tenho a tua "
                "cor favorita guardada."
            )

        # =================================================
        # ANIMAL FAVORITO
        # =================================================

        if (
            "qual é o meu animal favorito" in message_lower
            or "qual o meu animal favorito" in message_lower
            or "qual é o meu animal preferido" in message_lower
            or "qual o meu animal preferido" in message_lower
        ):

            value = self.memory.get_memory(
                "animal_favorito"
            )

            if value:

                return (
                    f"O teu animal favorito é {value}."
                )

            return (
                "Ainda não tenho o teu "
                "animal favorito guardado."
            )

        # =================================================
        # JOGO FAVORITO
        # =================================================

        if (
            "qual é o meu jogo favorito" in message_lower
            or "qual o meu jogo favorito" in message_lower
            or "qual é o meu jogo preferido" in message_lower
            or "qual o meu jogo preferido" in message_lower
        ):

            value = self.memory.get_memory(
                "jogo_favorito"
            )

            if value:

                return (
                    f"O teu jogo favorito é {value}."
                )

            return (
                "Ainda não tenho o teu "
                "jogo favorito guardado."
            )

        # =================================================
        # MORADA
        # =================================================

        if (
            "onde moro" in message_lower
            or "onde vivo" in message_lower
            or "qual é a minha morada" in message_lower
            or "qual a minha morada" in message_lower
        ):

            value = self.memory.get_memory(
                "morada"
            )

            if value:

                return f"Moras em {value}."

            return (
                "Ainda não tenho a tua "
                "morada guardada."
            )

        # =================================================
        # IDIOMA
        # =================================================

        if (
            "qual é o meu idioma" in message_lower
            or "qual o meu idioma" in message_lower
            or "que idioma prefiro" in message_lower
        ):

            value = self.memory.get_memory(
                "idioma",
                "preferências",
            )

            if value:

                return (
                    f"O teu idioma preferido é {value}."
                )

            return (
                "Ainda não tenho o teu "
                "idioma preferido guardado."
            )

        return None

    # =====================================================
    # LISTAR MEMÓRIAS
    # =====================================================

    def _list_memories(self):

        memories = (
            self.memory.get_all_memories()
        )

        if not memories:

            return (
                "Ainda não tenho informações "
                "guardadas sobre ti."
            )

        categories = {}

        for category, key, value in memories:

            if category not in categories:

                categories[category] = []

            categories[category].append(
                (key, value)
            )

        lines = [
            "Estas são as informações que tenho guardadas:"
        ]

        for category, items in categories.items():

            lines.append(
                f"\n[{category.upper()}]"
            )

            # -----------------------------------------
            # Evitar duplicados
            # -----------------------------------------

            seen = set()

            for key, value in items:

                identifier = (
                    key.lower(),
                    value.lower(),
                )

                if identifier in seen:
                    continue

                seen.add(identifier)

                lines.append(
                    f"{key} = {value}"
                )

        return "\n".join(lines)

    # =====================================================
    # PESQUISAR MEMÓRIAS
    # =====================================================

    def _search_memories(
        self,
        query: str,
    ):

        query = (
            str(query)
            .strip()
        )

        if not query:

            return (
                "A pesquisa está vazia."
            )

        results = self._search(query)

        if not results:

            return (
                f"Não encontrei memórias "
                f"relacionadas com '{query}'."
            )

        return self._format_results(query, results)