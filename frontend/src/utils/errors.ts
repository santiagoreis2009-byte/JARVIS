// Texto do erro quando um pedido falha antes de o servidor responder.
// Um TypeError do fetch quer dizer que não houve ligação.
export function describeFailure(error: unknown): string {
  if (error instanceof TypeError) {
    return "Não consegui ligar ao backend. Confirma que o servidor está a correr.";
  }

  if (error instanceof Error) {
    return error.message;
  }

  return "Erro desconhecido.";
}