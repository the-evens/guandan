// Display helpers only: all rule checks happen on the server.

const SUIT_SYMBOLS = ["♠", "♥", "♣", "♦"];
const RANK_NAMES: Record<number, string> = { 11: "J", 12: "Q", 13: "K", 14: "A" };

export interface Face {
  rank: number; // 2..14, 16 small joker, 17 big joker
  suit: number; // 0..3, 4 for jokers
}

export function face(card: number): Face {
  const i = card % 54;
  if (i === 52) return { rank: 16, suit: 4 };
  if (i === 53) return { rank: 17, suit: 4 };
  return { rank: 2 + Math.floor(i / 4), suit: i % 4 };
}

export function rankName(rank: number): string {
  if (rank === 16) return "Joker";
  if (rank === 17) return "JOKER";
  return RANK_NAMES[rank] ?? String(rank);
}

export function suitSymbol(suit: number): string {
  return SUIT_SYMBOLS[suit] ?? "";
}

export function isRed(card: number): boolean {
  const f = face(card);
  return f.rank === 17 || f.suit === 1 || f.suit === 3;
}

export function isWild(card: number, level: number): boolean {
  const f = face(card);
  return f.rank === level && f.suit === 1;
}

export function cardLabel(card: number): string {
  const f = face(card);
  if (f.rank >= 16) return f.rank === 16 ? "small joker" : "big joker";
  return rankName(f.rank) + suitSymbol(f.suit);
}

export const TEAM_NAMES = ["Team A", "Team B"];
export const teamOf = (seat: number) => seat % 2;
export const levelName = (level: number) => RANK_NAMES[level] ?? String(level);
export const PLACE = ["1st", "2nd", "3rd", "4th"];
