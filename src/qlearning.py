"""Small tabular Q-learning agent, with no external RL algorithm library."""

from pathlib import Path

import numpy as np


STATE_SIZES = (24, 5, 3, 3, 2, 2)
N_STATES = int(np.prod(STATE_SIZES))
N_ACTIONS = 3


def encode_state(observation):
    """Flatten six discrete state coordinates into one index in [0, 4320)."""
    if len(observation) != len(STATE_SIZES):
        raise ValueError("State needs six coordinates.")
    index = 0
    for value, size in zip(observation, STATE_SIZES):
        if not isinstance(value, (int, np.integer)) or not 0 <= value < size:
            raise ValueError("State coordinate out of range.")
        index = index * size + int(value)
    return index


class QLearningAgent:
    def __init__(self, alpha=0.1, gamma=0.95, epsilon=1.0,
                 epsilon_decay=0.995, min_epsilon=0.05, seed=0):
        if not 0 < alpha <= 1 or not 0 <= gamma <= 1:
            raise ValueError("Invalid alpha or gamma.")
        if not 0 <= min_epsilon <= epsilon <= 1 or not 0 < epsilon_decay <= 1:
            raise ValueError("Invalid epsilon settings.")
        self.alpha = alpha
        self.gamma = gamma
        self.epsilon = epsilon
        self.epsilon_decay = epsilon_decay
        self.min_epsilon = min_epsilon
        self.rng = np.random.default_rng(seed)
        self.q = np.zeros((N_STATES, N_ACTIONS), dtype=np.float64)

    def choose_action(self, observation, greedy=False):
        state = encode_state(observation)
        if not greedy and self.rng.random() < self.epsilon:
            return int(self.rng.integers(N_ACTIONS))
        return int(np.argmax(self.q[state]))

    def update(self, observation, action, reward, next_observation, terminated):
        state = encode_state(observation)
        if not 0 <= action < N_ACTIONS:
            raise ValueError("Invalid action.")
        # Terminal steps have no future reward; otherwise use the best next action.
        target = reward if terminated else reward + self.gamma * np.max(self.q[encode_state(next_observation)])
        # Move the old estimate alpha of the way toward the one-step target.
        self.q[state, action] += self.alpha * (target - self.q[state, action])

    def decay_epsilon(self):
        self.epsilon = max(self.min_epsilon, self.epsilon * self.epsilon_decay)

    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        np.save(path, self.q)

    def load(self, path):
        table = np.load(path, allow_pickle=False)
        if table.shape != (N_STATES, N_ACTIONS):
            raise ValueError("Q-table has the wrong shape.")
        self.q = table.astype(np.float64, copy=True)
