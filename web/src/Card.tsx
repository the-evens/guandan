import { face, isRed, isWild, rankName, suitSymbol } from "./cards";

interface Props {
  card: number;
  level: number;
  selected?: boolean;
  disabled?: boolean;
  small?: boolean;
  onClick?: () => void;
}

export default function Card({ card, level, selected, disabled, small, onClick }: Props) {
  const f = face(card);
  const joker = f.rank >= 16;
  const cls = [
    "card",
    isRed(card) ? "red" : "black",
    selected && "selected",
    disabled && "disabled",
    small && "small",
    joker && "joker",
    isWild(card, level) && "wild",
    f.rank === level && "level",
    onClick && !disabled && "clickable",
  ]
    .filter(Boolean)
    .join(" ");
  return (
    <button type="button" className={cls} onClick={disabled ? undefined : onClick} tabIndex={onClick ? 0 : -1}>
      <span className="corner">
        <span className="rank">{joker ? (f.rank === 17 ? "JOKER" : "joker") : rankName(f.rank)}</span>
        {!joker && <span className="suit">{suitSymbol(f.suit)}</span>}
      </span>
      <span className="pip">{joker ? "🃏" : suitSymbol(f.suit)}</span>
      {isWild(card, level) && <span className="star">★</span>}
    </button>
  );
}
