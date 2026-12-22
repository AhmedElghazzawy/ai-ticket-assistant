import { Link } from "@tanstack/react-router";
import { usePreferences } from "@/app/preferences";
import { Button } from "@/components/ui/button";

/** An address that does not exist, e.g. an old or mistyped link. */
export function PageNotFound() {
  const { t } = usePreferences();
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-4 px-4 text-center">
      <h1 className="font-heading text-2xl font-bold tracking-tight">{t.notFound}</h1>
      <p className="max-w-sm text-sm text-muted-foreground">{t.notFoundText}</p>
      <Button render={<Link to="/" />}>{t.goHome}</Button>
    </main>
  );
}
