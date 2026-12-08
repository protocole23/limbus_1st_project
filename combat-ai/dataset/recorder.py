"""플레이 기록 저장 (SQLite).

한 줄 = 한 턴: 관측 벡터, 고른 행동, 보상, 결과, 행동 마스크, 누가 골랐는지(source).
가상 전투에서 사람이 고른 행동(source='human')이나 계산기 정책(source='greedy')을 모아
모방학습 데이터로 쓴다.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Iterator, Optional

import numpy as np

SCHEMA = """
CREATE TABLE IF NOT EXISTS steps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    episode INTEGER NOT NULL,
    turn INTEGER NOT NULL,
    source TEXT NOT NULL,
    obs TEXT NOT NULL,
    mask TEXT NOT NULL,
    action TEXT NOT NULL,
    reward REAL NOT NULL,
    result TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS steps_episode ON steps(episode);
"""


class Recorder:
    def __init__(self, path: str | Path = "data/plays.sqlite"):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path))
        self.db.executescript(SCHEMA)

    def next_episode(self) -> int:
        (m,) = self.db.execute("SELECT COALESCE(MAX(episode), -1) FROM steps").fetchone()
        return m + 1

    def add(self, episode: int, turn: int, source: str, obs, mask, action, reward: float,
            result: Optional[str] = None):
        self.db.execute(
            "INSERT INTO steps(episode, turn, source, obs, mask, action, reward, result) VALUES (?,?,?,?,?,?,?,?)",
            (episode, turn, source, json.dumps(np.asarray(obs).round(5).tolist()),
             json.dumps(np.asarray(mask).astype(int).tolist()), json.dumps(np.asarray(action).tolist()),
             float(reward), result))

    def commit(self):
        self.db.commit()

    def iter_steps(self, source: Optional[str] = None) -> Iterator[tuple]:
        q = "SELECT obs, mask, action, reward FROM steps"
        args = ()
        if source:
            q += " WHERE source = ?"
            args = (source,)
        for obs, mask, action, reward in self.db.execute(q, args):
            yield (np.array(json.loads(obs), dtype=np.float32), np.array(json.loads(mask), dtype=bool),
                   np.array(json.loads(action), dtype=np.int64), reward)

    def close(self):
        self.db.commit()
        self.db.close()


def record_episodes(env, policy, recorder: Recorder, episodes: int, source: str, seed: int = 0) -> int:
    n = 0
    for k in range(episodes):
        obs, info = env.reset(seed=seed + k)
        ep = recorder.next_episode()
        done = False
        while not done:
            mask = env.action_masks()
            action = policy.act(env)
            turn = env.sim.turn
            nobs, r, term, trunc, info = env.step(action)
            recorder.add(ep, turn, source, obs, mask, action, r, info["result"])
            obs, done = nobs, term or trunc
            n += 1
    recorder.commit()
    return n
