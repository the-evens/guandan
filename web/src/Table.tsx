import { useEffect, useMemo, useState } from "react";
import Card from "./Card";
import { PLACE, TEAM_NAMES, cardLabel, face, levelName, teamOf } from "./cards";
import type { Send } from "./useRoom";
import type { ChooseMsg, GameView, PlayJson, RoomState } from "./types";

interface Props {
  state: RoomState;
  send: Send;
  choose: ChooseMsg | null;
  clearChoose: () => void;
}

const POSITIONS = ["bottom", "right", "top", "left"] as const;

export default function Table({ state, send, choose, clearChoose }: Props) {
  const g = state.game!;
  const me = state.you.seat;
  const view = me ?? 0;
  const names = state.room.seats.map((s, i) => s?.name ?? `Seat ${i + 1}`);
  const [selected, setSelected] = useState<Set<number>>(new Set());

  // Drop selected cards that are no longer in hand (played, tributed, new deal).
  useEffect(() => {
    setSelected((sel) => {
      const hand = new Set(g.hand);
      const next = new Set([...sel].filter((c) => hand.has(c)));
      return next.size === sel.size ? sel : next;
    });
  }, [g.hand]);

  const myTurn = g.phase === "play" && me !== null && g.turn === me;
  const mustReturn = g.phase === "return_tribute" && me !== null && String(me) in g.pending_returns;
  const returnable = new Set(g.returnable);

  function toggle(c: number) {
    setSelected((sel) => {
      if (mustReturn) return new Set(sel.has(c) ? [] : [c]);
      const next = new Set(sel);
      if (next.has(c)) next.delete(c);
      else next.add(c);
      return next;
    });
  }

  function play() {
    const cards = [...selected];
    const hint = state.hint;
    const isHint = hint && hint.cards.length === cards.length && hint.cards.every((c) => selected.has(c));
    send({ type: "play", cards, ...(isHint ? { combo: hint.combo } : {}) });
  }

  return (
    <div className="table">
      <div className="felt">
        {[0, 1, 2, 3].map((seat) => {
          const pos = POSITIONS[(seat - view + 4) % 4];
          if (pos === "bottom" && me !== null) return null;
          return (
            <SeatPanel key={seat} g={g} seat={seat} name={names[seat]} pos={pos} bot={!!state.room.seats[seat]?.bot} />
          );
        })}
        <Center g={g} names={names} />
        {me !== null && (
          <div className="pos-bottom-play">
            <TrickCards g={g} seat={me} />
          </div>
        )}
      </div>

      {me !== null && (
        <div className={`my-area${myTurn || mustReturn ? " active" : ""}`}>
          <div className="my-status">
            <b>{names[me]}</b> · {TEAM_NAMES[teamOf(me)]}
            {g.finished.includes(me) && <span className="badge">{PLACE[g.finished.indexOf(me)]}</span>}
            <span className="muted"> · {g.hand.length} cards</span>
            {myTurn && <span className="your-turn">Your turn{g.last_play ? "" : " to lead"}</span>}
            {mustReturn && (
              <span className="your-turn">
                Pick a card (10 or lower) to give back to {names[g.pending_returns[String(me)]]}
              </span>
            )}
          </div>
          <Hand
            g={g}
            selected={selected}
            toggle={toggle}
            enabled={(c) => (mustReturn ? returnable.has(c) : true)}
          />
          <div className="actions">
            {mustReturn ? (
              <button
                className="primary"
                disabled={selected.size !== 1}
                onClick={() => send({ type: "return", card: [...selected][0] })}
              >
                Give back card
              </button>
            ) : (
              <>
                <button className="primary" disabled={!myTurn || selected.size === 0} onClick={play}>
                  Play
                </button>
                <button disabled={!myTurn || !g.can_pass} onClick={() => send({ type: "pass" })}>
                  Pass
                </button>
                <button
                  className="secondary"
                  disabled={!myTurn || !state.hint}
                  onClick={() => state.hint && setSelected(new Set(state.hint.cards))}
                >
                  Hint
                </button>
              </>
            )}
            <button className="secondary" disabled={selected.size === 0} onClick={() => setSelected(new Set())}>
              Clear
            </button>
          </div>
        </div>
      )}

      {(g.phase === "hand_over" || g.phase === "game_over") && (
        <HandOver g={g} names={names} canDeal={me !== null} send={send} />
      )}

      {choose && (
        <div className="modal-bg" onClick={clearChoose}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h3>Play these cards as…</h3>
            {choose.options.map((o) => (
              <button
                key={`${o.type}-${o.key}`}
                onClick={() => {
                  send({ type: "play", cards: choose.cards, combo: o });
                  clearChoose();
                }}
              >
                {o.label}
              </button>
            ))}
            <button className="secondary" onClick={clearChoose}>
              Cancel
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function lastAction(g: GameView, seat: number): PlayJson | undefined {
  for (let i = g.trick.length - 1; i >= 0; i--) if (g.trick[i].seat === seat) return g.trick[i];
  return undefined;
}

function TrickCards({ g, seat }: { g: GameView; seat: number }) {
  const a = lastAction(g, seat);
  if (!a) return null;
  if (a.pass) return <div className="pass-label">Pass</div>;
  const isTop = g.last_play?.seat === seat && g.last_play.cards.join() === a.cards.join();
  return (
    <div className={`played${isTop ? " top" : ""}`}>
      <div className="cards-row">
        {a.cards.map((c) => (
          <Card key={c} card={c} level={g.level} small />
        ))}
      </div>
      <div className="combo-label">{a.combo?.label}</div>
    </div>
  );
}

function SeatPanel({
  g,
  seat,
  name,
  pos,
  bot,
}: {
  g: GameView;
  seat: number;
  name: string;
  pos: string;
  bot: boolean;
}) {
  const place = g.finished.indexOf(seat);
  const turn = g.turn === seat;
  const count = g.card_counts[seat];
  return (
    <div className={`seat pos-${pos} team${teamOf(seat)}${turn ? " turn" : ""}`}>
      <div className="seat-info">
        <span className="seat-name">
          {bot ? "🤖 " : ""}
          {name}
        </span>
        <span className="team-tag">{TEAM_NAMES[teamOf(seat)]}</span>
        {place >= 0 ? (
          <span className="badge">{PLACE[place]}</span>
        ) : (
          <span className={`count${count <= 10 ? " low" : ""}`}>{count} cards</span>
        )}
      </div>
      <TrickCards g={g} seat={seat} />
    </div>
  );
}

function Center({ g, names }: { g: GameView; names: string[] }) {
  const lastTrickWinner = useMemo(() => {
    if (g.trick.length || !g.hand_plays.length) return null;
    for (let i = g.hand_plays.length - 1; i >= 0; i--) {
      const p = g.hand_plays[i];
      if (!p.pass) return p;
    }
    return null;
  }, [g.trick, g.hand_plays]);

  return (
    <div className="center-info">
      <div className="level-big">
        Level <b>{levelName(g.level)}</b>
      </div>
      <div className="muted">
        {TEAM_NAMES[g.level_team]}'s level · wild: {levelName(g.level)}♥ ★
      </div>
      <div className="levels">
        <span className="team0">
          {TEAM_NAMES[0]}: {levelName(g.levels[0])}
        </span>
        <span className="team1">
          {TEAM_NAMES[1]}: {levelName(g.levels[1])}
        </span>
      </div>
      <div className="muted">Hand {g.hand_number}</div>
      {g.anti_tribute && g.hand_plays.length === 0 && (
        <div className="note">No tribute: the losers hold both big jokers.</div>
      )}
      {g.tributes.length > 0 && g.hand_plays.length === 0 && (
        <div className="note">
          {g.tributes.map((t) => (
            <div key={t.payer}>
              {names[t.payer]} → {names[t.receiver]}: {cardLabel(t.card)}
              {t.returned !== null && <> · back: {cardLabel(t.returned)}</>}
            </div>
          ))}
        </div>
      )}
      {lastTrickWinner && g.phase === "play" && (
        <div className="note">
          {names[lastTrickWinner.seat]} won the trick with {lastTrickWinner.combo?.label.toLowerCase()}
        </div>
      )}
    </div>
  );
}

function Hand({
  g,
  selected,
  toggle,
  enabled,
}: {
  g: GameView;
  selected: Set<number>;
  toggle: (c: number) => void;
  enabled: (c: number) => boolean;
}) {
  // Group the (already level-sorted) hand into columns of equal rank.
  const columns = useMemo(() => {
    const cols: number[][] = [];
    let prev: number | null = null;
    for (const c of g.hand) {
      const f = face(c);
      const key = f.rank === g.level ? 15 : f.rank;
      if (key !== prev) cols.push([]);
      cols[cols.length - 1].push(c);
      prev = key;
    }
    return cols;
  }, [g.hand, g.level]);

  return (
    <div className="hand">
      {columns.map((col, i) => (
        <div className="hand-col" key={i}>
          {col.map((c) => (
            <Card
              key={c}
              card={c}
              level={g.level}
              selected={selected.has(c)}
              disabled={!enabled(c)}
              onClick={() => toggle(c)}
            />
          ))}
        </div>
      ))}
    </div>
  );
}

function HandOver({ g, names, canDeal, send }: { g: GameView; names: string[]; canDeal: boolean; send: Send }) {
  const r = g.results[g.results.length - 1];
  if (!r) return null;
  return (
    <div className="hand-over">
      <h3>
        {r.game_won
          ? `${TEAM_NAMES[r.winning_team]} wins the game! 🎉`
          : `${TEAM_NAMES[r.winning_team]} wins hand ${g.hand_number} (+${r.gain})`}
      </h3>
      <ol>
        {r.finish.map((s) => (
          <li key={s} className={`team${teamOf(s)}`}>
            {names[s]} <span className="muted">({TEAM_NAMES[teamOf(s)]})</span>
          </li>
        ))}
      </ol>
      <p>
        Levels: {TEAM_NAMES[0]} {levelName(r.levels_after[0])} · {TEAM_NAMES[1]} {levelName(r.levels_after[1])}
      </p>
      {g.phase === "hand_over" && canDeal && (
        <button className="primary" onClick={() => send({ type: "next_hand" })}>
          Deal next hand
        </button>
      )}
    </div>
  );
}
