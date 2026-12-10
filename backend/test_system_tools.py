from app.tools.implementations.system_info_tool import SystemInfoTool
from app.tools.system_tools import SystemTools, parse_gpu_line


def check(name, condition):
    print(("OK    " if condition else "FALHOU"), name)
    assert condition, name


# 1. Leitura do nvidia-smi (texto de exemplo, sem precisar de GPU)
gpu = parse_gpu_line("NVIDIA GeForce GTX 1650, 12, 1100, 4096, 45")

check("1 nome", gpu["name"] == "NVIDIA GeForce GTX 1650")
check("1 utilização", gpu["percent"] == 12)
check("1 VRAM usada em GB", gpu["vram_used_gb"] == round(1100 / 1024, 1))
check("1 VRAM total em GB", gpu["vram_total_gb"] == 4.0)
check("1 temperatura", gpu["temperature"] == 45)

na = parse_gpu_line("NVIDIA GeForce GTX 1650, [N/A], 1100, 4096, [N/A]")

check("2 valores em falta ficam a None", na["percent"] is None and na["temperature"] is None)
check("2 o resto continua a ler-se", na["vram_total_gb"] == 4.0)

check("3 nome com vírgulas", parse_gpu_line("NVIDIA, Inc. Card, 5, 100, 200, 30")["name"] == "NVIDIA, Inc. Card")
check("3 linha vazia", parse_gpu_line("") is None)
check("3 linha curta", parse_gpu_line("a, b") is None)

# 2. Leitura real do computador
metrics = SystemTools.get_metrics()

print("\nLeitura real:", metrics, "\n")

check("4 CPU entre 0 e 100", 0 <= metrics["cpu"]["percent"] <= 100)
check("4 threads", metrics["cpu"]["threads"] >= 1)
check("4 RAM total positiva", metrics["ram"]["total_gb"] > 0)
check("4 RAM usada <= total", metrics["ram"]["used_gb"] <= metrics["ram"]["total_gb"])
check("4 disco lido", metrics["disk"] is not None and metrics["disk"]["total_gb"] > 0)
check("4 cache de 2 segundos", SystemTools.get_metrics() is SystemTools.get_metrics())

# 3. Texto para o assistente
text = SystemTools.describe(metrics)

print(text, "\n")

check("5 fala do CPU e da RAM", "CPU:" in text and "RAM:" in text)
check("5 avisa que não há temperatura do CPU", "Temperatura do CPU: indisponível" in text)

fake = {
    "cpu": {"percent": 23.4, "threads": 12},
    "ram": {"percent": 66.0, "used_gb": 5.1, "total_gb": 7.7},
    "disk": None,
    "gpu": None,
}

fake_text = SystemTools.describe(fake)

check("6 números com vírgula", "5,1 GB" in fake_text and "7,7 GB" in fake_text)
check("6 sem GPU diz que não leu", "não consegui ler" in fake_text)

# 4. A ferramenta
tool = SystemInfoTool()

for arguments in ({}, {"message": "qualquer coisa"}, "texto"):
    result = tool.execute(arguments)
    check(f"7 devolve texto com {arguments!r}", isinstance(result, str) and "CPU" in result)

print("\nTodos os testes passaram.")