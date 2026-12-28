import { useEffect, useState } from "react";
import { fetchSolar } from "@/api";
import type { SolarResponse } from "@/types";

// Matches the backend's own polling of the inverter - asking more often returns the same reading.
const REFRESH_MS = 30 * 1000;
// Retry quickly while the backend is still making its first attempt.
const RETRY_MS = 5 * 1000;

export function useSolar() {
  const [data, setData] = useState<SolarResponse | null>(null);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;

    const load = async () => {
      let delay = RETRY_MS;
      try {
        const next = await fetchSolar();
        if (cancelled) return;
        setData(next);
        if (next.status !== "loading") delay = REFRESH_MS;
      } catch {
        // Keep showing the last reading; the next attempt replaces it.
      }
      timer = setTimeout(load, delay);
    };

    load();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, []);

  return data;
}
