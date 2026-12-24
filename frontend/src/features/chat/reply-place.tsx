import { Link } from "@tanstack/react-router";
import { usePreferences } from "@/app/preferences";
import { loadMyTickets } from "@/lib/my-tickets";

/** Where the staff reply will appear. The app has no address to write to: only "My tickets" in the
 *  browser that saved the ticket shows it, so a browser that could not save it is told so. */
export function ReplyPlace({ ticketId }: { ticketId: number }) {
  const { t } = usePreferences();
  if (!loadMyTickets().some((ticket) => ticket.id === ticketId)) return <>{t.replyNotSaved}</>;
  const [before, after] = t.replyPlace;
  return (
    <>
      {before}
      <Link to="/my-tickets" className="underline underline-offset-2">
        {t.myTickets}
      </Link>
      {after}
    </>
  );
}
