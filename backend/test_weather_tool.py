from app.tools.implementations.weather_tool import (
    FORECAST_URL, GEOCODING_URL, WeatherError, WeatherTool, clean_location,
)


def check(name, condition):
    print(("OK    " if condition else "FALHOU"), name)
    assert condition, name


# Respostas no formato descrito na documentação do Open-Meteo
GEO_LEIRIA = {"results": [{"id": 1, "name": "Leiria", "latitude": 39.74, "longitude": -8.8,
                           "country_code": "PT", "country": "Portugal", "admin1": "Leiria"}]}

FORECAST = {
    "latitude": 39.74, "longitude": -8.8, "timezone": "Europe/Lisbon",
    "current": {"time": "2026-12-13T14:00", "interval": 900, "temperature_2m": 14.4,
                "apparent_temperature": 12.2, "relative_humidity_2m": 78, "precipitation": 0.0,
                "weather_code": 2, "wind_speed_10m": 11.6},
    "daily": {"time": ["2026-12-13", "2026-12-14", "2026-12-15", "2026-12-16"],
              "weather_code": [2, 61, 63, 0],
              "temperature_2m_max": [16.1, 15.0, 14.2, 17.8],
              "temperature_2m_min": [8.4, 10.9, 11.0, 7.5],
              "precipitation_probability_max": [5, 80, 95, None]},
}


class FakeMemory:
    def __init__(self, rows):
        self.rows = rows
    def get_all_memories(self):
        return self.rows


class Net:
    """Rede falsa: regista os pedidos e devolve respostas guardadas."""
    def __init__(self, geo=GEO_LEIRIA, forecast=FORECAST):
        self.geo, self.forecast, self.calls = geo, forecast, []
    def __call__(self, url, params):
        self.calls.append((url, dict(params)))
        if url == GEOCODING_URL:
            return self.geo
        if url == FORECAST_URL:
            return self.forecast
        raise AssertionError(url)


# 1. Localidade indicada
net = Net()
text = WeatherTool(FakeMemory([]), fetch=net).execute({"location": "Leiria"})

check("1 procura a localidade", net.calls[0][0] == GEOCODING_URL and net.calls[0][1]["name"] == "Leiria")
check("1 pede em português", net.calls[0][1]["language"] == "pt")
check("1 usa as coordenadas encontradas", net.calls[1][1]["latitude"] == 39.74 and net.calls[1][1]["longitude"] == -8.8)
check("1 pede o fuso automático (obrigatório com 'daily')", net.calls[1][1]["timezone"] == "auto")
check("1 pede só variáveis que existem", "weather_code" in net.calls[1][1]["current"] and "precipitation_probability_max" in net.calls[1][1]["daily"])
check("1 título com país", text.startswith("Tempo em Leiria (Portugal)."))
check("1 tempo atual", "Agora: 14 °C (sensação de 12 °C), parcialmente nublado, vento de 12 km/h, humidade 78%, precipitação 0 mm." in text)
check("1 hoje", "- Hoje (domingo, 13 dez): parcialmente nublado, mínima 8 °C, máxima 16 °C, probabilidade de chuva 5%." in text)
check("1 amanhã", "- Amanhã (segunda-feira, 14 dez): chuva fraca" in text)
check("1 dia seguinte com nome do dia", "- terça-feira, 15 dez: chuva moderada" in text)
check("1 sem probabilidade quando falta", "quarta-feira, 16 dez: céu limpo, mínima 8 °C, máxima 18 °C." in text)
print("\n" + text + "\n")

# 2. Sem localidade: usa a da memória
for rows, expected in [
    ([("geral", "cidade", "Marinha Grande")], "Marinha Grande"),
    ([("geral", "morada", "Moro em Leiria")], "Leiria"),
    ([("geral", "Localização", "Moro em Marinha Grande")], "Marinha Grande"),
    ([("geral", "morada", "Leiria"), ("geral", "cidade", "Porto")], "Porto"),
]:
    net = Net()
    WeatherTool(FakeMemory(rows), fetch=net).execute({})
    check(f"2 localização da memória {expected!r}", net.calls[0][1]["name"] == expected)

net = Net()
text = WeatherTool(FakeMemory([("geral", "nome", "Santiago")]), fetch=net).execute({})
check("2 sem localização: pede a cidade, sem usar a rede", net.calls == [] and "Pergunta-lhe" in text)

text = WeatherTool(None, fetch=Net()).execute({"location": ""})
check("2 sem memória também não rebenta", "Pergunta-lhe" in text)

check("2 argumentos em texto usam a memória", Net().calls == [] and "Pergunta-lhe" in WeatherTool(FakeMemory([]), fetch=Net()).execute("tempo"))

# 3. A localidade guardada tem vírgulas: tenta o texto todo e depois só o início
class TwoStep(Net):
    def __call__(self, url, params):
        if url == GEOCODING_URL:
            self.calls.append((url, dict(params)))
            return {} if "," in params["name"] else self.geo
        return super().__call__(url, params)

net = TwoStep()
WeatherTool(FakeMemory([("geral", "cidade", "Marinha Grande, Leiria")]), fetch=net).execute({})
names = [c[1]["name"] for c in net.calls if c[0] == GEOCODING_URL]
check("3 tenta primeiro o texto todo", names == ["Marinha Grande, Leiria", "Marinha Grande"])

# 4. Erros: o modelo recebe uma mensagem clara, nunca uma exceção
text = WeatherTool(FakeMemory([]), fetch=Net(geo={})).execute({"location": "Xyzzy"})
check("4 localidade desconhecida", "Não encontrei a localidade «Xyzzy»" in text)

def offline(url, params):
    raise WeatherError("Não consegui ligar ao serviço do tempo. Confirma a ligação à Internet.")

text = WeatherTool(FakeMemory([]), fetch=offline).execute({"location": "Leiria"})
check("4 sem Internet", "Confirma a ligação à Internet" in text)

def broken(url, params):
    raise RuntimeError("boom")

text = WeatherTool(FakeMemory([]), fetch=broken).execute({"location": "Leiria"})
check("4 erro inesperado", text == "Não consegui obter o tempo: boom")

# 5. Respostas incompletas
partial = {"current": {"temperature_2m": 10}, "daily": {"time": ["2026-12-13"], "weather_code": [3]}}
text = WeatherTool(FakeMemory([]), fetch=Net(forecast=partial)).execute({"location": "Leiria"})
check("5 campos em falta ficam n/d", "10 °C (sensação de n/d)" in text and "mínima n/d" in text)

text = WeatherTool(FakeMemory([]), fetch=Net(forecast={})).execute({"location": "Leiria"})
check("5 sem dados", "não devolveu dados" in text)

text = WeatherTool(FakeMemory([]), fetch=Net(forecast={"current": {"weather_code": 7777}})).execute({"location": "Leiria"})
check("5 código desconhecido", "condições desconhecidas" in text)

# 6. Limpeza da localização
check("6 limpa 'moro em'", clean_location("Moro em Marinha Grande.") == "Marinha Grande")
check("6 limpa 'vivo no'", clean_location("vivo no Porto") == "Porto")
check("6 não mexe numa cidade", clean_location("  Lisboa ") == "Lisboa")

check("7 can_handle", WeatherTool().can_handle("vai chover amanhã?") and not WeatherTool().can_handle("que horas são"))

print("\nTodos os testes passaram.")