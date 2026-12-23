import { MessageCircleQuestion, Send } from "lucide-react";
import { useId, useState } from "react";
import { usePreferences } from "@/app/preferences";
import { addDetails } from "@/client";
import { Button } from "@/components/ui/button";
import type { TicketOut } from "@/lib/types";

type Props = {
  ticketId: number;
  code: string; // the ticket's secret code: only this student can add details
  question: string; // the model's question, checked like every AI text (ADR 0019)
  onAnswered: (result: TicketOut) => void;
};

const MAX_LENGTH = 1000; // the API's limit for details

/** A vague ticket: the student answers the assistant's question once, and the new answer replaces
 *  this card in the same ticket (docs/decisions/0023). */
export function FollowUp({ ticketId, code, question, onAnswered }: Props) {
  const { t } = usePreferences();
  const [text, setText] = useState("");
  const [state, setState] = useState<"idle" | "sending" | "error">("idle");
  const noticeId = useId();

  async function send() {
    setState("sending");
    const { data, error } = await addDetails({
      path: { ticket_id: ticketId },
      body: { code, text },
    });
    if (error || !data) {
      setState("error");
      return;
    }
    onAnswered(data);
  }

  return (
    <div className="space-y-2.5 rounded-lg border border-primary/30 bg-primary/5 p-3.5">
      <p className="flex items-center gap-1.5 text-xs font-semibold text-brand-text">
        <MessageCircleQuestion className="size-4" /> {t.followUpTitle}
      </p>
      <p className="text-[0.95rem] leading-relaxed whitespace-pre-wrap">{question}</p>
      <textarea
        aria-label={t.followUpPlaceholder}
        aria-describedby={noticeId}
        className="min-h-20 w-full resize-y rounded-md border bg-background p-2.5 text-sm"
        maxLength={MAX_LENGTH}
        placeholder={t.followUpPlaceholder}
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      <p id={noticeId} className="text-xs text-muted-foreground">
        {t.aiNotice}
      </p>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-muted-foreground">{t.followUpNote}</p>
        <Button size="sm" disabled={!text.trim() || state === "sending"} onClick={send}>
          <Send /> {t.followUpSend}
        </Button>
      </div>
      {state === "error" && (
        <p role="alert" className="text-xs text-destructive">
          {t.followUpError}
        </p>
      )}
    </div>
  );
}
