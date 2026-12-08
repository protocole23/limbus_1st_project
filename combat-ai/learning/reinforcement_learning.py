"""강화학습 (선택 사항).

stable-baselines3 + sb3-contrib(MaskablePPO)가 설치되어 있을 때만 동작한다.
    pip install stable-baselines3 sb3-contrib

    python main.py train-rl --steps 200000
"""
from __future__ import annotations


def train_maskable_ppo(make_env, total_steps: int = 200_000, save_path: str = "models/ppo_limbus",
                       tensorboard_log: str | None = "runs"):
    try:
        from sb3_contrib import MaskablePPO
        from sb3_contrib.common.wrappers import ActionMasker
    except ImportError as e:  # pragma: no cover
        raise SystemExit("sb3-contrib가 필요해요: pip install stable-baselines3 sb3-contrib") from e

    env = ActionMasker(make_env(), lambda e: e.action_masks())
    model = MaskablePPO("MlpPolicy", env, verbose=1, tensorboard_log=tensorboard_log)
    model.learn(total_timesteps=total_steps)
    model.save(save_path)
    return model


class SB3Policy:
    """학습한 MaskablePPO 모델을 evaluation.performance.evaluate에 넣을 수 있게 감싼다."""
    name = "강화학습"

    def __init__(self, model):
        self.model = model

    def act(self, env):
        action, _ = self.model.predict(env._obs(), action_masks=env.action_masks(), deterministic=True)
        return action
