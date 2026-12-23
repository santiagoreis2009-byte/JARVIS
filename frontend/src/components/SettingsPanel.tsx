import { useEffect, useState } from "react";

import "./MemoryPanel.css";
import "./SettingsPanel.css";
import {
  DEFAULT_SHORTCUTS,
  SHORTCUT_LABELS,
  comboFrom,
  updateSettings,
  useSettings,
  type Settings,
  type ShortcutId,
} from "../settings";
import {
  fetchSystemSettings,
  saveSystemSettings,
  type SystemSettings,
} from "../services/settings";
import { describeFailure } from "../utils/errors";
import { desktop } from "../desktop";

function SettingsPanel() {
  const settings = useSettings();
  const [system, setSystem] = useState<SystemSettings | null>(null);
  const [error, setError] = useState("");
  const [recording, setRecording] = useState<ShortcutId | null>(null);

  const [orbOn, setOrbOn] = useState(true);

  useEffect(() => {
    void desktop?.orbEnabled().then(setOrbOn);
  }, []);

  useEffect(() => {
    fetchSystemSettings()
      .then(setSystem)
      .catch((reason: unknown) => setError(describeFailure(reason)));
  }, []);

  async function change(changes: { model?: string; autostart?: boolean }) {
    setError("");

    try {
      setSystem(await saveSystemSettings(changes));
    } catch (reason) {
      setError(describeFailure(reason));
    }
  }

  async function setNotifications(on: boolean) {
    updateSettings({ notifications: on });

    if (on && "Notification" in window) {
      if ((await Notification.requestPermission()) === "denied") {
        setError("O browser está a bloquear as notificações deste site.");
      }
    }
  }

  function record(id: ShortcutId, event: React.KeyboardEvent) {
    if (event.key === "Tab") return;

    event.preventDefault();
    event.stopPropagation();

    if (event.key === "Escape") {
      setRecording(null);
      return;
    }

    const combo = comboFrom(event.nativeEvent);

    if (!combo) return;

    const taken = Object.entries(settings.shortcuts).find(
      ([other, value]) => other !== id && value === combo,
    );

    if (taken) {
      setError(
        `${combo} já é usado em "${SHORTCUT_LABELS[taken[0] as ShortcutId]}".`,
      );
      return;
    }

    setError("");
    setRecording(null);
    updateSettings({ shortcuts: { ...settings.shortcuts, [id]: combo } });
  }

  function toggle(label: string, checked: boolean, set: (on: boolean) => void) {
    return (
      <label className="settings-row">
        <span>{label}</span>
        <input
          type="checkbox"
          checked={checked}
          onChange={(event) => set(event.target.checked)}
        />
      </label>
    );
  }

  function slider(label: string, key: "rate" | "volume", min: number) {
    const max = key === "rate" ? 1.5 : 1;

    return (
      <label className="settings-row">
        <span>
          {label}:{" "}
          {key === "rate"
            ? `${settings.rate.toFixed(2)}×`
            : `${Math.round(settings.volume * 100)}%`}
        </span>
        <input
          type="range"
          min={min}
          max={max}
          step={0.05}
          value={settings[key]}
          onChange={(event) =>
            updateSettings({ [key]: Number(event.target.value) })
          }
        />
      </label>
    );
  }

  return (
    <section className="memory-view">
      <div className="memory-inner">
        <div className="memory-head">
          <h2 className="memory-title">Definições</h2>
        </div>

        {error && (
          <p className="memory-alert" role="alert">
            {error}
          </p>
        )}

        <div className="memory-body">
          <fieldset className="settings-group">
            <legend>Sistema</legend>

            <label className="settings-row">
              <span>Modelo de IA</span>
              <select
                value={system?.model ?? ""}
                disabled={!system?.models.length}
                onChange={(event) => change({ model: event.target.value })}
              >
                {system && !system.models.includes(system.model) && (
                  <option value={system.model}>{system.model}</option>
                )}
                {system?.models.map((model) => (
                  <option key={model}>{model}</option>
                ))}
              </select>
            </label>

            <label className="settings-row">
              <span>
                Iniciar com o Windows
                {system && !system.autostartSupported && " (só no Windows)"}
              </span>
              <input
                type="checkbox"
                checked={system?.autostart ?? false}
                disabled={!system?.autostartSupported}
                onChange={(event) =>
                  change({ autostart: event.target.checked })
                }
              />
            </label>
          </fieldset>

          <fieldset className="settings-group">
            <legend>Voz</legend>
            {toggle("Ler em voz alta as perguntas faladas", settings.speak, (speak) =>
              updateSettings({ speak }),
            )}
            {slider("Volume", "volume", 0)}
            {slider("Velocidade", "rate", 0.7)}
          </fieldset>

          <fieldset className="settings-group">
            <legend>Aspeto e avisos</legend>
            {desktop &&
              toggle("Orbe no ecrã (Ctrl+Alt+J abre sempre)", orbOn, (on) => {
                setOrbOn(on);
                void desktop?.orbEnabled(on);
              })}
            {toggle("Mostrar widgets", settings.widgets, (widgets) =>
              updateSettings({ widgets }),
            )}
            <label className="settings-row">
              <span>Animações</span>
              <select
                value={settings.animations}
                onChange={(event) =>
                  updateSettings({
                    animations: event.target.value as Settings["animations"],
                  })
                }
              >
                <option value="full">Completas</option>
                <option value="reduced">Reduzidas (fundo parado)</option>
                <option value="off">Desligadas</option>
              </select>
            </label>
            {toggle(
              "Notificações de lembretes",
              settings.notifications,
              setNotifications,
            )}
          </fieldset>

          <fieldset className="settings-group">
            <legend>Atalhos</legend>
            {(Object.keys(SHORTCUT_LABELS) as ShortcutId[]).map((id) => (
              <div className="settings-row" key={id}>
                <span>{SHORTCUT_LABELS[id]}</span>
                <button
                  type="button"
                  className="memory-btn"
                  onClick={() => setRecording(id)}
                  onBlur={() => setRecording(null)}
                  onKeyDown={
                    recording === id ? (event) => record(id, event) : undefined
                  }
                >
                  {recording === id
                    ? "Carrega nas teclas…"
                    : settings.shortcuts[id]}
                </button>
              </div>
            ))}
            <button
              type="button"
              className="ghost-button"
              onClick={() =>
                updateSettings({ shortcuts: { ...DEFAULT_SHORTCUTS } })
              }
            >
              Repor atalhos
            </button>
          </fieldset>
        </div>
      </div>
    </section>
  );
}

export default SettingsPanel;
