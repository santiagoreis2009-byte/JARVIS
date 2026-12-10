class ToolSchema:

    @staticmethod
    def from_tool(tool):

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
                        "temperatura). Usa quando o utilizador "
                        "perguntar pelo desempenho, pela memória RAM, "
                        "pelo espaço em disco, pela temperatura ou pelo "
                        "estado do computador."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {},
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
                        "hobbies, objetivos e outros dados que "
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
                                    "Valor concreto da informação "
                                    "a guardar. "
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
                                    "outros."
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