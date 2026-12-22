import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent, PointerEvent as ReactPointerEvent } from "react";

import "./KnowledgeGraph.css";
import KnowledgeNotePanel from "./KnowledgeNotePanel";
import { DRAG_EVENT, HOVER_EVENT, TAP_EVENT } from "../gestures/events";
import type { DragDetail, PointDetail } from "../gestures/events";
import { useKnowledgeGraph } from "../hooks/useKnowledgeGraph";
import {
  CATEGORY_ORDER,
  categoryColor,
  categoryLabel,
} from "../knowledge/categories";
import type { LayoutMode } from "../knowledge/layout";
import { GalaxyScene } from "../knowledge/scene";
import { searchNodes } from "../knowledge/text";
import type { KnowledgeStatus } from "../types";

const MAX_RESULTS = 7;

// O título de cada estado do cofre (o detalhe vem do backend)
const STATUS_TITLE: Partial<Record<KnowledgeStatus, string>> = {
  empty: "O cofre ainda está vazio.",
  not_configured: "Falta ligar o cofre Obsidian.",
  missing: "Não encontrei a pasta do cofre.",
};

function pluralNotes(count: number): string {
  return count === 1 ? "1 nota" : `${count} notas`;
}

function pluralLinks(count: number): string {
  return count === 1 ? "1 ligação" : `${count} ligações`;
}

function KnowledgeGraph() {
  const { graph, error, refreshing, refresh } = useKnowledgeGraph();

  const stageRef = useRef<HTMLDivElement>(null);
  const tooltipRef = useRef<HTMLDivElement>(null);
  const sceneRef = useRef<GalaxyScene | null>(null);

  // Sem WebGL não há mapa 3D: fica o aviso e a lista de notas
  const [supported] = useState(() => GalaxyScene.isSupported());
  const [broken, setBroken] = useState(false);

  const [mode, setMode] = useState<LayoutMode>("galaxy");
  const [selected, setSelected] = useState<string | null>(null);
  const [hovered, setHovered] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [hidden, setHidden] = useState<ReadonlySet<string>>(() => new Set());

  const nodes = useMemo(() => graph?.nodes ?? [], [graph]);
  const edges = useMemo(() => graph?.edges ?? [], [graph]);
  const ready = graph?.status === "ok" && nodes.length > 0;
  const canDraw = supported && !broken;

  const byId = useMemo(
    () => new Map(nodes.map((node) => [node.id, node])),
    [nodes],
  );

  const categories = useMemo(
    () => new Map(nodes.map((node) => [node.id, node.category])),
    [nodes],
  );

  // Quantas notas há em cada categoria (as conhecidas primeiro)
  const counts = useMemo(() => {
    const result = new Map<string, number>();

    for (const node of nodes) {
      result.set(node.category, (result.get(node.category) ?? 0) + 1);
    }

    return [...result.entries()].sort(
      ([a], [b]) =>
        (CATEGORY_ORDER.indexOf(a) + 1 || 99) -
        (CATEGORY_ORDER.indexOf(b) + 1 || 99),
    );
  }, [nodes]);

  const results = useMemo(() => searchNodes(nodes, query), [nodes, query]);

  const matchSet = useMemo(
    () => (results.length > 0 ? new Set(results.map((node) => node.id)) : null),
    [results],
  );

  // ---------------------------------------------------------
  // A cena 3D: nasce quando há notas para mostrar e morre ao sair
  // ---------------------------------------------------------

  useEffect(() => {
    const stage = stageRef.current;

    if (!stage || !ready || !canDraw) return;

    // Quem prefere menos movimento: sem rotação nem pulsos
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");

    let scene: GalaxyScene;

    try {
      scene = new GalaxyScene(
        stage,
        {
          onHover: setHovered,
          onSelect: setSelected,
          onContextLost: () => setBroken(true),
        },
        motion.matches,
      );
    } catch {
      // O browser recusou criar o WebGL
      const timer = window.setTimeout(() => setBroken(true), 0);

      return () => window.clearTimeout(timer);
    }

    sceneRef.current = scene;

    // Só desenha enquanto a vista se vê (separador ou janela escondidos
    // e vista tapada: parado)
    let onScreen = true;

    const update = () => scene.setActive(onScreen && !document.hidden);

    const observer = new IntersectionObserver((entries) => {
      onScreen = entries.some((entry) => entry.isIntersecting);
      update();
    });

    observer.observe(stage);
    document.addEventListener("visibilitychange", update);

    const onMotion = () => scene.setReducedMotion(motion.matches);

    motion.addEventListener("change", onMotion);

    // Gestos (se ligados): a pinça arrasta o mapa, a pinça dupla abre a nota
    // e as duas mãos aproximam (o GestureControl escreve --ui-zoom no <html>)
    const onDrag = (event: Event) => {
      const { dx, dy } = (event as CustomEvent<DragDetail>).detail;

      scene.drag(dx, dy);
    };

    const onHandHover = (event: Event) => {
      scene.hoverAt((event as CustomEvent<PointDetail | null>).detail);
    };

    const onTap = (event: Event) => {
      const { x, y } = (event as CustomEvent<PointDetail>).detail;

      scene.selectAt(x, y);
    };

    const readZoom = () => {
      const value = Number.parseFloat(
        document.documentElement.style.getPropertyValue("--ui-zoom"),
      );

      scene.setUiZoom(Number.isFinite(value) && value > 0 ? value : 1);
    };

    window.addEventListener(DRAG_EVENT, onDrag);
    window.addEventListener(HOVER_EVENT, onHandHover);
    window.addEventListener(TAP_EVENT, onTap);

    const zoomObserver = new MutationObserver(readZoom);

    zoomObserver.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["style"],
    });

    return () => {
      observer.disconnect();
      zoomObserver.disconnect();
      document.removeEventListener("visibilitychange", update);
      motion.removeEventListener("change", onMotion);
      window.removeEventListener(DRAG_EVENT, onDrag);
      window.removeEventListener(HOVER_EVENT, onHandHover);
      window.removeEventListener(TAP_EVENT, onTap);

      scene.dispose();
      sceneRef.current = null;
    };
  }, [ready, canDraw]);

  // O que a cena mostra segue o que está no ecrã
  useEffect(() => {
    const scene = sceneRef.current;

    if (!scene) return;

    scene.setData(nodes, edges);
    scene.setMode(mode);
    scene.setHiddenCategories(hidden);
    scene.setMatches(matchSet);
    scene.setSelected(selected);

    // O painel ocupa o lado direito: o mapa desloca-se para não ficar tapado
    const width = stageRef.current?.clientWidth ?? 0;

    scene.setRightInset(selected && width >= 720 ? Math.min(390, width - 24) + 12 : 0);
  }, [nodes, edges, mode, hidden, matchSet, selected, ready, canDraw]);

  // Escolher uma nota (lista, pesquisa ou clique) leva a câmara até ela
  useEffect(() => {
    if (selected) {
      sceneRef.current?.focus(selected);
    }
  }, [selected, ready, canDraw]);

  // Esc fecha a nota aberta
  useEffect(() => {
    const onKeyDown = (event: globalThis.KeyboardEvent) => {
      if (event.key !== "Escape") return;

      const target = event.target as HTMLElement | null;

      if (target?.tagName === "INPUT") return;

      setSelected(null);
    };

    window.addEventListener("keydown", onKeyDown);

    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  // ---------------------------------------------------------
  // Ações
  // ---------------------------------------------------------

  const choose = useCallback((id: string) => {
    setSelected(id);
    setQuery("");
    setSearchOpen(false);

    // Sem o foco na caixa, o Esc fecha a nota
    if (document.activeElement instanceof HTMLElement) {
      document.activeElement.blur();
    }
  }, []);

  function toggleCategory(category: string) {
    setHidden((previous) => {
      const next = new Set(previous);

      if (next.has(category)) {
        next.delete(category);
      } else {
        next.add(category);
      }

      return next;
    });
  }

  function onSearchKey(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Enter" && results.length > 0) {
      choose(results[0].id);
    } else if (event.key === "Escape") {
      if (query === "") {
        setSelected(null);
      }

      setQuery("");
      setSearchOpen(false);
      event.currentTarget.blur();
    }
  }

  // O título segue o ponteiro (escrito direto no elemento: sem re-renders)
  function moveTooltip(event: ReactPointerEvent<HTMLDivElement>) {
    const stage = stageRef.current;
    const tip = tooltipRef.current;

    if (!stage || !tip) return;

    const rect = stage.getBoundingClientRect();

    const x = Math.min(
      event.clientX - rect.left + 16,
      rect.width - tip.offsetWidth - 8,
    );
    const y = Math.min(
      event.clientY - rect.top + 18,
      rect.height - tip.offsetHeight - 8,
    );

    tip.style.transform = `translate(${Math.max(8, x)}px, ${Math.max(8, y)}px)`;
  }

  const hoveredNode = hovered ? byId.get(hovered) : undefined;

  let subtitle = "A carregar…";

  if (graph?.status === "ok") {
    subtitle = `${pluralNotes(graph.stats.notes)} · ${pluralLinks(graph.stats.links)}`;
  } else if (graph) {
    subtitle = "Cofre Obsidian";
  } else if (error) {
    subtitle = "Não foi possível carregar";
  }

  const loading = graph === null && error === null;

  return (
    <section className="kg-view">
      <div className="kg-head">
        <div>
          <h2 className="kg-title">Conhecimento</h2>
          <p className="kg-sub">{subtitle}</p>
        </div>

        {ready && (
          <div className="kg-tools">
            <div className="kg-search">
              <input
                type="search"
                value={query}
                placeholder="Pesquisar notas…"
                aria-label="Pesquisar notas"
                onChange={(event) => {
                  setQuery(event.target.value);
                  setSearchOpen(true);
                }}
                onFocus={() => setSearchOpen(true)}
                onBlur={() => setSearchOpen(false)}
                onKeyDown={onSearchKey}
              />

              {searchOpen && query.trim() !== "" && (
                <ul
                  className="kg-results"
                  role="listbox"
                  onPointerDown={(event) => event.preventDefault()}
                >
                  {results.length === 0 && (
                    <li className="kg-none">Nenhuma nota encontrada.</li>
                  )}

                  {results.slice(0, MAX_RESULTS).map((node) => (
                    <li key={node.id} role="option" aria-selected="false">
                      <button type="button" onClick={() => choose(node.id)}>
                        <span
                          className="kg-dot"
                          style={{ background: categoryColor(node.category) }}
                          aria-hidden="true"
                        />
                        <span className="kg-result-title">{node.title}</span>
                        <span className="kg-result-cat">
                          {categoryLabel(node.category)}
                        </span>
                      </button>
                    </li>
                  ))}

                  {results.length > MAX_RESULTS && (
                    <li className="kg-none">
                      + {results.length - MAX_RESULTS} (todas ficam
                      destacadas)
                    </li>
                  )}
                </ul>
              )}
            </div>

            {canDraw && (
              <div className="kg-mode" role="group" aria-label="Disposição">
                <button
                  type="button"
                  className={mode === "galaxy" ? "on" : ""}
                  aria-pressed={mode === "galaxy"}
                  onClick={() => setMode("galaxy")}
                >
                  Galáxia
                </button>

                <button
                  type="button"
                  className={mode === "brain" ? "on" : ""}
                  aria-pressed={mode === "brain"}
                  onClick={() => setMode("brain")}
                >
                  Cérebro
                </button>
              </div>
            )}

            {canDraw && (
              <button
                type="button"
                className="kg-button"
                onClick={() => sceneRef.current?.overview()}
              >
                Recentrar
              </button>
            )}
          </div>
        )}

        <button
          type="button"
          className="kg-button"
          onClick={refresh}
          disabled={loading || refreshing}
        >
          {refreshing ? "A atualizar…" : "Atualizar"}
        </button>
      </div>

      <div
        className="kg-stage"
        ref={stageRef}
        onPointerMove={moveTooltip}
      >
        {loading && (
          <div className="kg-skeleton" aria-hidden="true">
            <span />
            <span />
            <span />
          </div>
        )}

        {error && (
          <div className="kg-state">
            <p>Não consegui carregar o conhecimento.</p>
            <p className="kg-state-detail">{error}</p>

            <button type="button" className="kg-button" onClick={refresh}>
              Tentar outra vez
            </button>
          </div>
        )}

        {graph && graph.status !== "ok" && (
          <div className="kg-state">
            <p>{STATUS_TITLE[graph.status] ?? "Não consegui abrir o cofre."}</p>
            <p className="kg-state-detail">{graph.message}</p>
          </div>
        )}

        {ready && !canDraw && (
          <div className="kg-fallback">
            <p className="kg-warning" role="alert">
              {broken
                ? "O WebGL deixou de funcionar. Recarrega a página para ver o mapa 3D."
                : "Este browser não tem WebGL, por isso não consigo desenhar o mapa 3D."}{" "}
              As notas continuam acessíveis na lista.
            </p>

            <ul className="kg-list">
              {(query.trim() ? results : nodes).map((node) => (
                <li key={node.id}>
                  <button type="button" onClick={() => choose(node.id)}>
                    <span
                      className="kg-dot"
                      style={{ background: categoryColor(node.category) }}
                      aria-hidden="true"
                    />
                    {node.title}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}

        {ready && canDraw && (
          <>
            <div
              className="kg-tooltip"
              ref={tooltipRef}
              hidden={!hoveredNode}
              aria-hidden="true"
            >
              {hoveredNode && (
                <>
                  <span
                    className="kg-dot"
                    style={{ background: categoryColor(hoveredNode.category) }}
                  />
                  <strong>{hoveredNode.title}</strong>
                  <span className="kg-tip-meta">
                    {categoryLabel(hoveredNode.category)} ·{" "}
                    {pluralLinks(hoveredNode.links.length)}
                  </span>
                </>
              )}
            </div>

            <div className="kg-legend">
              {counts.map(([category, count]) => {
                const off = hidden.has(category);

                return (
                  <button
                    key={category}
                    type="button"
                    className={`kg-legend-item${off ? " off" : ""}`}
                    aria-pressed={!off}
                    title={off ? "Mostrar" : "Esconder"}
                    onClick={() => toggleCategory(category)}
                  >
                    <span
                      className="kg-dot"
                      style={{ background: categoryColor(category) }}
                      aria-hidden="true"
                    />
                    {categoryLabel(category)}
                    <span className="kg-legend-count">{count}</span>
                  </button>
                );
              })}

              <p className="kg-hint">
                Arrasta para rodar · scroll para aproximar · clica numa estrela
              </p>
            </div>
          </>
        )}

        {ready && selected && (
          <KnowledgeNotePanel
            title={selected}
            categories={categories}
            onClose={() => setSelected(null)}
            onOpen={setSelected}
          />
        )}
      </div>
    </section>
  );
}

export default KnowledgeGraph;
