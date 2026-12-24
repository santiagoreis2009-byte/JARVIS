import { lazy, Suspense, useEffect, useRef, useState } from "react";

import Background from "../components/Background";
import Header from "../components/Header";
import Sidebar from "../components/Sidebar";
import Widgets from "../components/Widgets";
import Hero from "../components/Hero";
import ChatWindow from "../components/ChatWindow";
import ChatInput from "../components/ChatInput";
import MemoryPanel from "../components/MemoryPanel";
import HistoryPanel from "../components/HistoryPanel";
import ActionHistory from "../components/ActionHistory";
import TaskPanel from "../components/TaskPanel";
import GestureControl from "../components/GestureControl";
import HoloDesk from "../components/HoloDesk";
import VoiceDock from "../components/VoiceDock";
import ScreenBadge from "../components/ScreenBadge";
import SettingsPanel from "../components/SettingsPanel";
import MiniMode from "../components/MiniMode";
import { desktop } from "../desktop";
import {
  comboFrom,
  getSettings,
  updateSettings,
  useSettings,
  type ShortcutId,
} from "../settings";
import { useChat } from "../hooks/useChat";
import { useBackendStatus } from "../hooks/useBackendStatus";
import { useScreenVision } from "../hooks/useScreenVision";
import { fetchConversations, loadConversation } from "../services/api";
import type { SwipeDirection } from "../gestures/twoHands";
import type { Draft, Issue, OrbState, View } from "../types";
import type { VoiceActivity } from "../voice/activity";

// O mapa 3D do conhecimento só se descarrega quando se abre a vista
// (o Three.js é grande e a maioria das vezes não é preciso)
const KnowledgeGraph = lazy(() => import("../components/KnowledgeGraph"));

// Ordem das vistas para os deslizes com a mão
const VIEW_ORDER: View[] = ["chat", "history", "memory", "knowledge", "tasks", "activity"];

function Home() {
  const {
    messages,
    isLoading,
    phase,
    send,
    stop,
    regenerate,
    reset,
    load,
    restore,
  } = useChat();
  const { status, latency, llm } = useBackendStatus();
  const screen = useScreenVision();

  const [view, setView] = useState<View>("chat");
  const settings = useSettings();
  const showWidgets = settings.widgets;
  const mini = settings.mini;
  const [gesturesOn, setGesturesOn] = useState(false);
  const [holo, setHolo] = useState(false);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [voice, setVoice] = useState<VoiceActivity>("idle");

  const restoredRef = useRef(false);

  // Ao abrir ou recarregar a página, recupera a conversa que o backend
  // ainda tem em curso. Se o backend foi reiniciado não há nenhuma (o
  // contexto dele também está vazio) e fica o ecrã inicial.
  useEffect(() => {
    if (restoredRef.current) return;

    restoredRef.current = true;

    fetchConversations()
      .then(({ active }) => (active ? loadConversation(active) : []))
      .then((loaded) => {
        if (loaded.length > 0) {
          restore(loaded);
        }
      })
      .catch(() => {
        // Backend desligado ou sem conversa: fica o ecrã inicial
      });
  }, [restore]);

  // Modo holo: entra e sai do ecrã inteiro do browser. Se o browser
  // não deixar, o modo holo funciona na mesma, dentro da janela.
  useEffect(() => {
    if (holo) {
      if (!document.fullscreenElement) {
        document.documentElement.requestFullscreen?.().catch(() => {
          // Sem ecrã inteiro: fica em janela
        });
      }
    } else if (document.fullscreenElement) {
      document.exitFullscreen().catch(() => {
        // Já tinha saído
      });
    }
  }, [holo]);

  // Sair do modo holo: com Esc, ou quando o browser sai do ecrã inteiro
  useEffect(() => {
    const onFullscreenChange = () => {
      if (!document.fullscreenElement) {
        setHolo(false);
      }
    };

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setHolo(false);
      }
    };

    document.addEventListener("fullscreenchange", onFullscreenChange);
    window.addEventListener("keydown", onKeyDown);

    return () => {
      document.removeEventListener("fullscreenchange", onFullscreenChange);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  useEffect(() => {
    document.documentElement.dataset.motion = settings.animations;
  }, [settings.animations]);

  // Atalhos configuráveis. "reset" não muda entre renderizações.
  useEffect(() => {
    const actions: Record<ShortcutId, () => void> = {
      focus: () => {
        // No modo orbe, abre primeiro o painel
        document
          .querySelector<HTMLElement>('.mini-orb[aria-expanded="false"]')
          ?.click();
        window.setTimeout(() =>
          document.querySelector<HTMLElement>(".composer-input")?.focus(),
        );
      },
      newChat: () => {
        setView("chat");
        setDraft(null);
        // Como no botão: não se começa outra a meio de uma resposta
        if (!isLoading) void reset();
      },
      mic: () => document.querySelector<HTMLElement>(".voice-mic")?.click(),
      widgets: () => updateSettings({ widgets: !getSettings().widgets }),
      mini: () => {
        setHolo(false);
        updateSettings({ mini: !getSettings().mini });
      },
      holo: () => {
        updateSettings({ mini: false });
        setHolo((value) => !value);
      },
      settings: () => {
        setHolo(false);
        updateSettings({ mini: false });
        setView("settings");
      },
    };

    const onKeyDown = (event: KeyboardEvent) => {
      const combo = comboFrom(event);

      if (!combo || event.repeat || event.defaultPrevented) return;

      const found = Object.entries(getSettings().shortcuts).find(
        ([, value]) => value === combo,
      );

      if (found) {
        event.preventDefault();
        actions[found[0] as ShortcutId]?.();
      }
    };

    window.addEventListener("keydown", onKeyDown);

    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isLoading, reset]);

  // Na aplicação do Windows começa no painel compacto
  useEffect(() => {
    if (desktop) updateSettings({ mini: true });
  }, []);

  useEffect(() => {
    desktop?.setCompact(mini);
  }, [mini]);

  const hasStarted = messages.length > 0;

  const sentCount = messages.filter(
    (message) => message.sender === "user",
  ).length;

  // O que está a impedir o JARVIS de responder (se alguma coisa)
  let issue: Issue = "none";

  if (status === "offline") {
    issue = "backend";
  } else if (llm.state === "offline") {
    issue = "ollama";
  } else if (llm.state === "model_missing") {
    issue = "model";
  }

  // Enquanto analisa o ecrã, o modelo em uso é o de visão
  const stepName = messages
    .at(-1)
    ?.steps?.find((item) => item.status === "running")?.name;
  const activeLlm =
    stepName === "screen_analyze" && llm.visionModel
      ? { ...llm, model: llm.visionModel }
      : llm;

  let orbState: OrbState = "idle";

  // Ferramenta em curso: aproveita o texto dos cartões
  const step = messages
    .at(-1)
    ?.steps?.find((item) => item.status === "running");

  let activity = "";

  if (step) {
    activity = [step.runningLabel, step.name === "open_app" ? step.detail : ""]
      .filter(Boolean)
      .join(" ");
  } else if (phase === "thinking") {
    activity = "A preparar uma resposta";
  } else if (phase === "responding") {
    activity = "A responder";
  }

  if (phase === "tool") {
    orbState = "working";
  } else if (phase === "thinking") {
    orbState = "thinking";
  } else if (phase === "responding") {
    orbState = "responding";
  } else if (issue !== "none") {
    orbState = "offline";
  }

  // A voz tem prioridade: a orbe "fala" enquanto o JARVIS fala
  if (voice === "speaking") {
    orbState = "speaking";
  } else if (voice === "listening") {
    orbState = "listening";
  } else if (voice === "transcribing") {
    orbState = "thinking";
  }

  // A orbe do ambiente de trabalho reage como a da interface
  useEffect(() => {
    // "still": sem animações, como escolhido nas Definições
    const still = settings.animations === "off" ? " still" : "";

    // A orbe do ambiente de trabalho não distingue "a executar"
    const shown = orbState === "working" ? "thinking" : orbState;

    desktop?.setState(shown + still);
  }, [orbState, settings.animations]);

  // Os atalhos levam sempre para a conversa
  function sendMessage(text: string) {
    setView("chat");
    send(text);
  }

  function prefill(text: string) {
    setView("chat");
    setDraft({ text, nonce: Date.now() });
  }

  async function startNewChat() {
    setView("chat");
    setDraft(null);
    await reset();
  }

  // Abre uma conversa do histórico. Se falhar, o erro sobe para o
  // painel, que o mostra.
  async function openFromHistory(id: string) {
    const loaded = await loadConversation(id);

    load(loaded);
    setDraft(null);
    setView("chat");
  }

  // Deslizar para a esquerda avança para a vista seguinte (como num
  // telemóvel); para a direita, volta atrás. Não dá a volta nas pontas.
  // No modo holo não há vistas, por isso os deslizes não fazem nada.
  function handleSwipe(direction: SwipeDirection) {
    if (holo) return;

    setView((current) => {
      const index = VIEW_ORDER.indexOf(current);
      const next = direction === "left" ? index + 1 : index - 1;

      return VIEW_ORDER[Math.max(0, Math.min(VIEW_ORDER.length - 1, next))];
    });
  }

  return (
    <>
      {settings.animations !== "off" && (
        <Background key={settings.animations} state={orbState} />
      )}

      {mini ? (
        <MiniMode
          state={orbState}
          onExpand={() => updateSettings({ mini: false })}
        >
          {hasStarted ? (
            <ChatWindow
              messages={messages}
              isLoading={isLoading}
              onRegenerate={regenerate}
              onChoice={send}
            />
          ) : (
            <p className="mini-empty">Em que posso ajudar?</p>
          )}
          <ChatInput
            key={draft?.nonce ?? 0}
            draft={draft}
            onSend={send}
            onStop={stop}
            disabled={isLoading}
          />
        </MiniMode>
      ) : holo ? (
        <HoloDesk
          messages={messages}
          isLoading={isLoading}
          activity={activity}
          orbState={orbState}
          status={status}
          llm={activeLlm}
          latency={latency}
          onStop={stop}
          onRegenerate={regenerate}
          onSend={send}
          onClose={() => setHolo(false)}
        />
      ) : (
        <div className="app">
          <Sidebar
            orbState={orbState}
            disabled={isLoading}
            view={view}
            showWidgets={showWidgets}
            gesturesOn={gesturesOn}
            onViewChange={setView}
            onToggleWidgets={() => updateSettings({ widgets: !showWidgets })}
            onToggleGestures={() => setGesturesOn((value) => !value)}
            onEnterHolo={() => setHolo(true)}
            onNewChat={startNewChat}
            onSend={sendMessage}
            onPrefill={prefill}
          />

          <div className="main">
            <Header
              status={status}
              llm={activeLlm}
              isThinking={isLoading}
              activity={activity}
            />

            <button
              type="button"
              className="ghost-button mini-toggle"
              onClick={() => updateSettings({ mini: true })}
            >
              {desktop ? "Painel compacto" : "Modo orbe"}
            </button>

            {view === "settings" ? (
              <SettingsPanel />
            ) : view === "knowledge" ? (
              <Suspense
                fallback={
                  <section className="memory-view">
                    <div className="memory-skeleton" aria-hidden="true">
                      <span />
                      <span />
                      <span />
                    </div>
                  </section>
                }
              >
                <KnowledgeGraph />
              </Suspense>
            ) : view === "memory" ? (
              <MemoryPanel />
            ) : view === "tasks" ? (
              <TaskPanel />
            ) : view === "activity" ? (
              <ActionHistory />
            ) : view === "history" ? (
              <HistoryPanel
                disabled={isLoading}
                onOpen={openFromHistory}
                onDeletedActive={() => load([])}
              />
            ) : hasStarted ? (
              <ChatWindow
                messages={messages}
                isLoading={isLoading}
                onRegenerate={regenerate}
                onChoice={send}
              />
            ) : (
              <Hero
                status={status}
                state={orbState}
                issue={issue}
                activity={activity}
              />
            )}

            {view === "chat" && (
              <ChatInput
                key={draft?.nonce ?? 0}
                draft={draft}
                onSend={send}
                onStop={stop}
                disabled={isLoading}
              />
            )}
          </div>

          {showWidgets && (
            <Widgets
              status={status}
              llm={activeLlm}
              latency={latency}
              orbState={orbState}
              messageCount={sentCount}
              screen={screen}
            />
          )}
        </div>
      )}

      {/* Fora do ternário: a voz funciona no modo normal e no holo */}
      <VoiceDock
        messages={messages}
        isLoading={isLoading}
        onSend={sendMessage}
        onActivity={setVoice}
      />

      {/* Indicador de partilha do ecrã: sempre visível enquanto ativa */}
      <ScreenBadge screen={screen} />

      {gesturesOn && (
        <GestureControl
          onSwipe={handleSwipe}
          onNewChat={startNewChat}
          onClose={() => setGesturesOn(false)}
        />
      )}
    </>
  );
}

export default Home;