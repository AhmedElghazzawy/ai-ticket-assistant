import {
  ArrowUpRight,
  BadgeCheck,
  Building2,
  Clock,
  FileText,
  Forward,
  Globe,
  Lightbulb,
  Phone,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react";
import { useState } from "react";
import { usePreferences } from "@/app/preferences";
import { giveFeedback } from "@/client";
import { Button } from "@/components/ui/button";
import type { StoredSource, TicketOut } from "@/lib/types";
import { cn } from "@/lib/utils";
import { AskSpecialist } from "./ask-specialist";
import { DecisionTrace } from "./decision-trace";
import { FollowUp } from "./follow-up";
import { LinkedText } from "./linked-text";
import { ReplyPlace } from "./reply-place";

/** Thumbs up / down, saved with the ticket's secret code (the last choice counts). */
function FeedbackButtons({ result }: { result: TicketOut }) {
  const { t } = usePreferences();
  const [choice, setChoice] = useState<boolean | null>(null);

  async function send(helpful: boolean) {
    setChoice(helpful); // show it at once; a failed save is not worth an error for the student
    await giveFeedback({
      path: { ticket_id: result.ticket_id },
      body: { code: result.access_code, helpful },
    });
  }

  return (
    <div className="flex items-center gap-1 text-xs text-muted-foreground">
      <span className="mr-1">{choice === null ? t.helpful : t.thanks}</span>
      {([true, false] as const).map((helpful) => {
        const Icon = helpful ? ThumbsUp : ThumbsDown;
        return (
          <Button
            key={String(helpful)}
            variant="ghost"
            size="icon-sm"
            aria-label={helpful ? t.feedbackYes : t.feedbackNo}
            aria-pressed={choice === helpful}
            onClick={() => send(helpful)}
            className={cn(choice === helpful && "bg-accent text-accent-foreground")}
          >
            <Icon />
          </Button>
        );
      })}
    </div>
  );
}

function SourceCard({ source }: { source: StoredSource }) {
  const { t } = usePreferences();
  // A page read live from the university site (ADR 0024): its own icon and an honest label.
  const label = source.web ? t.webSourceLabel : source.source;
  const body = (
    <>
      <span className="flex size-8 shrink-0 items-center justify-center rounded-md bg-accent text-accent-foreground">
        {source.web ? <Globe className="size-4" /> : <FileText className="size-4" />}
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm font-medium">{source.section}</span>
        <span className="block truncate text-xs text-muted-foreground">{source.title}</span>
        {/* The official source line; makes "Resmî olmayan kaynak" visible to the student. */}
        {label && (
          <span
            className={`block truncate text-xs text-muted-foreground ${source.web ? "font-medium" : ""}`}
            title={label}
          >
            {label}
          </span>
        )}
      </span>
      {source.url && <ArrowUpRight className="size-4 shrink-0 text-muted-foreground" />}
    </>
  );
  const style =
    "flex min-w-0 items-center gap-3 rounded-lg border bg-background p-2.5 transition-colors";
  return source.url ? (
    <a
      href={source.url}
      target="_blank"
      rel="noopener noreferrer"
      className={`${style} hover:border-ring/40 hover:bg-accent/40`}
    >
      {body}
    </a>
  ) : (
    <div className={style}>{body}</div>
  );
}

export function SourceList({ sources }: { sources: StoredSource[] }) {
  const { t } = usePreferences();
  return (
    <div className="space-y-2">
      <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
        {t.sources}
      </p>
      <div className={sources.length > 1 ? "grid gap-2 sm:grid-cols-2" : "grid gap-2"}>
        {sources.map((source) => (
          <SourceCard key={source.id} source={source} />
        ))}
      </div>
    </div>
  );
}

function TicketMeta({ result }: { result: TicketOut }) {
  const { t } = usePreferences();
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
      <span className="font-semibold text-foreground">
        {t.ticketNo} <span className="font-mono">#{result.ticket_id}</span>
      </span>
      <span aria-hidden>·</span>
      <span>{t.categories[result.category]}</span>
    </div>
  );
}

function EmergencyBanner() {
  const { t } = usePreferences();
  return (
    <a
      href="tel:112"
      className="flex items-center gap-3 rounded-lg bg-destructive px-4 py-3 text-sm font-semibold text-destructive-foreground"
    >
      <Phone className="size-4" /> {t.emergency}
    </a>
  );
}

/** Advice for what the rules do not answer. The PAGE labels it as not official, never the model.
 * `main`: no official answer stands next to it, so it is what the student came for and leads. */
export function GeneralHelp({ text, main = false }: { text: string; main?: boolean }) {
  const { t } = usePreferences();
  if (main) {
    return (
      <div className="space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-1.5 text-sm font-semibold">
            <Lightbulb className="size-4 text-primary" /> {t.helpNow}
          </h3>
          <span className="rounded-full border px-2 py-0.5 text-xs text-muted-foreground">
            {t.generalHelp}
          </span>
        </div>
        <p className="text-[0.95rem] leading-relaxed whitespace-pre-wrap">
          <LinkedText text={text} />
        </p>
        <p className="text-xs text-muted-foreground">{t.generalHelpNote}</p>
      </div>
    );
  }
  return (
    <div className="space-y-2 rounded-lg border border-dashed bg-muted/40 p-3.5">
      <p className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground">
        <Lightbulb className="size-4" /> {t.generalHelp}
      </p>
      <p className="text-[0.95rem] leading-relaxed whitespace-pre-wrap">
        <LinkedText text={text} />
      </p>
      <p className="text-xs text-muted-foreground">{t.generalHelpNote}</p>
    </div>
  );
}

/** A general question (ADR 0033): the AI's own knowledge closes it. Never the "official" green. */
function GeneralCard({ result }: { result: TicketOut }) {
  const { t } = usePreferences();
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center gap-1.5 text-sm font-semibold">
          <Lightbulb className="size-4 text-primary" /> {t.generalAnswer}
        </h3>
        <span className="rounded-full border px-2 py-0.5 text-xs text-muted-foreground">
          {t.generalHelp}
        </span>
      </div>
      <p className="text-[0.95rem] leading-relaxed whitespace-pre-wrap">
        <LinkedText text={result.general_help ?? ""} />
      </p>
      <p className="text-xs text-muted-foreground">{t.generalAnswerNote}</p>
      <AskSpecialist ticketId={result.ticket_id} code={result.access_code} office={result.office} />
      <DecisionTrace result={result} />
      <div className="flex flex-wrap items-center justify-between gap-2 border-t pt-3">
        <TicketMeta result={result} />
        <FeedbackButtons result={result} />
      </div>
    </div>
  );
}

function AnsweredCard({ result }: { result: TicketOut }) {
  const { t } = usePreferences();
  return (
    <div className="space-y-4">
      <p className="flex items-center gap-1.5 text-xs font-semibold text-success">
        <BadgeCheck className="size-4" /> {t.answered}
      </p>
      <p className="text-[0.95rem] leading-relaxed whitespace-pre-wrap">
        <LinkedText text={result.reply ?? ""} />
      </p>
      <SourceList sources={result.sources} />
      {result.general_help && <GeneralHelp text={result.general_help} />}
      <AskSpecialist ticketId={result.ticket_id} code={result.access_code} office={result.office} />
      <DecisionTrace result={result} />
      <div className="flex flex-wrap items-center justify-between gap-2 border-t pt-3">
        <TicketMeta result={result} />
        <FeedbackButtons result={result} />
      </div>
    </div>
  );
}

/** The office's official phone and e-mail, from the server's code (domain/offices.py). */
export function OfficeContactLinks({ contact }: { contact: TicketOut["office_contact"] }) {
  // "0228 214 10 71" -> "tel:+902282141071": a phone link needs the country code, no spaces.
  const tel = `tel:+90${contact.phone.replace(/\s/g, "").replace(/^0/, "")}`;
  return (
    <p className="flex flex-wrap gap-x-3 text-sm">
      <a className="underline underline-offset-2" href={tel}>
        {contact.phone}
      </a>
      <a className="underline underline-offset-2" href={`mailto:${contact.email}`}>
        {contact.email}
      </a>
    </p>
  );
}

function ForwardedCard({
  result,
  onAnswered,
}: {
  result: TicketOut;
  onAnswered: (next: TicketOut) => void;
}) {
  const { t } = usePreferences();
  const official = result.first_help ? result.reply : null; // passed decision.show_first_help
  const answered = Boolean(official || result.general_help);
  const unread = result.reasons.some((reason) => reason.code === "assistant_down"); // no model answered
  // From a university web page (ADR 0024): an honest heading, in amber instead of "official" green.
  const fromWeb = result.sources.some((source) => source.web);
  return (
    <div className="space-y-4">
      {official && (
        <div className="space-y-3">
          {fromWeb ? (
            <p className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground">
              <Globe className="size-4" /> {t.firstHelpWeb}
            </p>
          ) : (
            <p className="flex items-center gap-1.5 text-xs font-semibold text-success">
              <BadgeCheck className="size-4" /> {t.firstHelp}
            </p>
          )}
          <p className="text-[0.95rem] leading-relaxed whitespace-pre-wrap">
            <LinkedText text={official} />
          </p>
          <SourceList sources={result.sources} />
        </div>
      )}
      {result.general_help && <GeneralHelp text={result.general_help} main={!official} />}
      {result.follow_up && (
        <FollowUp
          ticketId={result.ticket_id}
          code={result.access_code}
          question={result.follow_up}
          onAnswered={onAnswered}
        />
      )}
      {answered ? (
        <div className="flex justify-end">
          <FeedbackButtons result={result} />
        </div>
      ) : (
        <>
          <p className="flex items-center gap-1.5 text-xs font-semibold text-warning-foreground dark:text-warning">
            <Forward className="size-4" /> {unread ? t.unread : t.forwarded}
          </p>
          <p className="text-[0.95rem] leading-relaxed">
            {unread ? t.unreadText : t.forwardedText}
          </p>
        </>
      )}
      <div className="space-y-3 rounded-lg border bg-muted/40 p-3.5">
        {answered && (
          <p className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground">
            <Forward className="size-4" /> {t.alsoForwarded}
          </p>
        )}
        <div className="flex items-start gap-3">
          <Building2 className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
          <div className="space-y-0.5">
            <p className="text-xs text-muted-foreground">{t.office}</p>
            <p className="text-sm font-semibold">{t.offices[result.office]}</p>
            <OfficeContactLinks contact={result.office_contact} />
          </div>
        </div>
        <div className="flex items-start gap-3">
          <Clock className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
          <p className="text-sm">
            {t.nextStep} <ReplyPlace ticketId={result.ticket_id} />
          </p>
        </div>
      </div>
      {!unread && <DecisionTrace result={result} />}
      <div className="border-t pt-3">
        <TicketMeta result={result} />
      </div>
    </div>
  );
}

type AnswerCardProps = {
  result: TicketOut;
  // Replaces the result once, if the student answers the follow-up question (ADR 0023).
  onAnswered: (next: TicketOut) => void;
};

export function AnswerCard({ result, onAnswered }: AnswerCardProps) {
  const general = result.reasons.some((reason) => reason.code === "general_question");
  return (
    <div className="space-y-3">
      {result.emergency && <EmergencyBanner />}
      <div className="rounded-2xl border bg-card p-4 shadow-sm sm:p-5">
        {result.auto_send ? (
          <AnsweredCard result={result} />
        ) : general ? (
          <GeneralCard result={result} />
        ) : (
          <ForwardedCard result={result} onAnswered={onAnswered} />
        )}
      </div>
    </div>
  );
}
