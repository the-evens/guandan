import { useCallback, useEffect, useRef, useState } from "react";
import type { ChooseMsg, RoomState } from "./types";

const TOKEN_KEY = "guandan.token";
export const NAME_KEY = "guandan.name";

function storage(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function store(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* private mode: the token just won't survive a reload */
  }
}

export function savedName(): string {
  return storage(NAME_KEY) ?? "";
}

export function saveName(name: string) {
  store(NAME_KEY, name);
}

export type Send = (msg: Record<string, unknown>) => void;

export function useRoom(roomId: string, name: string) {
  const [state, setState] = useState<RoomState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [choose, setChoose] = useState<ChooseMsg | null>(null);
  const [connected, setConnected] = useState(false);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    let closed = false;
    let retry = 0;
    let timer: number | undefined;

    function connect() {
      const proto = location.protocol === "https:" ? "wss" : "ws";
      const ws = new WebSocket(`${proto}://${location.host}/ws/${roomId}`);
      wsRef.current = ws;
      ws.onopen = () => {
        retry = 0;
        setConnected(true);
        ws.send(JSON.stringify({ type: "hello", token: storage(TOKEN_KEY), name }));
      };
      ws.onmessage = (ev) => {
        const msg = JSON.parse(ev.data);
        if (msg.type === "welcome") store(TOKEN_KEY, msg.token);
        else if (msg.type === "state") setState(msg);
        else if (msg.type === "error") setError(msg.message);
        else if (msg.type === "choose") setChoose(msg);
      };
      ws.onclose = () => {
        setConnected(false);
        if (closed) return;
        retry += 1;
        timer = window.setTimeout(connect, Math.min(5000, 300 * 2 ** retry));
      };
    }
    connect();
    return () => {
      closed = true;
      window.clearTimeout(timer);
      wsRef.current?.close();
    };
  }, [roomId, name]);

  useEffect(() => {
    if (!error) return;
    const t = window.setTimeout(() => setError(null), 3500);
    return () => window.clearTimeout(t);
  }, [error]);

  const send: Send = useCallback((msg) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(msg));
  }, []);

  return { state, error, choose, setChoose, connected, send };
}
