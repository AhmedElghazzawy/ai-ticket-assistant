// One cache of server data for the whole app (also used by the router's login check).
import { QueryClient } from "@tanstack/react-query";

/** FastAPI refused the request (401, 404...) with {"detail": ...}: asking again changes nothing. */
function isRefusal(error: unknown): boolean {
  return typeof error === "object" && error !== null && "detail" in error;
}

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      // One more try after a dropped connection or a server that is still waking up.
      retry: (failures, error) => failures < 1 && !isRefusal(error),
    },
  },
});
