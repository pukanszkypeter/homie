import { Moon, Sun } from "lucide-react";
import { useSolar } from "@/hooks/useSolar";
import styles from "./SolarStrip.module.css";

const energyFormat = new Intl.NumberFormat([], { maximumFractionDigits: 1 });
const wholeFormat = new Intl.NumberFormat([], { maximumFractionDigits: 0 });

function formatPower(watts: number): { value: string; unit: string } {
  return watts >= 1000
    ? { value: (watts / 1000).toFixed(2), unit: "kW" }
    : { value: String(Math.round(watts)), unit: "W" };
}

// A strip, not a fifth card in the grid: three numbers don't need a card's height, and an odd
// card would leave a hole in the two-column layout.
export function SolarStrip() {
  const solar = useSolar();

  // Nothing at all without an inverter configured - an empty strip would just be clutter.
  if (!solar || solar.status === "not_configured" || solar.status === "loading") return null;

  const producing = solar.status === "ok";
  const power = formatPower(solar.power_w ?? 0);

  return (
    <section className={styles.strip} aria-label="Solar production">
      <div className={`${styles.title} ${producing ? styles.producing : ""}`}>
        {producing ? <Sun size={20} aria-hidden /> : <Moon size={20} aria-hidden />}
        <h2>Solar</h2>
      </div>
      <dl className={styles.stats}>
        <div className={styles.stat}>
          <dt>{producing ? "Now" : "Inverter"}</dt>
          {producing ? (
            <dd className={styles.power}>
              {power.value} <span className={styles.unit}>{power.unit}</span>
            </dd>
          ) : (
            <dd className={styles.asleep}>Asleep</dd>
          )}
        </div>
        {solar.today_kwh !== null && (
          <div className={styles.stat}>
            <dt>Today</dt>
            <dd>
              {energyFormat.format(solar.today_kwh)} <span className={styles.unit}>kWh</span>
            </dd>
          </div>
        )}
        {solar.total_kwh !== null && (
          <div className={styles.stat}>
            <dt>Lifetime</dt>
            <dd>
              {wholeFormat.format(solar.total_kwh)} <span className={styles.unit}>kWh</span>
            </dd>
          </div>
        )}
      </dl>
    </section>
  );
}
