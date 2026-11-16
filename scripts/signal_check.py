"""
Is there a linear signal in the features for the next day's direction?

Fits a logistic regression on the training split: the feature row of day
t-1 (the last row the agent sees) predicts whether day t's log return is
positive. Reports accuracy on train and validation next to the accuracy
of always predicting "up". Pure NumPy, so it adds no dependency.

    python3 scripts/signal_check.py
"""

import argparse
import os

import numpy as np
import pandas as pd

FEATURE_EXCLUDE = {"date", "tic", "log_return"}


def make_xy(df):
    features = [c for c in df.columns if c not in FEATURE_EXCLUDE]
    x = df[features].to_numpy(dtype=np.float64)[:-1]
    y = (df["log_return"].to_numpy()[1:] > 0).astype(np.float64)
    return x, y, features


def fit_logistic(x, y, l2=1e-3, iters=50):
    """Newton's method (IRLS) with a small ridge penalty on the weights."""
    xb = np.column_stack([np.ones(len(x)), x])
    w = np.zeros(xb.shape[1])
    penalty = l2 * np.eye(xb.shape[1])
    penalty[0, 0] = 0.0
    for _ in range(iters):
        p = 1.0 / (1.0 + np.exp(-xb @ w))
        grad = xb.T @ (p - y) + penalty @ w
        hess = (xb * (p * (1 - p))[:, None]).T @ xb + penalty
        step = np.linalg.solve(hess, grad)
        w -= step
        if np.max(np.abs(step)) < 1e-10:
            break
    return w


def accuracy(w, x, y):
    xb = np.column_stack([np.ones(len(x)), x])
    return float(np.mean((xb @ w > 0) == (y > 0.5)))


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--data-dir", default=os.path.join("data", "processed"))
    args = parser.parse_args()

    train = pd.read_csv(os.path.join(args.data_dir, "train_data.csv"))
    val = pd.read_csv(os.path.join(args.data_dir, "val_data.csv"))
    x_tr, y_tr, features = make_xy(train)
    x_va, y_va, _ = make_xy(val)
    w = fit_logistic(x_tr, y_tr)

    print(f"Features ({len(features)}): {features}")
    print(f"{'':12}{'up-day rate':>14}{'model acc':>12}{'always-up':>12}{'n':>7}")
    for name, x, y in (("train", x_tr, y_tr), ("validation", x_va, y_va)):
        up = float(np.mean(y))
        print(f"{name:12}{up:>14.1%}{accuracy(w, x, y):>12.1%}{up:>12.1%}{len(y):>7}")
    se = np.sqrt(0.25 / len(y_va))
    print(f"\nOne standard error of a validation accuracy near 50%: {se:.1%}")


if __name__ == "__main__":
    main()
