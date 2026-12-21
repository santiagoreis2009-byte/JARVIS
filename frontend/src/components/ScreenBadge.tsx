import "./ScreenVision.css";

import type { ScreenVisionController } from "../hooks/useScreenVision";

type ScreenBadgeProps = {
  screen: ScreenVisionController;
};

// Indicador fixo: aparece sempre que o ecrã está a ser partilhado,
// mesmo com os widgets escondidos ou no modo holo.
function ScreenBadge({ screen }: ScreenBadgeProps) {
  if (screen.phase !== "active") {
    return null;
  }

  return (
    <div className="screen-badge" role="status" aria-live="polite">
      <span className="screen-badge-dot" />

      <span>
        {screen.analyzing ? "A analisar o ecrã…" : "A partilhar o ecrã"}
      </span>

      <button
        type="button"
        className="screen-badge-stop"
        onClick={() => {
          void screen.stop();
        }}
      >
        Parar
      </button>
    </div>
  );
}

export default ScreenBadge;