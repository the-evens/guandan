"""The DanZero Q-network: an MLP from (state, action) features to Q(s, a)."""

from __future__ import annotations

from pathlib import Path

import torch
from torch import nn

from .features import INPUT_DIM

# Fig. 4 of the paper shows "several layers of MLP" without stating widths in the
# text; we use the DouZero-style 5 x 512 trunk.
HIDDEN = (512, 512, 512, 512, 512)


class QNetwork(nn.Module):
    def __init__(self, hidden: tuple[int, ...] = HIDDEN):
        super().__init__()
        layers: list[nn.Module] = []
        d = INPUT_DIM
        for h in hidden:
            layers += [nn.Linear(d, h), nn.Tanh()]
            d = h
        layers.append(nn.Linear(d, 1))
        self.net = nn.Sequential(*layers)
        self.hidden = hidden

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x).squeeze(-1)


def save_checkpoint(model: QNetwork, path: str | Path, **meta) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    torch.save({"hidden": model.hidden, "state_dict": model.state_dict(), **meta}, tmp)
    tmp.replace(path)


def load_checkpoint(path: str | Path) -> tuple[QNetwork, dict]:
    ckpt = torch.load(path, map_location="cpu", weights_only=False)
    model = QNetwork(tuple(ckpt.get("hidden", HIDDEN)))
    model.load_state_dict(ckpt["state_dict"])
    model.eval()
    return model, ckpt
