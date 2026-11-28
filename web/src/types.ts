export interface ComboJson {
  type: string;
  key: number;
  size: number;
  label: string;
}

export interface PlayJson {
  seat: number;
  pass: boolean;
  combo: ComboJson | null;
  cards: number[];
}

export interface TributeJson {
  payer: number;
  receiver: number;
  card: number;
  returned: number | null;
}

export interface HandResultJson {
  finish: number[];
  winning_team: number;
  gain: number;
  levels_after: number[];
  game_won: boolean;
}

export interface GameView {
  seat: number | null;
  phase: "return_tribute" | "play" | "hand_over" | "game_over";
  hand_number: number;
  level: number;
  level_team: number;
  levels: number[];
  hand: number[];
  wilds: number[];
  card_counts: number[];
  finished: number[];
  turn: number | null;
  trick: PlayJson[];
  last_play: PlayJson | null;
  hand_plays: PlayJson[];
  tributes: TributeJson[];
  anti_tribute: boolean;
  pending_returns: Record<string, number>;
  returnable: number[];
  can_pass: boolean;
  results: HandResultJson[];
  winner: number | null;
}

export interface SeatJson {
  name: string;
  bot: string | null;
  online: boolean;
}

export interface RoomState {
  type: "state";
  room: {
    id: string;
    seats: (SeatJson | null)[];
    spectators: string[];
    chat: { name: string; text: string; t: number }[];
    bots: Record<string, string>;
  };
  you: { seat: number | null; name: string };
  game: GameView | null;
  hint: { cards: number[]; combo: ComboJson } | null;
}

export interface ChooseMsg {
  type: "choose";
  cards: number[];
  options: ComboJson[];
}
