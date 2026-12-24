import "./Activity.css";
import ToolIcon from "./ToolIcon";
import type { Step } from "../types";
import { formatDuration } from "../utils/duration";

type ActivityListProps = {
  steps: Step[];
};

const STATUS_TEXT = {
  running: "Em curso",
  done: "Concluído",
  error: "Falhou",
};

function ActivityList({ steps }: ActivityListProps) {
  return (
    <div className="activity">
      {steps.map((step) => {
        const header = (
          <>
            <ToolIcon name={step.name} />

            <span className="activity-text">
              <span className="activity-label">
                {step.status === "running"
                  ? `${step.runningLabel}…`
                  : step.doneLabel}
              </span>

              {step.detail && (
                <span className="activity-detail">{step.detail}</span>
              )}
            </span>

            <span className="activity-state">
              {STATUS_TEXT[step.status]}
              {step.durationMs !== undefined &&
                ` em ${formatDuration(step.durationMs)}`}
            </span>
          </>
        );

        const className = `activity-step ${step.status}`;

        // Com resultado, o cartão abre para o mostrar
        return step.result ? (
          <details key={step.id} className={className}>
            <summary className="activity-head">{header}</summary>
            <pre className="activity-result">{step.result}</pre>
          </details>
        ) : (
          <div key={step.id} className={className}>
            <div className="activity-head">{header}</div>
          </div>
        );
      })}
    </div>
  );
}

export default ActivityList;
