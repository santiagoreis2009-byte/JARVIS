import "./Activity.css";
import type { Step, StepStatus } from "../types";

type ActivityListProps = {
  steps: Step[];
};

function StepIcon({ status }: { status: StepStatus }) {
  if (status === "running") {
    return <span className="activity-spinner" />;
  }

  if (status === "done") {
    return (
      <svg
        width="14"
        height="14"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="3"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d="M5 12.5l4.5 4.5L19 7.5" />
      </svg>
    );
  }

  return (
    <svg
      width="14"
      height="14"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="3"
      strokeLinecap="round"
    >
      <path d="M6 6l12 12M18 6L6 18" />
    </svg>
  );
}

function label(step: Step): string {
  if (step.status === "running") return `${step.runningLabel}…`;
  if (step.status === "error") return `${step.doneLabel} (falhou)`;

  return step.doneLabel;
}

function ActivityList({ steps }: ActivityListProps) {
  return (
    <div className="activity">
      {steps.map((step) => (
        <div key={step.id} className={`activity-step ${step.status}`}>
          <span className="activity-icon">
            <StepIcon status={step.status} />
          </span>

          <span>{label(step)}</span>

          {step.detail && (
            <span className="activity-detail">{step.detail}</span>
          )}
        </div>
      ))}
    </div>
  );
}

export default ActivityList;