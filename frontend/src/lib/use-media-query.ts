import { useSyncExternalStore } from "react";

/** Whether the screen matches, following it when the window or the device turns. For layouts whose
 *  reading order differs: CSS alone would move things only for the eye. */
export function useMediaQuery(query: string): boolean {
  return useSyncExternalStore(
    (changed) => {
      const media = window.matchMedia(query);
      media.addEventListener("change", changed);
      return () => media.removeEventListener("change", changed);
    },
    () => window.matchMedia(query).matches,
  );
}
