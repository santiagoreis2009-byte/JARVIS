import { useEffect, useState } from "react";

// Só a primeira letra em maiúscula: "terça-feira, 8 de dezembro"
// passa a "Terça-feira, 8 de dezembro"
function capitalizeFirst(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function Clock() {
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000);

    return () => clearInterval(id);
  }, []);

  const [hours, minutes, seconds] = now
    .toLocaleTimeString("pt-PT", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hourCycle: "h23",
    })
    .split(":");

  const date = capitalizeFirst(
    now.toLocaleDateString("pt-PT", {
      weekday: "long",
      day: "numeric",
      month: "long",
    }),
  );

  return (
    <section className="widget">
      <h3 className="widget-title">Hora local</h3>

      <div className="clock-time-big">
        {hours}
        <span className="colon">:</span>
        {minutes}
        <span className="colon">:</span>
        {seconds}
      </div>

      <div className="clock-date-long">{date}</div>
    </section>
  );
}

export default Clock;