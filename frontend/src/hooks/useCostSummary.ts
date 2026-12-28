import { useEffect, useState } from "react";
import { fetchCostSummary } from "@/api";
import type { CostSummary } from "@/types";
import { pollWhileVisible } from "@/utils/pollWhileVisible";

// Costs only change when someone edits them, so a slow poll is plenty.
const REFRESH_MS = 60 * 1000;

export function useCostSummary() {
  const [data, setData] = useState<CostSummary | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const load = async () => {
      try {
        const next = await fetchCostSummary();
        setData(next);
        setFailed(false);
      } catch {
        setFailed(true);
      }
      return REFRESH_MS;
    };

    return pollWhileVisible(load);
  }, []);

  return { data, failed };
}
