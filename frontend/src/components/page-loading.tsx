import { LoaderCircle } from "lucide-react";
import { usePreferences } from "@/app/preferences";

/** Shown while a page's code or its login check is still on the way. */
export function PageLoading() {
  const { t } = usePreferences();
  return (
    <div
      role="status"
      className="flex min-h-dvh items-center justify-center gap-2 text-sm text-muted-foreground"
    >
      <LoaderCircle aria-hidden className="size-4 motion-safe:animate-spin" /> {t.loading}
    </div>
  );
}
