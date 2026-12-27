"""Synthetic data generator with planted fraud rings.

Real claims / P2P datasets are usually confidential, so this module produces a
realistic stand-in with the same *shape* (entity tables + a transactions table).
Swap it for your real extract by writing the same CSV schemas (see docs/GRAPH_SCHEMA.md).

Planted fraud typologies
------------------------
* ``circular_ring``      - accounts pass money around a loop (layering / round-tripping)
* ``mule_hub``           - victims -> hub -> mules -> collector (fan-in / fan-out)
* ``synthetic_cluster``  - many synthetic identities sharing one device / IP, dense mutual transfers
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from fraudgraph.config import settings


@dataclass
class GenConfig:
    n_users: int = 1500
    n_legit_tx: int = 9000
    n_circular_rings: int = 6
    n_mule_hubs: int = 4
    n_synthetic_clusters: int = 4
    seed: int = settings.seed


def _ts(rng: np.random.Generator, n: int, start: int = 0, span_days: int = 90) -> np.ndarray:
    return start + rng.integers(0, span_days * 86400, size=n)


def generate(cfg: GenConfig | None = None) -> dict[str, pd.DataFrame]:
    cfg = cfg or GenConfig()
    rng = np.random.default_rng(cfg.seed)

    users, accounts, devices, ips = [], [], [], []
    user_device, user_ip, tx_rows = [], [], []

    def new_user(fraud: int, ring: str | None) -> str:
        uid = f"U{len(users):05d}"
        users.append({"user_id": uid, "is_fraud": fraud, "ring_id": ring})
        return uid

    def new_account(uid: str, fraud: int, ring: str | None) -> str:
        aid = f"A{len(accounts):05d}"
        accounts.append({"account_id": aid, "user_id": uid, "is_fraud": fraud, "ring_id": ring})
        return aid

    def new_device() -> str:
        did = f"D{len(devices):05d}"
        devices.append({"device_id": did})
        return did

    def new_ip() -> str:
        ipid = f"IP{len(ips):05d}"
        ips.append({"ip_id": ipid})
        return ipid

    def tx(src: str, dst: str, amount: float, ts: int, ring: str | None = None):
        tx_rows.append({"src_account": src, "dst_account": dst,
                        "amount": round(float(amount), 2), "timestamp": int(ts), "ring_id": ring})

    # ---- legitimate population -------------------------------------------------
    legit_accounts: list[str] = []
    shared_dev, shared_ip = None, None
    for i in range(cfg.n_users):
        uid = new_user(0, None)
        # households occasionally share a device / IP (benign shared infrastructure)
        if i % 12 == 0 or shared_dev is None:
            shared_dev, shared_ip = new_device(), new_ip()
        user_device.append((uid, shared_dev if rng.random() < 0.15 else new_device()))
        user_ip.append((uid, shared_ip if rng.random() < 0.15 else new_ip()))
        for _ in range(1 + int(rng.random() < 0.3)):
            legit_accounts.append(new_account(uid, 0, None))

    # preferential-attachment-ish legit payments (popular merchants receive more)
    popularity = rng.pareto(1.8, len(legit_accounts)) + 1
    popularity /= popularity.sum()
    src = rng.integers(0, len(legit_accounts), cfg.n_legit_tx)
    dst = rng.choice(len(legit_accounts), cfg.n_legit_tx, p=popularity)
    ts = _ts(rng, cfg.n_legit_tx)
    for s, d, t in zip(src, dst, ts):
        if s != d:
            tx(legit_accounts[s], legit_accounts[d], rng.lognormal(4.0, 1.0), t)
    # some benign reciprocal payments (friends splitting bills) -> benign short cycles
    for _ in range(cfg.n_legit_tx // 40):
        a, b = rng.choice(len(legit_accounts), 2, replace=False)
        t = int(_ts(rng, 1)[0])
        tx(legit_accounts[a], legit_accounts[b], rng.lognormal(3.5, 0.7), t)
        tx(legit_accounts[b], legit_accounts[a], rng.lognormal(3.5, 0.7), t + int(rng.integers(3600, 86400)))

    def camouflage(accs: list[str], ring: str):
        """Fraud accounts also make a few ordinary-looking payments."""
        for a in accs:
            for _ in range(int(rng.integers(1, 4))):
                other = legit_accounts[int(rng.integers(0, len(legit_accounts)))]
                tx(a, other, rng.lognormal(3.5, 0.8), int(_ts(rng, 1)[0]), ring)

    # ---- circular rings --------------------------------------------------------
    for r in range(cfg.n_circular_rings):
        ring = f"RING_CIRC_{r}"
        k = int(rng.integers(5, 9))
        dev, ip = new_device(), new_ip()
        accs = []
        for _ in range(k):
            uid = new_user(1, ring)
            user_device.append((uid, dev if rng.random() < 0.8 else new_device()))
            user_ip.append((uid, ip if rng.random() < 0.8 else new_ip()))
            accs.append(new_account(uid, 1, ring))
        amount, t0 = float(rng.uniform(5_000, 20_000)), int(_ts(rng, 1)[0])
        for lap in range(int(rng.integers(3, 6))):
            for i in range(k):  # money travels around the loop, small fee skimmed per hop
                amount *= 0.97
                tx(accs[i], accs[(i + 1) % k], amount, t0 + (lap * k + i) * 7200, ring)
        camouflage(accs, ring)

    # ---- mule hubs -------------------------------------------------------------
    for h in range(cfg.n_mule_hubs):
        ring = f"RING_MULE_{h}"
        dev, ip = new_device(), new_ip()

        def mk() -> str:
            uid = new_user(1, ring)
            user_device.append((uid, dev if rng.random() < 0.6 else new_device()))
            user_ip.append((uid, ip if rng.random() < 0.6 else new_ip()))
            return new_account(uid, 1, ring)

        hub, collector = mk(), mk()
        mules = [mk() for _ in range(int(rng.integers(6, 11)))]
        victims = rng.choice(len(legit_accounts), int(rng.integers(15, 30)), replace=False)
        t0 = int(_ts(rng, 1)[0])
        for v in victims:
            tx(legit_accounts[v], hub, rng.uniform(200, 900), t0 + int(rng.integers(0, 5 * 86400)), ring)
        for m in mules:
            tx(hub, m, rng.uniform(1_000, 3_000), t0 + 6 * 86400 + int(rng.integers(0, 86400)), ring)
            tx(m, collector, rng.uniform(900, 2_900), t0 + 8 * 86400 + int(rng.integers(0, 86400)), ring)
        camouflage(mules, ring)

    # ---- synthetic identity clusters ------------------------------------------
    for c in range(cfg.n_synthetic_clusters):
        ring = f"RING_SYNTH_{c}"
        dev, ip = new_device(), new_ip()
        n = int(rng.integers(8, 14))
        accs = []
        for _ in range(n):
            uid = new_user(1, ring)
            user_device.append((uid, dev))
            user_ip.append((uid, ip))
            accs.append(new_account(uid, 1, ring))
        t0 = int(_ts(rng, 1)[0])
        for _ in range(n * 4):  # dense mutual transfers to build fake credit history
            a, b = rng.choice(n, 2, replace=False)
            tx(accs[a], accs[b], rng.uniform(50, 400), t0 + int(rng.integers(0, 30 * 86400)), ring)
        camouflage(accs, ring)

    return {
        "users": pd.DataFrame(users),
        "accounts": pd.DataFrame(accounts),
        "devices": pd.DataFrame(devices),
        "ip_addresses": pd.DataFrame(ips),
        "user_device": pd.DataFrame(user_device, columns=["user_id", "device_id"]).drop_duplicates(),
        "user_ip": pd.DataFrame(user_ip, columns=["user_id", "ip_id"]).drop_duplicates(),
        "transactions": pd.DataFrame(tx_rows).sort_values("timestamp").reset_index(drop=True),
    }


def save(tables: dict[str, pd.DataFrame], out_dir: Path | None = None) -> Path:
    out = Path(out_dir or settings.data_dir)
    out.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_csv(out / f"{name}.csv", index=False)
    return out


def load(data_dir: Path | None = None) -> dict[str, pd.DataFrame]:
    d = Path(data_dir or settings.data_dir)
    names = ["users", "accounts", "devices", "ip_addresses", "user_device", "user_ip", "transactions"]
    return {n: pd.read_csv(d / f"{n}.csv") for n in names}


if __name__ == "__main__":
    print(f"Wrote synthetic dataset to {save(generate())}")
