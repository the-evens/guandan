import { useState } from "react";
import { TEAM_NAMES, teamOf } from "./cards";
import Table from "./Table";
import { useRoom, type Send } from "./useRoom";
import type { RoomState } from "./types";

interface Props {
  roomId: string;
  name: string;
  onLeave: () => void;
}

export default function Room({ roomId, name, onLeave }: Props) {
  const { state, error, choose, setChoose, connected, send } = useRoom(roomId, name);

  return (
    <div className="room">
      <header className="topbar">
        <button className="link" onClick={onLeave}>
          ← Guandan
        </button>
        <span className="room-id">Room {roomId}</span>
        <CopyLink />
        <span className={connected ? "dot on" : "dot"} title={connected ? "connected" : "reconnecting"} />
      </header>
      {error && <div className="toast">{error}</div>}
      {!state ? (
        <p className="center muted">Connecting…</p>
      ) : state.game && state.game.phase !== "game_over" ? (
        <Table state={state} send={send} choose={choose} clearChoose={() => setChoose(null)} />
      ) : (
        <>
          {state.game && <Table state={state} send={send} choose={null} clearChoose={() => {}} />}
          <Lobby state={state} send={send} />
        </>
      )}
      {state && <Chat state={state} send={send} />}
    </div>
  );
}

function CopyLink() {
  const [copied, setCopied] = useState(false);
  return (
    <button
      className="small-btn"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(location.href);
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        } catch {
          /* clipboard blocked */
        }
      }}
    >
      {copied ? "Copied!" : "Copy invite link"}
    </button>
  );
}

function Lobby({ state, send }: { state: RoomState; send: Send }) {
  const [bot, setBot] = useState(Object.keys(state.room.bots)[0] ?? "random");
  const { seats } = state.room;
  const mySeat = state.you.seat;
  const full = seats.every(Boolean);
  const over = state.game?.phase === "game_over";

  return (
    <section className="lobby">
      <h2>{over ? "Play again?" : "Choose a seat"}</h2>
      <p className="muted">Partners sit opposite each other: seats 1 & 3 are {TEAM_NAMES[0]}, seats 2 & 4 are {TEAM_NAMES[1]}.</p>
      <div className="seat-grid">
        {seats.map((s, i) => (
          <div key={i} className={`seat-card team${teamOf(i)}`} style={{ gridArea: `s${i}` }}>
            <div className="seat-title">
              Seat {i + 1} · {TEAM_NAMES[teamOf(i)]}
            </div>
            {s ? (
              <>
                <div className="seat-name">
                  {s.bot ? "🤖 " : ""}
                  {s.name}
                  {i === mySeat && " (you)"}
                  {!s.online && <span className="muted"> · offline</span>}
                </div>
                {s.bot && <button onClick={() => send({ type: "remove_bot", seat: i })}>Remove bot</button>}
                {i === mySeat && <button onClick={() => send({ type: "stand" })}>Stand up</button>}
              </>
            ) : (
              <div className="seat-actions">
                <button onClick={() => send({ type: "sit", seat: i })}>Sit here</button>
                <button className="secondary" onClick={() => send({ type: "add_bot", seat: i, bot })}>
                  Add bot
                </button>
              </div>
            )}
          </div>
        ))}
      </div>
      {Object.keys(state.room.bots).length > 1 && (
        <label className="bot-pick">
          Bot type{" "}
          <select value={bot} onChange={(e) => setBot(e.target.value)}>
            {Object.entries(state.room.bots).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
      )}
      <button className="primary" disabled={!full || mySeat === null} onClick={() => send({ type: "start" })}>
        {mySeat === null ? "Sit down to start" : full ? (over ? "New game" : "Start game") : "Fill all 4 seats to start"}
      </button>
      {state.room.spectators.length > 0 && (
        <p className="muted">Watching: {state.room.spectators.join(", ")}</p>
      )}
    </section>
  );
}

function Chat({ state, send }: { state: RoomState; send: Send }) {
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  return (
    <aside className={open ? "chat open" : "chat"}>
      <button className="chat-toggle" onClick={() => setOpen(!open)}>
        Chat{state.room.chat.length ? ` (${state.room.chat.length})` : ""}
      </button>
      {open && (
        <>
          <div className="chat-log">
            {state.room.chat.map((m, i) => (
              <div key={i}>
                <b>{m.name}:</b> {m.text}
              </div>
            ))}
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (text.trim()) send({ type: "chat", text });
              setText("");
            }}
          >
            <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Say something" />
          </form>
        </>
      )}
    </aside>
  );
}
