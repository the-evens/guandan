import { useEffect, useState } from "react";
import Home from "./Home";
import Room from "./Room";
import { savedName } from "./useRoom";

function roomFromPath(): string | null {
  const m = location.pathname.match(/^\/r\/([a-z0-9]+)/i);
  return m ? m[1].toLowerCase() : null;
}

export default function App() {
  const [roomId, setRoomId] = useState(roomFromPath);
  const [name, setName] = useState(savedName);

  useEffect(() => {
    const onPop = () => setRoomId(roomFromPath());
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const go = (id: string | null) => {
    history.pushState(null, "", id ? `/r/${id}` : "/");
    setRoomId(id);
  };

  if (!roomId || !name) {
    return <Home name={name} setName={setName} roomId={roomId} onEnter={go} />;
  }
  return <Room roomId={roomId} name={name} onLeave={() => go(null)} />;
}
