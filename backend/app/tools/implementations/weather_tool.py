import re
import unicodedata
from collections.abc import Callable, Mapping
from datetime import date

from app.tools.base_tool import BaseTool


# =========================================================
# CONFIGURAÇÃO
#
# Fonte: Open-Meteo (https://open-meteo.com). Não precisa de chave e é
# gratuita para uso não comercial. O nome da localidade é enviado ao
# serviço para o procurar; mais nada sobre o utilizador.
# =========================================================

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

# Tempo máximo à espera de cada pedido
TIMEOUT_SECONDS = 6.0

# Dias de previsão (o dia de hoje conta)
FORECAST_DAYS = 4

# Chaves da memória onde pode estar a localidade do utilizador
LOCATION_KEYS = (
    "localizacao",
    "cidade",
    "morada",
    "terra",
    "local",
    "concelho",
    "residencia",
)

# Códigos WMO usados pelo Open-Meteo, em português de Portugal
WEATHER_CODES = {
    0: "céu limpo",
    1: "céu pouco nublado",
    2: "parcialmente nublado",
    3: "céu nublado",
    45: "nevoeiro",
    48: "nevoeiro com geada",
    51: "chuvisco fraco",
    53: "chuvisco moderado",
    55: "chuvisco forte",
    56: "chuvisco gelado fraco",
    57: "chuvisco gelado forte",
    61: "chuva fraca",
    63: "chuva moderada",
    65: "chuva forte",
    66: "chuva gelada fraca",
    67: "chuva gelada forte",
    71: "neve fraca",
    73: "neve moderada",
    75: "neve forte",
    77: "grãos de neve",
    80: "aguaceiros fracos",
    81: "aguaceiros moderados",
    82: "aguaceiros fortes",
    85: "aguaceiros de neve fracos",
    86: "aguaceiros de neve fortes",
    95: "trovoada",
    96: "trovoada com granizo",
    97: "trovoada forte",
    99: "trovoada com granizo forte",
}

WEEKDAYS = [
    "segunda-feira",
    "terça-feira",
    "quarta-feira",
    "quinta-feira",
    "sexta-feira",
    "sábado",
    "domingo",
]

MONTHS = [
    "jan",
    "fev",
    "mar",
    "abr",
    "mai",
    "jun",
    "jul",
    "ago",
    "set",
    "out",
    "nov",
    "dez",
]


class WeatherError(Exception):

    """Erro com uma mensagem já pensada para o modelo e para o utilizador."""


def _plain(text) -> str:

    """Minúsculas, sem acentos e com espaços como underscore."""

    text = unicodedata.normalize("NFD", str(text).strip().lower())

    text = "".join(char for char in text if unicodedata.category(char) != "Mn")

    return text.replace(" ", "_")


def clean_location(value) -> str:

    """
    "Moro em Marinha Grande" -> "Marinha Grande".
    A localidade guardada na memória pode ser uma frase.
    """

    text = " ".join(str(value).split())

    text = re.sub(
        r"^(moro|vivo|resido|estou|fico|sou)\s+(de|em|no|na|nos|nas)\s+",
        "",
        text,
        flags=re.IGNORECASE,
    )

    return text.strip(" .")


def default_fetch(url: str, params: dict) -> dict:

    """Pedido HTTP real. Só aqui é que se usa a rede."""

    import httpx

    try:
        response = httpx.get(url, params=params, timeout=TIMEOUT_SECONDS)

    except httpx.TimeoutException as error:

        raise WeatherError(
            "O serviço do tempo demorou demasiado a responder."
        ) from error

    except httpx.HTTPError as error:

        raise WeatherError(
            "Não consegui ligar ao serviço do tempo. "
            "Confirma a ligação à Internet."
        ) from error

    if response.status_code != 200:

        reason = ""

        try:
            reason = str(response.json().get("reason", ""))
        except ValueError:
            pass

        raise WeatherError(
            f"O serviço do tempo devolveu um erro ({response.status_code}). "
            f"{reason}".strip()
        )

    return response.json()


def _number(value, unit: str = "") -> str:

    """Número arredondado, ou 'n/d' se faltar."""

    if value is None:
        return "n/d"

    try:
        return f"{round(float(value))}{unit}"
    except (TypeError, ValueError):
        return "n/d"


def _at(values, index):

    """values[index], ou None se a lista for mais curta."""

    if isinstance(values, list) and 0 <= index < len(values):
        return values[index]

    return None


def _condition(code) -> str:

    try:
        return WEATHER_CODES.get(int(code), "condições desconhecidas")
    except (TypeError, ValueError):
        return "condições desconhecidas"


def _day_label(index: int, iso: str) -> str:

    try:
        day = date.fromisoformat(iso)
    except (TypeError, ValueError):
        return str(iso)

    base = f"{WEEKDAYS[day.weekday()]}, {day.day} {MONTHS[day.month - 1]}"

    if index == 0:
        return f"Hoje ({base})"

    if index == 1:
        return f"Amanhã ({base})"

    return base


class WeatherTool(BaseTool):

    name = "weather"

    description = (
        "Consulta o tempo atual e a previsão dos próximos dias "
        "numa localidade."
    )

    # Só usadas pelo fallback antigo (desligado por defeito)
    keywords = [
        "meteorologia",
        "previsão do tempo",
        "que tempo",
        "vai chover",
        "tempo em",
        "tempo amanhã",
        "tempo hoje",
    ]

    def __init__(
        self,
        memory=None,
        fetch: Callable[[str, dict], dict] | None = None,
    ):

        self.memory = memory

        # Injetável: nos testes não se usa a rede
        self._fetch = fetch or default_fetch

    # =====================================================
    # TOOL RELEVANCE
    # =====================================================

    def can_handle(self, message: str) -> bool:

        if not isinstance(message, str):
            return False

        text = message.lower()

        return any(keyword in text for keyword in self.keywords)

    # =====================================================
    # EXECUTE
    # =====================================================

    def execute(self, arguments):

        location = ""

        if isinstance(arguments, Mapping):
            location = str(arguments.get("location") or "").strip()

        try:
            return self._report(location)

        except WeatherError as error:
            return str(error)

        except Exception as error:
            return f"Não consegui obter o tempo: {error}"

    # =====================================================
    # RELATÓRIO
    # =====================================================

    def _report(self, location: str) -> str:

        if not location:

            location = self._default_location()

            if not location:

                return (
                    "Não sei onde o utilizador mora. Pergunta-lhe em que "
                    "cidade quer saber o tempo (ou pede-lhe para dizer "
                    "'moro em ...' para ficar guardado)."
                )

        place = self._geocode(location)

        data = self._fetch(
            FORECAST_URL,
            {
                "latitude": place["latitude"],
                "longitude": place["longitude"],
                "current": (
                    "temperature_2m,apparent_temperature,"
                    "relative_humidity_2m,precipitation,"
                    "weather_code,wind_speed_10m"
                ),
                "daily": (
                    "weather_code,temperature_2m_max,"
                    "temperature_2m_min,precipitation_probability_max"
                ),
                "timezone": "auto",
                "forecast_days": FORECAST_DAYS,
            },
        )

        return self.describe(place, data)

    def _default_location(self) -> str:

        """Localidade guardada na memória (cidade, morada...)."""

        if self.memory is None:
            return ""

        try:
            memories = self.memory.get_all_memories()
        except Exception:
            return ""

        by_key = {}

        for _category, key, value in memories:
            by_key.setdefault(_plain(key), str(value))

        for wanted in LOCATION_KEYS:

            if wanted in by_key:

                text = clean_location(by_key[wanted])

                if text:
                    return text

        return ""

    def _geocode(self, name: str) -> dict:

        # Primeiro o texto todo; se não houver resultado, só o que vem
        # antes da primeira vírgula ("Marinha Grande, Leiria" -> "Marinha Grande")
        candidates = []

        for candidate in (name, name.split(",")[0].strip()):

            if len(candidate) >= 2 and candidate not in candidates:
                candidates.append(candidate)

        for candidate in candidates:

            data = self._fetch(
                GEOCODING_URL,
                {
                    "name": candidate,
                    "count": 1,
                    "language": "pt",
                    "format": "json",
                },
            )

            results = data.get("results") or []

            if results:

                first = results[0]

                return {
                    "name": first.get("name") or candidate,
                    "country": first.get("country") or "",
                    "latitude": first["latitude"],
                    "longitude": first["longitude"],
                }

        raise WeatherError(
            f"Não encontrei a localidade «{name}». Pede ao utilizador "
            "para confirmar o nome da cidade."
        )

    # =====================================================
    # TEXTO PARA O ASSISTENTE
    # =====================================================

    @staticmethod
    def describe(place: dict, data: dict) -> str:

        title = place["name"]

        if place.get("country"):
            title += f" ({place['country']})"

        lines = [f"Tempo em {title}."]

        current = data.get("current") or {}

        if current:

            parts = [
                f"{_number(current.get('temperature_2m'), ' °C')}"
                f" (sensação de {_number(current.get('apparent_temperature'), ' °C')})",
                _condition(current.get("weather_code")),
                f"vento de {_number(current.get('wind_speed_10m'), ' km/h')}",
                f"humidade {_number(current.get('relative_humidity_2m'), '%')}",
                f"precipitação {_number(current.get('precipitation'), ' mm')}",
            ]

            lines.append("Agora: " + ", ".join(parts) + ".")

        daily = data.get("daily") or {}

        days = daily.get("time") or []

        if days:

            lines.append("Previsão:")

            for index, iso in enumerate(days):

                parts = [
                    _condition(_at(daily.get("weather_code"), index)),
                    f"mínima {_number(_at(daily.get('temperature_2m_min'), index), ' °C')}",
                    f"máxima {_number(_at(daily.get('temperature_2m_max'), index), ' °C')}",
                ]

                rain = _at(daily.get("precipitation_probability_max"), index)

                if rain is not None:
                    parts.append(f"probabilidade de chuva {_number(rain, '%')}")

                lines.append(f"- {_day_label(index, iso)}: " + ", ".join(parts) + ".")

        if len(lines) == 1:
            lines.append("O serviço não devolveu dados do tempo.")

        return "\n".join(lines)