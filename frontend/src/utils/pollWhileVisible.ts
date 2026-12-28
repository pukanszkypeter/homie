// The backend only polls the devices and services while someone is using Homie, so right after
// opening it the first answer can be old. Ask again shortly, by when it has caught up.
const CATCH_UP_MS = 3 * 1000;

/**
 * Runs `load` now and then again after however many ms it returns, but only while the page can
 * be seen - a hidden tab or a locked phone goes quiet, which is also how the backend knows that
 * nobody is looking (backend/app/activity.py). Returns a function that stops it.
 */
export function pollWhileVisible(load: () => Promise<number>): () => void {
  let timer: ReturnType<typeof setTimeout>;
  let run = 0;

  const stop = () => {
    run += 1;
    clearTimeout(timer);
  };

  const start = () => {
    stop();
    const current = run;
    let isFirst = true;
    const tick = async () => {
      const delay = await load();
      if (current !== run) return;
      timer = setTimeout(tick, isFirst ? Math.min(delay, CATCH_UP_MS) : delay);
      isFirst = false;
    };
    tick();
  };

  const onVisibilityChange = () => (document.hidden ? stop() : start());

  if (!document.hidden) start();
  document.addEventListener("visibilitychange", onVisibilityChange);
  return () => {
    stop();
    document.removeEventListener("visibilitychange", onVisibilityChange);
  };
}
