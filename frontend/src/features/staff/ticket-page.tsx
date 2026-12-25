import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "@tanstack/react-router";
import {
  ArrowLeft,
  ArrowUpRight,
  Bot,
  CircleCheck,
  FileText,
  Globe,
  Send,
  ShieldAlert,
  UserRound,
} from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { usePreferences } from "@/app/preferences";
import { staffGet, staffReply } from "@/client";
import {
  meOptions,
  staffGetQueryKey,
  staffHistoryOptions,
  staffReassignMutation,
} from "@/client/@tanstack/react-query.gen";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import type { OfficeId, StoredSource, StoredTicket, TicketEvent } from "@/lib/types";
import { useMediaQuery } from "@/lib/use-media-query";
import { LoadError, PriorityBadge, ReasonList, timeAgo } from "./parts";

function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-3 rounded-xl border bg-card p-4 sm:p-5">
      <h2 className="text-xs font-semibold tracking-wider text-muted-foreground uppercase">
        {title}
      </h2>
      {children}
    </section>
  );
}

/** Who did what, oldest first: the append-only audit trail (docs/decisions/0017). */
function TicketHistory({ ticketId }: { ticketId: number }) {
  const { t, language } = usePreferences();
  const query = useQuery(staffHistoryOptions({ path: { ticket_id: ticketId } }));
  const who = (event: TicketEvent) =>
    event.staff_name ??
    (event.kind === "human_requested" || event.kind === "details_added"
      ? t.staff.byStudent
      : t.staff.bySystem);
  return (
    <Panel title={t.staff.history}>
      {query.isPending ? (
        <Skeleton className="h-16 w-full" />
      ) : query.isError ? (
        <LoadError message={t.staff.historyError} onRetry={() => query.refetch()} />
      ) : (
        <ol className="space-y-3 border-l pl-4">
          {query.data.map((event) => (
            <li key={`${event.at}-${event.kind}`} className="relative text-sm">
              <span className="absolute top-1.5 -left-[1.3rem] size-2 rounded-full bg-muted-foreground" />
              <p className="font-medium">
                {t.staff.historyEvents[event.kind]}
                {event.kind === "reassigned" && event.from_office && event.to_office
                  ? `: ${t.offices[event.from_office]} → ${t.offices[event.to_office]}`
                  : ""}
              </p>
              <p className="text-xs text-muted-foreground">
                {who(event)} · {timeAgo(event.at, language)}
              </p>
            </li>
          ))}
        </ol>
      )}
    </Panel>
  );
}

function SourceItem({ source }: { source: StoredSource }) {
  const { t } = usePreferences();
  // A page read live from the university site (ADR 0024): staff check it before reusing the draft.
  const label = source.web ? t.webSourceLabel : source.source;
  return (
    <li className="flex items-start gap-3 rounded-lg border bg-background p-3">
      {source.web ? (
        <Globe className="mt-0.5 size-4 shrink-0 text-accent-foreground" />
      ) : (
        <FileText className="mt-0.5 size-4 shrink-0 text-accent-foreground" />
      )}
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium">{source.section}</p>
        <p className="truncate text-xs text-muted-foreground">{source.title}</p>
        {label && (
          <p className="truncate text-xs text-muted-foreground" title={label}>
            {label}
          </p>
        )}
        <p className="mt-1 font-mono text-[0.7rem] text-muted-foreground">{source.id}</p>
      </div>
      {source.url && (
        <a
          href={source.url}
          target="_blank"
          rel="noopener noreferrer"
          aria-label={source.title}
          className="text-muted-foreground hover:text-foreground"
        >
          <ArrowUpRight className="size-4" />
        </a>
      )}
    </li>
  );
}

type ReplyEditorProps = {
  ticket: StoredTicket;
  reply: string;
  onChange: (reply: string) => void;
};

/** The editable reply. A draft is only offered when the documents really answer the ticket. */
function ReplyEditor({ ticket, reply, onChange }: ReplyEditorProps) {
  const { t } = usePreferences();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const send = useMutation({
    mutationFn: async (text: string) => {
      const { data, response } = await staffReply({
        path: { ticket_id: ticket.id },
        body: { reply: text },
      });
      if (response?.status === 409) throw new Error(t.staff.alreadyHandled); // someone was faster
      if (!data) throw new Error(t.staff.sendError);
      return data;
    },
    onSuccess: () => {
      toast.success(t.staff.sent, { description: t.staff.sentNote });
      void navigate({ to: "/staff" });
    },
    onError: (error) => toast.error(error.message),
    onSettled: () => queryClient.invalidateQueries(), // queue and ticket are re-read from the server
  });

  if (ticket.status === "handled") {
    return (
      <Panel title={t.staff.handled}>
        <p className="flex items-center gap-2 text-sm font-medium text-success">
          <CircleCheck className="size-4" /> {t.staff.sent}
        </p>
        <p className="text-sm whitespace-pre-wrap">{ticket.final_reply}</p>
      </Panel>
    );
  }

  return (
    <Panel title={t.staff.reply}>
      <p className="flex gap-2 text-xs text-muted-foreground">
        <Bot className="size-4 shrink-0" /> {ticket.covered ? t.staff.replyHint : t.staff.noDraft}
      </p>
      <Textarea
        value={reply}
        onChange={(event) => onChange(event.target.value)}
        rows={8}
        aria-label={t.staff.reply}
        className="text-[0.95rem] leading-relaxed"
      />
      <div className="flex justify-end">
        <Button
          onClick={() => send.mutate(reply.trim())}
          disabled={!reply.trim() || send.isPending}
        >
          <Send /> {t.staff.send}
        </Button>
      </div>
    </Panel>
  );
}

function OfficeSelect({ ticket }: { ticket: StoredTicket }) {
  const { t } = usePreferences();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const { data: me } = useQuery(meOptions());
  const reassign = useMutation({
    ...staffReassignMutation(),
    onSuccess: async (moved) => {
      toast.success(t.staff.moved, { description: t.offices[moved.office] });
      // Office staff can no longer open it (the server answers 404): back to their queue.
      if (me?.office && me.office !== moved.office) await navigate({ to: "/staff" });
    },
    onError: () => toast.error(t.staff.moveError),
    onSettled: () => queryClient.invalidateQueries(),
  });
  const offices = Object.keys(t.offices) as OfficeId[];
  return (
    <Select
      value={ticket.office}
      onValueChange={(value) => {
        const office = offices.find((o) => o === value);
        if (office) reassign.mutate({ path: { ticket_id: ticket.id }, body: { office } });
      }}
      items={t.offices}
    >
      <SelectTrigger
        // Wraps instead of cutting the name off on a narrow screen.
        className="w-full min-w-0 whitespace-normal *:data-[slot=select-value]:line-clamp-none data-[size=default]:h-auto data-[size=default]:min-h-8"
        aria-label={t.staff.reassign}
      >
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {offices.map((name) => (
          <SelectItem key={name} value={name}>
            {t.offices[name]}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

/** Two columns on a wide screen. On a narrow one the reply box comes right after the student's
 *  message, in the page itself, so it is also read and tabbed to in that order. The edited reply
 *  lives here, so turning a tablet does not lose it. */
function TicketColumns({ ticket }: { ticket: StoredTicket }) {
  const { t } = usePreferences();
  const wide = useMediaQuery("(min-width: 64rem)"); // Tailwind's lg
  const [reply, setReply] = useState(ticket.covered ? ticket.draft : "");

  const message = (
    <Panel title={t.staff.studentMessage}>
      <p className="text-[0.95rem] leading-relaxed whitespace-pre-wrap">{ticket.text}</p>
      {ticket.details != null && (
        // Ask-back (ADR 0023): the draft already uses the message and this answer.
        <div className="space-y-1 border-l-2 pl-3">
          <p className="text-xs text-muted-foreground">{t.staff.assistantAsked}</p>
          <p className="text-sm italic">{ticket.follow_up}</p>
          <p className="pt-1 text-xs text-muted-foreground">{t.staff.studentDetails}</p>
          <p className="text-[0.95rem] whitespace-pre-wrap">{ticket.details}</p>
        </div>
      )}
      <p className="text-xs text-muted-foreground uppercase">{ticket.language}</p>
    </Panel>
  );
  const editor = <ReplyEditor ticket={ticket} reply={reply} onChange={setReply} />;
  const analysis = (
    <>
      <Panel title={t.staff.whyForwarded}>
        <ReasonList reasons={ticket.reasons} />
      </Panel>
      <Panel title={t.staff.aiAnalysis}>
        <dl className="grid grid-cols-2 gap-3 text-sm">
          <div>
            <dt className="text-xs text-muted-foreground">{t.staff.category}</dt>
            <dd className="font-medium">{t.categories[ticket.category]}</dd>
          </div>
          {/* its own row: office names are long */}
          <div className="col-span-2">
            <dt className="text-xs text-muted-foreground">{t.staff.reassign}</dt>
            <dd className="pt-1">
              <OfficeSelect ticket={ticket} />
            </dd>
          </div>
        </dl>
        <blockquote className="border-l-2 pl-3 text-sm text-muted-foreground italic">
          {ticket.ai_reason}
          <footer className="mt-1 text-xs not-italic">{t.staff.aiReasonNote}</footer>
        </blockquote>
      </Panel>
      <TicketHistory ticketId={ticket.id} />
    </>
  );
  const material = (
    <>
      {ticket.general_help && (
        <Panel title={t.staff.generalHelp}>
          <p className="text-sm whitespace-pre-wrap">{ticket.general_help}</p>
          <p className="text-xs text-muted-foreground">{t.staff.generalHelpNote}</p>
        </Panel>
      )}
      <Panel title={t.staff.sourcesUsed}>
        {ticket.sources.length > 0 ? (
          <ul className="space-y-2">
            {ticket.sources.map((source) => (
              <SourceItem key={source.id} source={source} />
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted-foreground">{t.staff.noSources}</p>
        )}
      </Panel>
    </>
  );

  if (!wide) {
    return (
      <div className="space-y-6">
        {message}
        {editor}
        {analysis}
        {material}
      </div>
    );
  }
  return (
    <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)] gap-6">
      <div className="space-y-6">
        {message}
        {analysis}
      </div>
      <div className="space-y-6">
        {editor}
        {material}
      </div>
    </div>
  );
}

export function TicketPage() {
  const { language, t } = usePreferences();
  const { ticketId } = useParams({ from: "/staff/tickets/$ticketId" });
  const path = { ticket_id: Number(ticketId) };
  const query = useQuery({
    queryKey: staffGetQueryKey({ path }),
    queryFn: async () => {
      const { data, error, response } = await staffGet({ path });
      if (data) return data;
      // 404: no such ticket, or another office's. 422: the address holds no number.
      if (response?.status === 404 || response?.status === 422) return null;
      throw error; // asleep, busy or offline: the ticket may well exist
    },
  });
  const ticket = query.data;

  if (query.isPending) {
    return (
      <main className="mx-auto max-w-6xl space-y-6 px-4 py-8 lg:px-8">
        <Skeleton className="h-8 w-40" />
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <Skeleton className="h-64" />
          <Skeleton className="h-64" />
        </div>
      </main>
    );
  }

  if (query.isError && !ticket) {
    return (
      <main>
        <LoadError message={t.staff.ticketError} onRetry={() => query.refetch()} />
      </main>
    );
  }

  if (!ticket) {
    return (
      <main className="px-4 py-16 text-center text-sm text-muted-foreground">
        #{ticketId}: {t.staff.notFound}{" "}
        <Link to="/staff" className="underline">
          {t.staff.back}
        </Link>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-8 lg:px-8">
      <div className="space-y-3">
        <Link
          to="/staff"
          className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="size-4" /> {t.staff.back}
        </Link>
        <div className="flex flex-wrap items-center gap-2.5">
          <h1 className="font-heading text-2xl font-bold tracking-tight tabular-nums">
            #{ticket.id}
          </h1>
          <PriorityBadge priority={ticket.priority} />
          {ticket.escalate && (
            <span className="inline-flex items-center gap-1 text-xs font-medium text-destructive">
              <ShieldAlert className="size-3.5" /> {t.staff.escalated}
            </span>
          )}
          {ticket.human_requested_at && (
            <span className="inline-flex items-center gap-1 text-xs font-medium text-warning-foreground dark:text-warning">
              <UserRound className="size-3.5" /> {t.staff.humanRequested}
            </span>
          )}
          <span className="text-sm text-muted-foreground">
            {t.staff.received} {timeAgo(ticket.created_at, language)}
          </span>
        </div>
      </div>

      <TicketColumns key={ticket.id} ticket={ticket} />
    </main>
  );
}
