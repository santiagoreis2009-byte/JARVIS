class ToolSchema:

    @staticmethod
    def from_tool(tool):

        # Ferramentas que declaram o seu próprio schema
        parameters = getattr(tool, "parameters", None)

        if parameters is not None:

            return {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": parameters,
                },
            }

        # =====================================================
        # CALCULATOR
        # =====================================================

        if tool.name == "calculator":

            return {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "expression": {
                                "type": "string",
                                "description": (
                                    "Expressão matemática exata "
                                    "a calcular. "
                                    "Exemplo: 25 * 8"
                                ),
                            }
                        },
                        "required": [
                            "expression"
                        ],
                    },
                },
            }

        # =====================================================
        # TIME (sem parâmetros)
        # =====================================================

        if tool.name == "time":

            return {
                "type": "function",
                "function": {
                    "name": "time",
                    "description": (
                        "Devolve a hora atual do computador. "
                        "Usa sempre que o utilizador perguntar "
                        "as horas."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {},
                    },
                },
            }

        # =====================================================
        # SYSTEM INFO (sem parâmetros)
        # =====================================================

        if tool.name == "system_info":

            return {
                "type": "function",
                "function": {
                    "name": "system_info",
                    "description": (
                        "Lê o estado atual do computador: utilização "
                        "do CPU, RAM, disco e GPU (utilização, VRAM e "
                        "temperatura da GPU). Usa quando o utilizador "
                        "perguntar pelo desempenho, pela memória RAM, "
                        "pelo espaço em disco, pela temperatura da GPU "
                        "ou pelo estado do computador."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {},
                    },
                },
            }

        # =====================================================
        # WEATHER
        # =====================================================

        if tool.name == "weather":

            return {
                "type": "function",
                "function": {
                    "name": "weather",
                    "description": (
                        "Consulta o tempo atual e a previsão dos próximos "
                        "dias. Usa quando o utilizador perguntar pelo "
                        "tempo, pela meteorologia, se vai chover, pelo "
                        "frio, pelo calor, pelo vento ou pela temperatura "
                        "no exterior."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "location": {
                                "type": "string",
                                "description": (
                                    "Cidade ou localidade (por exemplo: "
                                    "Leiria). Deixa vazio se o utilizador "
                                    "não indicar nenhuma: usa-se a "
                                    "localização guardada."
                                ),
                            }
                        },
                    },
                },
            }

        # =====================================================
        # KNOWLEDGE (Obsidian)
        # =====================================================

        if tool.name == "knowledge":

            return {
                "type": "function",
                "function": {
                    "name": "knowledge",
                    "description": (
                        "Base de conhecimento em notas Markdown "
                        "(Obsidian). Usa para guardar e consultar "
                        "conhecimento extenso: explicações, "
                        "documentação, conceitos, projetos e tecnologia. "
                        "NÃO uses para factos pessoais curtos do "
                        "utilizador (nome, gostos, hardware dele): esses "
                        "vão para a ferramenta memory."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "action": {
                                "type": "string",
                                "enum": [
                                    "save",
                                    "append",
                                    "read",
                                    "search",
                                    "list",
                                ],
                                "description": (
                                    "save: criar ou atualizar uma nota; "
                                    "append: acrescentar a uma nota; "
                                    "read: ler uma nota; "
                                    "search: pesquisar nas notas; "
                                    "list: listar notas recentes."
                                ),
                            },
                            "title": {
                                "type": "string",
                                "description": (
                                    "Título curto que nomeia o tema "
                                    "(ex.: Ollama), nunca uma pergunta. "
                                    "Em append e read, o título exato "
                                    "da nota existente."
                                ),
                            },
                            "content": {
                                "type": "string",
                                "description": (
                                    "Texto completo da nota (save e "
                                    "append), em Markdown."
                                ),
                            },
                            "query": {
                                "type": "string",
                                "description": "Texto a pesquisar (search).",
                            },
                            "category": {
                                "type": "string",
                                "description": (
                                    "Pasta: conhecimento, projetos, "
                                    "tecnologia ou conceitos. Opcional: "
                                    "se faltar, é escolhida pelo "
                                    "conteúdo."
                                ),
                            },
                            "tags": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "Etiquetas (opcional).",
                            },
                            "links": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": (
                                    "Títulos de outras notas a ligar "
                                    "(opcional)."
                                ),
                            },
                        },
                        "required": ["action"],
                    },
                },
            }

        # =====================================================
        # MEMORY
        # =====================================================

        if tool.name == "memory":

            return {
                "type": "function",
                "function": {
                    "name": "memory",
                    "description": (
                        "Gere a memória persistente de longo prazo "
                        "do utilizador. "
                        "Utiliza esta ferramenta para guardar "
                        "informações pessoais, preferências, "
                        "configurações, projetos, localização, "
                        "hobbies, objetivos, regras permanentes sobre "
                        "como deves falar com ele e outros dados que "
                        "possam ser úteis em conversas futuras. "
                        "Também pode consultar, pesquisar, listar "
                        "e apagar memórias."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {

                            # =================================
                            # ACTION
                            # =================================

                            "action": {
                                "type": "string",
                                "enum": [
                                    "save",
                                    "get",
                                    "search",
                                    "list",
                                    "delete"
                                ],
                                "description": (
                                    "Operação a executar na memória. "
                                    "save = guardar ou atualizar "
                                    "uma informação. "
                                    "get = consultar uma memória "
                                    "específica. "
                                    "search = pesquisar memórias "
                                    "relacionadas. "
                                    "list = listar todas as memórias. "
                                    "delete = apagar uma memória."
                                ),
                            },

                            # =================================
                            # KEY
                            # =================================

                            "key": {
                                "type": "string",
                                "description": (
                                    "Identificador curto, simples "
                                    "e descritivo da informação. "
                                    "Deve representar o que está "
                                    "a ser guardado. "
                                    "Exemplos: nome, gpu, cpu, "
                                    "ram, cor_favorita, bicicleta, "
                                    "morada, jogo_favorito."
                                ),
                            },

                            # =================================
                            # VALUE
                            # =================================

                            "value": {
                                "type": "string",
                                "description": (
                                    "Informação a guardar. Pode ser uma "
                                    "palavra ou uma frase curta, quando "
                                    "há mais do que um detalhe. "
                                    "Exemplo: se o utilizador disser "
                                    "'Tenho uma bicicleta chamada "
                                    "Thunder', o value deve ser "
                                    "'Thunder'."
                                ),
                            },

                            # =================================
                            # CATEGORY
                            # =================================

                            "category": {
                                "type": "string",
                                "description": (
                                    "Categoria curta e descritiva "
                                    "da memória. "
                                    "Escolhe a categoria mais "
                                    "adequada à informação. "
                                    "Não estás limitado a uma lista "
                                    "fixa de categorias. "
                                    "Exemplos: identidade, hardware, "
                                    "preferências, projetos, escola, "
                                    "localização, hobbies, família, "
                                    "jogos, filmes, objetivos, "
                                    "outros. "
                                    "Usa 'instruções' para regras "
                                    "permanentes sobre como deves "
                                    "falar ou comportar-te."
                                ),
                            },

                            # =================================
                            # QUERY
                            # =================================

                            "query": {
                                "type": "string",
                                "description": (
                                    "Termo ou conceito utilizado "
                                    "para pesquisar memórias "
                                    "existentes. "
                                    "Utilizado principalmente "
                                    "quando action=search."
                                ),
                            },
                        },

                        "required": [
                            "action"
                        ],
                    },
                },
            }

        # =====================================================
        # SCREEN ANALYZE (visão do ecrã)
        # =====================================================

        if tool.name == "screen_analyze":

            return {
                "type": "function",
                "function": {
                    "name": "screen_analyze",
                    "description": tool.description,
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "question": {
                                "type": "string",
                                "description": (
                                    "Pergunta concreta sobre o que está no "
                                    "ecrã, na língua do utilizador (por "
                                    "exemplo: Que erro aparece? Lê o texto "
                                    "da janela). Se o utilizador não fizer "
                                    "uma pergunta específica, deixa vazio "
                                    "para descrever o que está visível."
                                ),
                            }
                        },
                    },
                },
            }

        # =====================================================
        # OUTRAS TOOLS
        # =====================================================

        return {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": {
                    "type": "object",
                    "properties": {
                        "message": {
                            "type": "string",
                            "description": (
                                "Mensagem ou pedido do utilizador."
                            ),
                        }
                    },
                    "required": [
                        "message"
                    ],
                },
            },
        }