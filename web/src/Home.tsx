import { useState } from "react";
import { saveName } from "./useRoom";

interface Props {
  name: string;
  setName: (n: string) => void;
  roomId: string | null;
  onEnter: (id: string) => void;
}

export default function Home({ name, setName, roomId, onEnter }: Props) {
  const [draft, setDraft] = useState(name);
  const [busy, setBusy] = useState(false);

  async function enter(e: React.FormEvent) {
    e.preventDefault();
    const n = draft.trim();
    if (!n) return;
    saveName(n);
    setName(n);
    if (roomId) {
      onEnter(roomId);
      return;
    }
    setBusy(true);
    try {
      const res = await fetch("/api/rooms", { method: "POST" });
      const { id } = await res.json();
      onEnter(id);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="home">
      <h1>
        掼蛋 <span>Guandan</span>
      </h1>
      <p className="tagline">Two decks, two teams, one race from 2 to A. Play with friends or bots.</p>
      <form onSubmit={enter} className="home-form">
        <label>
          Your name
          <input
            autoFocus
            value={draft}
            maxLength={24}
            onChange={(e) => setDraft(e.target.value)}
            placeholder="e.g. Lin"
          />
        </label>
        <button type="submit" disabled={busy || !draft.trim()}>
          {roomId ? `Join room ${roomId}` : "Create a room"}
        </button>
      </form>
      <section className="rules">
        <h2>Quick rules</h2>
        <ul>
          <li>Partners sit opposite. Get rid of all 27 cards; your team wants 1st place and your partner close behind.</li>
          <li>Ranks: 2 … K, A, then the <b>level card</b>, small joker, big joker. The two hearts of the level rank are <b>wild</b> (★).</li>
          <li>Combos: single, pair, triple, full house, 5-card straight, 3 consecutive pairs, 2 consecutive triples.</li>
          <li>Bombs beat everything: 4 &lt; 5 of a kind &lt; straight flush &lt; 6 … 10 of a kind &lt; 4 jokers.</li>
          <li>Winning a hand moves your level up by 3, 2 or 1 depending on where your partner finished. Win at A to win the game.</li>
          <li>The losers pay tribute: their best card goes to the winner, who gives back a card of 10 or lower.</li>
        </ul>
      </section>
    </main>
  );
}
