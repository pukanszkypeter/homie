import { type FormEvent, useState } from "react";
import { signIn } from "@/api";
import styles from "./PinPage.module.css";

interface PinPageProps {
  onSignedIn: () => void;
}

export function PinPage({ onSignedIn }: PinPageProps) {
  const [pin, setPin] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSending, setIsSending] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setIsSending(true);
    setError(null);
    try {
      await signIn(pin);
      onSignedIn();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setPin("");
      setIsSending(false);
    }
  };

  return (
    <main className={styles.page}>
      <form className={styles.card} onSubmit={submit}>
        <h1>Homie</h1>
        <label className={styles.label} htmlFor="pin">
          Enter the PIN
        </label>
        <input
          id="pin"
          className={styles.input}
          type="password"
          inputMode="numeric"
          autoComplete="current-password"
          maxLength={12}
          autoFocus
          value={pin}
          onChange={(event) => setPin(event.target.value.replace(/\D/g, ""))}
        />
        <button className={styles.button} type="submit" disabled={isSending || pin.length < 6}>
          Open
        </button>
        <p className={styles.error} role="alert">
          {error}
        </p>
      </form>
    </main>
  );
}
