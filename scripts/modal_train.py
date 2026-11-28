"""Train DanZero on Modal: one container, GPU learner + many CPU self-play actors.

    uv run --with 'modal[api-proxy-support]' modal run --detach scripts/modal_train.py --hours 6
    uv run --with 'modal[api-proxy-support]' modal volume get danzero-checkpoints danzero.pt \
        danzero/danzero/checkpoints/

Checkpoints and logs go to the ``danzero-checkpoints`` volume. Every
``eval_every`` minutes the latest checkpoint is evaluated against GreedyBot and
RandomBot and the result is appended to ``eval.log`` there.
"""

from __future__ import annotations

import pathlib

import modal

ROOT = pathlib.Path(__file__).resolve().parent.parent
CPUS = 32

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("torch==2.5.1", "numpy==2.1.3")
    .add_local_dir(ROOT / "engine" / "guandan", "/pkg/guandan")
    .add_local_dir(ROOT / "bots" / "guandan_bots", "/pkg/guandan_bots")
    .add_local_dir(ROOT / "danzero" / "danzero", "/pkg/danzero", ignore=["checkpoints"])
)
volume = modal.Volume.from_name("danzero-checkpoints", create_if_missing=True)
app = modal.App("danzero", image=image)


@app.function(
    gpu=["L4", "A10G"], cpu=CPUS, memory=32768, timeout=24 * 3600, volumes={"/ckpt": volume}
)
def train(
    hours: float = 6.0,
    actors: int = CPUS - 3,
    eval_every: float = 30,
    resume: bool = True,
    extra: str = "",
):
    import os
    import shutil
    import subprocess
    import sys
    import time

    env = {**os.environ, "PYTHONPATH": "/pkg", "OMP_NUM_THREADS": "1"}
    cmd = [
        sys.executable, "-m", "danzero.train",
        "--actors", str(actors), "--hours", str(hours), "--device", "cuda",
        "--save-every", "300", "--log-every", "60",
        "--out", "/ckpt/danzero.pt", "--log", "/ckpt/train.log",
    ]  # fmt: skip
    cmd += extra.split()
    if resume:
        cmd.append("--resume")
    proc = subprocess.Popen(cmd, env=env)
    last_eval = time.time()
    while proc.poll() is None:
        time.sleep(30)
        volume.commit()
        if time.time() - last_eval > eval_every * 60 and os.path.exists("/ckpt/danzero.pt"):
            last_eval = time.time()
            stamp = time.strftime("%Y%m%d-%H%M")
            snap = f"/ckpt/snapshots/danzero-{stamp}.pt"
            os.makedirs("/ckpt/snapshots", exist_ok=True)
            shutil.copy("/ckpt/danzero.pt", snap)
            for opp, games in (("greedy", 100), ("random", 20)):
                out = subprocess.run(
                    [sys.executable, "-m", "danzero.evaluate", "--a", snap, "--b", opp,
                     "--games", str(games)],
                    env=env, capture_output=True, text=True,
                )  # fmt: skip
                line = f"{stamp} {(out.stdout or out.stderr).strip()}"
                print(line, flush=True)
                with open("/ckpt/eval.log", "a") as f:
                    f.write(line + "\n")
    volume.commit()
    return proc.returncode


@app.local_entrypoint()
def main(
    hours: float = 6.0,
    resume: bool = True,
    eval_every: float = 30,
    wait: bool = False,
    extra: str = "",
):
    """Spawn the job and return (use with ``--detach``); ``--wait`` blocks until it ends.

    ``--extra "--lr 2e-4 ..."`` is passed through to ``danzero.train``.
    """
    call = train.spawn(hours=hours, resume=resume, eval_every=eval_every, extra=extra)
    print("spawned", call.object_id)
    if wait:
        print("exit code", call.get())
