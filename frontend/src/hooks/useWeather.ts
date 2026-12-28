import { useEffect, useState } from "react";
import { fetchWeather } from "@/api";
import type { WeatherResponse } from "@/types";
import { pollWhileVisible } from "@/utils/pollWhileVisible";

const REFRESH_MS = 5 * 60 * 1000;
// Retry quickly until the backend has fetched its first data.
const RETRY_MS = 10 * 1000;

export function useWeather() {
  const [data, setData] = useState<WeatherResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const load = async () => {
      let delay = RETRY_MS;
      try {
        const next = await fetchWeather();
        setData(next);
        setError(null);
        if (next.locations.length > 0) delay = REFRESH_MS;
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      }
      return delay;
    };

    return pollWhileVisible(load);
  }, []);

  return { data, error };
}
