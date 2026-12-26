import { CircleAlert, RotateCcw } from "lucide-react";
import { type FocusEvent, useEffect, useRef, useState } from "react";
import { usePreferences } from "@/app/preferences";
import { createTicket } from "@/client";
import { AppHeader } from "@/components/app-header";
import { Button } from "@/components/ui/button";
import type { Texts } from "@/lib/i18n";
import { rememberTicket } from "@/lib/my-tickets";
import type { TicketOut } from "@/lib/types";
import { AnswerCard } from "./answer-card";
import { Composer } from "./composer";
import { EmptyState } from "./empty-state";
import { Thinking } from "./thinking";

interface Turn {
  id: number;
  question: string;
  result?: TicketOut; // undefined while the pipeline is working
  error?: string; // shown instead of an answer
}

/** What a screen reader hears when a reply arrives: an emergency is said first. */
function announcement(result: TicketOut, t: Texts): string {
  const news = result.reply || result.general_help ? t.answerArrived : t.forwarded;
  return result.emergency ? `${t.emergency} ${news}` : news;
}

export function ChatPage() {
  const { language, t } = usePreferences();
  const [turns, setTurns] = useState<Turn[]>([]);
  // The newest result, also one that replaced an earlier card (the follow-up answer).
  const [arrived, setArrived] = useState<TicketOut>();
  const shownTurns = useRef(turns);
  const dock = useRef<HTMLDivElement>(null);
  // The start page's input box disappears with the first question. Only a keyboard that was in it
  // moves to the new box: after a tap on an example, a phone's keyboard must stay closed.
  const [typed, setTyped] = useState(false);
  const busy = turns.some((turn) => !turn.result && !turn.error);

  // A new question shows the waiting card at the end of the page; an answer or an error is read
  // from the start of its question. Scrolling never moves the keyboard focus.
  useEffect(() => {
    const changed = turns.find((turn) => !shownTurns.current.includes(turn));
    shownTurns.current = turns;
    if (!changed) return;
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const behavior = calm ? "instant" : "smooth";
    const waiting = !changed.result && !changed.error;
    if (waiting && changed === turns.at(-1)) {
      // The page's end, not the last turn's: the input box sticks to the bottom and would cover it.
      window.scrollTo({ top: document.documentElement.scrollHeight, behavior });
    } else {
      document.getElementById(`turn-${changed.id}`)?.scrollIntoView({ behavior, block: "start" });
    }
  }, [turns]);

  // The header and the input box stay on screen, and the browser does not count them when it
  // scrolls to the focused element. Keyboard only: moving the page under a mouse loses the click.
  function keepInSight({ target }: FocusEvent<HTMLElement>) {
    if (!target.matches(":focus-visible")) return;
    const { top, bottom } = target.getBoundingClientRect();
    const covered = dock.current?.getBoundingClientRect().top ?? window.innerHeight;
    const header = document.querySelector("header")?.offsetHeight ?? 0;
    if (top < header || bottom > covered) target.scrollIntoView({ block: "center" });
  }

  function ask(question: string) {
    if (turns.length === 0) {
      // The box itself, or its send button reached with the Tab key (not tapped).
      const focused = document.activeElement;
      setTyped(focused?.matches("textarea, form button:focus-visible") ?? false);
    }
    setArrived(undefined);
    const id = Date.now();
    setTurns((current) => [...current, { id, question }]);
    void send(id, question);
  }

  /** Same turn, same question: after a failure nobody has to type it again. */
  function askAgain({ id, question }: Turn) {
    setArrived(undefined);
    setTurns((current) => current.map((turn) => (turn.id === id ? { id, question } : turn)));
    void send(id, question);
  }

  function updateTurn(id: number, change: Partial<Turn>) {
    if (change.result) setArrived(change.result);
    setTurns((current) => current.map((turn) => (turn.id === id ? { ...turn, ...change } : turn)));
  }

  async function send(id: number, question: string) {
    const update = (change: Partial<Turn>) => updateTurn(id, change);
    try {
      const { data, response } = await createTicket({ body: { text: question, language } });
      if (data) {
        rememberTicket(data.ticket_id, data.access_code, question); // for "Taleplerim"
        update({ result: data }); // after saving: the answer says whether "Taleplerim" has it
      } else update({ error: response?.status === 429 ? t.tooMany : t.error }); // 429: rate limit
    } catch {
      update({ error: t.error }); // the network itself failed
    }
  }

  return (
    <div className="flex min-h-dvh flex-col">
      <AppHeader onNewChat={() => setTurns([])} />
      <main className="mx-auto w-full max-w-3xl flex-1 px-4">
        {/* Screen readers hear one short line per change, not the whole answer or the ticking clock.
            Always on the page: a live region added together with its text is often not read. */}
        <p role="status" className="sr-only">
          {busy ? t.working : turns.length > 0 && arrived ? announcement(arrived, t) : ""}
        </p>
        {turns.length === 0 ? (
          <EmptyState onSend={ask} busy={busy} />
        ) : (
          // biome-ignore lint/a11y/noStaticElementInteractions: not a control, it hears its own focus
          <div className="space-y-6 py-8" onFocus={keepInSight}>
            <h1 className="sr-only">{t.title}</h1>
            {turns.map((turn) => (
              <div key={turn.id} id={`turn-${turn.id}`} className="scroll-mt-16 space-y-3">
                <div className="flex justify-end">
                  <p className="max-w-[85%] rounded-2xl rounded-br-md border bg-secondary px-4 py-2.5 text-[0.95rem] whitespace-pre-wrap text-secondary-foreground">
                    {turn.question}
                  </p>
                </div>
                {turn.result && (
                  <AnswerCard
                    result={turn.result}
                    onAnswered={(result) => updateTurn(turn.id, { result })}
                  />
                )}
                {turn.error && (
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
                    <p role="alert" className="flex items-center gap-2 text-sm text-destructive">
                      <CircleAlert className="size-4 shrink-0" /> {turn.error}
                    </p>
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={busy}
                      onClick={() => askAgain(turn)}
                    >
                      <RotateCcw /> {t.tryAgain}
                    </Button>
                  </div>
                )}
                {!turn.result && !turn.error && <Thinking />}
              </div>
            ))}
          </div>
        )}
      </main>
      {turns.length > 0 && (
        // The start screen has its own input box in the middle; this one appears once a chat starts.
        <div
          ref={dock}
          className="sticky bottom-0 bg-linear-to-t from-background via-background to-background/0 pt-6 pb-4"
        >
          <div className="mx-auto max-w-3xl px-4">
            <Composer onSend={ask} busy={busy} takeFocus={typed} />
          </div>
        </div>
      )}
    </div>
  );
}
