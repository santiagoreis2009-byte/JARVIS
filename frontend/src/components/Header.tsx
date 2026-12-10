import StatusBar from "./StatusBar";
import type { BackendStatus, LlmStatus } from "../types";

type HeaderProps = {
  status: BackendStatus;
  llm: LlmStatus;
  isThinking: boolean;
};

function Header({ status, llm, isThinking }: HeaderProps) {
  return (
    <header className="header">
      <div className="brand-text">
        <h1 className="brand-title">Centro de comando</h1>
        <p className="brand-subtitle">Sessão local // Português (PT)</p>
      </div>

      <StatusBar status={status} llm={llm} isThinking={isThinking} />
    </header>
  );
}

export default Header;