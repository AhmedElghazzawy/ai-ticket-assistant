import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { ArrowLeft, LockKeyhole, Sparkles } from "lucide-react";
import { type FormEvent, useId, useState } from "react";
import { usePreferences } from "@/app/preferences";
import { demoLogIn, logIn, type Staff } from "@/client";
import { loginOptionsOptions, meQueryKey } from "@/client/@tanstack/react-query.gen";
import { BrandMark, LanguageSwitch, ThemeMenu } from "@/components/app-header";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

/** Keeps the reason, not its text: the page shows it in the language chosen at that moment. */
class LoginFailed extends Error {
  readonly reason: "tooManyLogins" | "wrongLogin" | "loginError";

  constructor(reason: LoginFailed["reason"]) {
    super(reason);
    this.reason = reason;
  }
}

export function LoginPage() {
  const { t } = usePreferences();
  const { redirect } = useSearch({ from: "/staff/login" });
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const emailId = useId(); // unique ids connect each label to its input (screen readers)
  const passwordId = useId();

  const options = useQuery(loginOptionsOptions());
  const enter = (staff: Staff) => {
    queryClient.setQueryData(meQueryKey(), staff); // the staff pages know who is logged in
    void navigate({ to: redirect ?? "/staff" });
  };
  const demo = useMutation({
    mutationFn: async () => {
      const { data, response } = await demoLogIn();
      if (response?.status === 429) throw new LoginFailed("tooManyLogins");
      if (!data) throw new LoginFailed("loginError");
      return data;
    },
    onSuccess: enter,
  });

  const login = useMutation({
    mutationFn: async () => {
      const { data, response } = await logIn({ body: { email, password } });
      if (response?.status === 429) throw new LoginFailed("tooManyLogins");
      if (response?.status === 401) throw new LoginFailed("wrongLogin");
      if (!data) throw new LoginFailed("loginError");
      return data;
    },
    onSuccess: (staff) => {
      setPassword("");
      enter(staff);
    },
  });

  const failure = login.error ?? demo.error;

  function submit(event: FormEvent) {
    event.preventDefault();
    login.mutate();
  }

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="flex items-center justify-between px-4 py-4">
        <Link
          to="/"
          className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="size-4" /> {t.staff.studentView}
        </Link>
        <div className="flex items-center gap-1.5">
          <LanguageSwitch />
          <ThemeMenu />
        </div>
      </header>
      <main className="flex flex-1 items-center justify-center px-4 pb-16">
        <form
          onSubmit={submit}
          className="w-full max-w-sm space-y-6 rounded-2xl border bg-card p-6 shadow-sm sm:p-8"
        >
          <div className="space-y-3">
            <BrandMark />
            <h1 className="flex items-center gap-2 font-heading text-xl font-bold">
              <LockKeyhole className="size-5 text-muted-foreground" /> {t.staff.loginTitle}
            </h1>
            <p className="text-sm text-muted-foreground">{t.staff.loginText}</p>
          </div>
          <div className="space-y-4">
            <div className="space-y-1.5">
              <label htmlFor={emailId} className="text-sm font-medium">
                {t.staff.email}
              </label>
              <Input
                id={emailId}
                type="email"
                autoComplete="username"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor={passwordId} className="text-sm font-medium">
                {t.staff.password}
              </label>
              <Input
                id={passwordId}
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
            </div>
          </div>
          {failure && (
            <p role="alert" className="text-sm text-destructive">
              {failure instanceof LoginFailed ? t.staff[failure.reason] : t.staff.loginError}
            </p>
          )}
          <Button type="submit" className="w-full" size="lg" disabled={login.isPending}>
            {t.staff.logIn}
          </Button>
          {options.data?.demo && (
            <div className="space-y-3">
              <div className="flex items-center gap-3 text-xs text-muted-foreground uppercase">
                <span className="h-px flex-1 bg-border" /> {t.staff.or}
                <span className="h-px flex-1 bg-border" />
              </div>
              <Button
                type="button"
                variant="outline"
                size="lg"
                className="w-full"
                onClick={() => demo.mutate()}
                disabled={demo.isPending}
              >
                <Sparkles /> {t.staff.tryDemo}
              </Button>
              <p className="text-center text-xs text-muted-foreground">{t.staff.demoHint}</p>
            </div>
          )}
        </form>
      </main>
    </div>
  );
}
