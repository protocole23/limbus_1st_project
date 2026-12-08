"""모방학습 (행동 복제, Behavior Cloning).

의존성을 줄이려고 numpy만으로 아군 유닛별 소프트맥스 분류기(은닉층 1개 MLP)를 학습한다.
나중에 PyTorch 모델로 바꾸더라도 입력(관측 벡터)·출력(유닛별 행동)·마스크 형식은 같다.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass
class BCConfig:
    hidden: int = 128
    lr: float = 0.05
    epochs: int = 30
    batch: int = 128
    seed: int = 0


class BCPolicy:
    name = "모방학습"

    def __init__(self, obs_size: int, n_units: int, n_actions: int, cfg: BCConfig | None = None):
        self.cfg = cfg or BCConfig()
        rng = np.random.default_rng(self.cfg.seed)
        h = self.cfg.hidden
        self.n_units, self.n_actions = n_units, n_actions
        self.W1 = rng.normal(0, np.sqrt(2 / obs_size), (obs_size, h)).astype(np.float32)
        self.b1 = np.zeros(h, np.float32)
        self.W2 = rng.normal(0, np.sqrt(1 / h), (h, n_units * n_actions)).astype(np.float32)
        self.b2 = np.zeros(n_units * n_actions, np.float32)

    def _forward(self, X):
        z = X @ self.W1 + self.b1
        a = np.maximum(z, 0)
        logits = (a @ self.W2 + self.b2).reshape(-1, self.n_units, self.n_actions)
        return z, a, logits

    @staticmethod
    def _masked_softmax(logits, mask):
        logits = np.where(mask, logits, -1e9)
        logits = logits - logits.max(-1, keepdims=True)
        e = np.exp(logits) * mask
        return e / np.maximum(e.sum(-1, keepdims=True), 1e-12)

    def fit(self, X, M, Y, verbose=True):
        """X: (N, obs), M: (N, units*actions) bool, Y: (N, units) int"""
        cfg = self.cfg
        rng = np.random.default_rng(cfg.seed)
        M = M.reshape(-1, self.n_units, self.n_actions)
        N = len(X)
        for ep in range(cfg.epochs):
            idx = rng.permutation(N)
            loss_sum = 0.0
            for s in range(0, N, cfg.batch):
                b = idx[s:s + cfg.batch]
                x, m, y = X[b], M[b], Y[b]
                z, a, logits = self._forward(x)
                p = self._masked_softmax(logits, m)
                onehot = np.zeros_like(p)
                np.put_along_axis(onehot, y[..., None], 1.0, -1)
                loss_sum += -np.log(np.maximum((p * onehot).sum(-1), 1e-12)).sum()
                g = ((p - onehot) / len(b)).reshape(len(b), -1)
                gW2 = a.T @ g
                gb2 = g.sum(0)
                ga = g @ self.W2.T
                gz = ga * (z > 0)
                gW1 = x.T @ gz
                gb1 = gz.sum(0)
                for P, G in ((self.W1, gW1), (self.b1, gb1), (self.W2, gW2), (self.b2, gb2)):
                    P -= cfg.lr * G
            if verbose and (ep % 5 == 0 or ep == cfg.epochs - 1):
                print(f"  epoch {ep:3d}  loss {loss_sum / (N * self.n_units):.4f}")
        return self

    def accuracy(self, X, M, Y) -> float:
        pred = self.predict(X, M)
        return float((pred == Y).mean())

    def predict(self, X, M):
        _, _, logits = self._forward(X)
        p = self._masked_softmax(logits, M.reshape(-1, self.n_units, self.n_actions))
        return p.argmax(-1)

    def act(self, env) -> np.ndarray:
        obs = env._obs()[None]
        return self.predict(obs, env.action_masks()[None])[0]

    def save(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        np.savez(path, W1=self.W1, b1=self.b1, W2=self.W2, b2=self.b2)

    def load(self, path):
        d = np.load(path)
        self.W1, self.b1, self.W2, self.b2 = d["W1"], d["b1"], d["W2"], d["b2"]
        return self


def load_dataset(recorder, source=None):
    rows = list(recorder.iter_steps(source))
    X = np.stack([r[0] for r in rows])
    M = np.stack([r[1] for r in rows])
    Y = np.stack([r[2] for r in rows])
    return X, M, Y
