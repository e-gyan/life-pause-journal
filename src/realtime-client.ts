import {
  createRealtimeClient,
  type LiveQuerySnapshot,
  type LiveQueryState,
  type RealtimeClient,
  type SealedLiveQuery,
} from "@neon/realtime/client";

export interface CaptureLiveRow {
  id: string;
  entry_date: string;
  captured_at: string;
  modality: string;
  domain: string;
  sentiment_score: number | null;
  is_pinned: boolean;
}

interface ConnectOptions {
  realtimeUrl: string;
  sealedQuery: SealedLiveQuery<CaptureLiveRow>;
  refreshQuery: () => Promise<SealedLiveQuery<CaptureLiveRow> | null>;
  onChange: (snapshot: LiveQuerySnapshot<CaptureLiveRow>) => void;
  onStatus?: (state: LiveQueryState) => void;
}

const RENEW_EARLY_MS = 10_000;
const RETRY_MS = 2_000;

let activeClient: RealtimeClient | null = null;
let activeCleanup: (() => void) | null = null;

export function disconnect(): void {
  if (activeCleanup) {
    activeCleanup();
    activeCleanup = null;
  }
  if (activeClient) {
    activeClient.close();
    activeClient = null;
  }
}

export function connect(options: ConnectOptions): () => void {
  disconnect();

  const client = createRealtimeClient({
    url: options.realtimeUrl,
    logLevel: "warn",
  });
  activeClient = client;

  const subscription = client.subscribe(options.sealedQuery);
  let stopped = false;
  let timer: ReturnType<typeof setTimeout> | undefined;

  const schedule = (delayMs: number) => {
    if (timer) clearTimeout(timer);
    if (!stopped) {
      timer = setTimeout(renew, delayMs);
    }
  };

  const scheduleBeforeExpiry = (expiresAt: number) => {
    schedule(Math.max(0, expiresAt - Date.now() - RENEW_EARLY_MS));
  };

  const renew = async () => {
    if (stopped) return;
    try {
      const next = await options.refreshQuery();
      if (!next || stopped) {
        stop();
        return;
      }
      scheduleBeforeExpiry(next.expiresAt);
      await subscription.renew(next);
    } catch {
      if (!stopped) schedule(RETRY_MS);
    }
  };

  const stop = () => {
    stopped = true;
    if (timer) clearTimeout(timer);
    subscription.unsubscribe();
    client.close();
    if (activeClient === client) activeClient = null;
  };

  subscription.onChange((snapshot) => {
    options.onChange(snapshot);
  });

  if (options.onStatus) {
    subscription.onStateChange((state) => {
      options.onStatus?.(state);
    });
  }

  scheduleBeforeExpiry(options.sealedQuery.expiresAt);
  activeCleanup = stop;
  return stop;
}

declare global {
  interface Window {
    LPJRealtime?: {
      connect: typeof connect;
      disconnect: typeof disconnect;
    };
  }
}

if (typeof window !== "undefined") {
  window.LPJRealtime = { connect, disconnect };
}
