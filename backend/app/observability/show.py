"""Mostra os últimos pedidos sem Docker: python -m app.observability.show [n]"""

import json
import sys

from app.observability.tracing import LOG_FILE


def main() -> None:
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 5

    if not LOG_FILE.exists():
        print("Ainda não há registos.")
        return

    for line in LOG_FILE.read_text(encoding="utf-8").splitlines()[-count:]:
        record = json.loads(line)
        print(f"\n{record['time']}  {record['status']}  {record['ms']:.0f} ms")
        if record.get("input"):
            print(f"  pedido: {record['input'][:100]!r}")
        if record.get("route"):
            print(f"  roteador: {record['route']}")
        if record.get("prompt_tokens"):
            print(f"  tokens de prompt: {record['prompt_tokens']}")
        for step in record["steps"]:
            extra = step.get("model") or step.get("action") or ""
            for key in ("instructions", "notes", "files", "tools"):
                if step.get(key):
                    extra += f" {key}={step[key]}"
            print(f"  {step['ms']:>9.0f} ms  {step['kind']:<6} {step['name']} {extra}")


if __name__ == "__main__":
    main()
