import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { api } from "../api";
import type { MarketSnapshot } from "../types";

/**
 * Latest market snapshot, pushed by the server as it refreshes (server-sent
 * events). The first snapshot is fetched normally so the page fills at once;
 * the browser's EventSource reconnects by itself if the connection drops.
 */
export function useMarketStream() {
  const client = useQueryClient();
  const initial = useQuery({ queryKey: ["market-snapshot"], queryFn: api.marketSnapshot, refetchInterval: false,
    retry: 2 });
  const [live, setLive] = useState(false);

  useEffect(() => {
    const source = new EventSource("/api/market/stream");
    source.onopen = () => setLive(true);
    source.onerror = () => setLive(false);
    source.onmessage = (event) => {
      client.setQueryData<MarketSnapshot>(["market-snapshot"], JSON.parse(event.data));
      setLive(true);
    };
    return () => source.close();
  }, [client]);

  return { snapshot: initial.data, error: initial.error, live };
}
