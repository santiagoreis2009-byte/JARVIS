// Um ícone por tipo de ferramenta
const PATHS: Record<string, string> = {
  project: "M3 6h6l2 2h10v11H3z",
  web_search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4",
  read_page: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18",
  memory: "M5 6c0-4 14-4 14 0s-14 4-14 0v12c0 4 14 4 14 0V6",
  context: "M5 6c0-4 14-4 14 0s-14 4-14 0v12c0 4 14 4 14 0V6",
  document: "M6 3h9l4 4v14H6zM14 3v5h5M9 13h7M9 17h7",
  attachment: "M6 3h9l4 4v14H6zM14 3v5h5M9 13h7M9 17h7",
  library_docs: "M4 5h7v15H4zM13 5h7v15h-7z",
  knowledge: "M4 5h7v15H4zM13 5h7v15h-7z",
  screen_analyze: "M3 5h18v11H3zM8 20h8M12 16v4",
  run_code: "M8 7l-5 5 5 5M16 7l5 5-5 5",
  github: "M7 5v14M17 5v4c0 5-10 3-10 7",
  time: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7v5l3 2",
  reminder: "M6 16v-5a6 6 0 0 1 12 0v5l2 2H4zM10 21h4",
  calculator: "M6 3h12v18H6zM9 7h6M9 12h1M14 12h1M9 16h1M14 16h1",
  weather: "M7 18h10a4 4 0 0 0 0-8 6 6 0 0 0-11.5 1.5A3.5 3.5 0 0 0 7 18z",
  open_app: "M14 4h6v6M20 4l-9 9M18 14v6H4V6h6",
  system_info: "M6 6h12v12H6zM9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3",
};

const FALLBACK = "M12 4v4M12 16v4M4 12h4M16 12h4";

function ToolIcon({ name }: { name: string }) {
  return (
    <svg
      className="tool-icon"
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={PATHS[name] ?? FALLBACK} />
    </svg>
  );
}

export default ToolIcon;
