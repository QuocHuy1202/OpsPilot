import { useEffect, useRef, useState } from "react";
import { getStoredToken } from "./api-client";
import { env } from "./env";

export interface StreamedInvestigationEvent {
  sequence: number;
  event_type: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export type StreamStatus = "idle" | "connecting" | "live" | "reconnecting" | "closed" | "error";

interface UseInvestigationStreamOptions {
  workspaceId?: string;
  investigationId?: string;
  enabled: boolean;
  onEvent?: (event: StreamedInvestigationEvent) => void;
}

/**
 * Streams investigation SSE events via authenticated fetch() + ReadableStream
 * with Last-Event-ID resume, bounded exponential backoff, and sequence deduplication.
 * Never passes auth tokens in URL query parameters.
 */
export function useInvestigationStream({
  workspaceId,
  investigationId,
  enabled,
  onEvent,
}: UseInvestigationStreamOptions) {
  const [events, setEvents] = useState<StreamedInvestigationEvent[]>([]);
  const [status, setStatus] = useState<StreamStatus>("idle");
  const lastSeqRef = useRef<number>(0);
  const seenRef = useRef<Set<number>>(new Set());
  const onEventRef = useRef(onEvent);
  onEventRef.current = onEvent;

  useEffect(() => {
    setEvents([]);
    lastSeqRef.current = 0;
    seenRef.current = new Set();

    if (!enabled || !workspaceId || !investigationId) {
      setStatus("idle");
      return;
    }

    let cancelled = false;
    let attempt = 0;
    let controller: AbortController | null = null;

    const connect = async () => {
      if (cancelled) return;
      controller = new AbortController();
      setStatus(attempt === 0 ? "connecting" : "reconnecting");

      const token = getStoredToken() ?? "";
      const headers: Record<string, string> = {
        Accept: "text/event-stream",
      };
      if (token) headers.Authorization = `Bearer ${token}`;
      if (lastSeqRef.current > 0) headers["Last-Event-ID"] = String(lastSeqRef.current);

      try {
        const res = await fetch(
          `${env.apiBaseUrl}/api/v1/workspaces/${workspaceId}/investigations/${investigationId}/events`,
          { headers, signal: controller.signal },
        );
        if (!res.ok || !res.body) {
          throw new Error(`SSE HTTP ${res.status}`);
        }
        setStatus("live");
        attempt = 0;

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (!cancelled) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const frames = buffer.split("\n\n");
          buffer = frames.pop() ?? "";

          for (const frame of frames) {
            const dataLines = frame
              .split("\n")
              .filter((line) => line.startsWith("data:"))
              .map((line) => line.slice(5).trim());
            if (dataLines.length === 0) continue;
            try {
              const parsed = JSON.parse(dataLines.join("\n")) as StreamedInvestigationEvent;
              if (!seenRef.current.has(parsed.sequence)) {
                seenRef.current.add(parsed.sequence);
                lastSeqRef.current = Math.max(lastSeqRef.current, parsed.sequence);
                setEvents((prev) => [...prev, parsed]);
                onEventRef.current?.(parsed);
              }
            } catch {
              // ignore malformed SSE frame
            }
          }
        }
        if (!cancelled) setStatus("closed");
      } catch (err) {
        if (cancelled || (err instanceof DOMException && err.name === "AbortError")) return;
        attempt += 1;
        if (attempt > 4) {
          setStatus("error");
          return;
        }
        const delayMs = Math.min(1000 * 2 ** (attempt - 1), 8000);
        setStatus("reconnecting");
        setTimeout(() => {
          if (!cancelled) void connect();
        }, delayMs);
      }
    };

    void connect();
    return () => {
      cancelled = true;
      controller?.abort();
    };
  }, [workspaceId, investigationId, enabled]);

  return { events, status };
}
