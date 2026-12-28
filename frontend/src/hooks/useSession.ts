import { useEffect, useState } from "react";
import { fetchIsSignedIn, setSignedOutHandler } from "@/api";

type SessionStatus = "checking" | "signed_in" | "signed_out";

// The wall tablet may start before the backend does, so keep asking.
const RETRY_MS = 3 * 1000;

export function useSession() {
  const [status, setStatus] = useState<SessionStatus>("checking");

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;

    const check = async () => {
      try {
        const isSignedIn = await fetchIsSignedIn();
        if (!cancelled) setStatus(isSignedIn ? "signed_in" : "signed_out");
      } catch {
        if (!cancelled) timer = setTimeout(check, RETRY_MS);
      }
    };

    setSignedOutHandler(() => setStatus("signed_out"));
    check();
    return () => {
      cancelled = true;
      clearTimeout(timer);
      setSignedOutHandler(() => {});
    };
  }, []);

  return { status, markSignedIn: () => setStatus("signed_in") };
}
