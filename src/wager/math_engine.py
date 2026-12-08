from math import exp, fsum, log, log2


def weight(global_balance, domain_balance, count):
    return (5 * global_balance + count * domain_balance) / (5 + count)


def normalize(probs):
    values = {k: min(.99, max(.01, v)) for k, v in probs.items()}
    total = sum(values.values())
    return {k: v / total for k, v in values.items()}


def score(p, winner):
    if winner not in p:
        raise ValueError("Unknown winner")
    bs = sum((v - (k == winner)) ** 2 for k, v in p.items())
    return bs, 1 - bs / (1 - 1 / len(p))


def entropy(p):
    return -sum(v * log2(v) for v in p.values() if v)


def consensus(predictions, wealth, fractions):
    weights = [w * r for w, r in zip(wealth, fractions)]
    if not sum(weights):
        weights = wealth if sum(wealth) else [1] * len(wealth)
    total_weight = sum(weights)
    weights = [w / total_weight for w in weights]
    keys = predictions[0]
    scale = log2(len(keys))
    linear_odds = {k: sum(w * p[k] for w, p in zip(weights, predictions)) for k in keys}
    mean_entropy = sum(w * entropy(p) for w, p in zip(weights, predictions))
    jsd = max(0.0, (entropy(linear_odds) - mean_entropy) / scale)

    # Bettor probabilities are positive after clamping and normalization.
    log_p = {k: sum(w * log(p[k]) for w, p in zip(weights, predictions)) for k in keys}
    max_log = max(log_p.values())
    masses = {k: exp(v - max_log) for k, v in log_p.items()}
    total_mass = sum(masses.values())
    odds = {k: v / total_mass for k, v in masses.items()}
    h = entropy(odds) / scale
    if jsd >= .20:
        action = "DIAGNOSE"
    elif max(odds.values()) >= .72:
        action = "PROCEED"
    elif h >= .85:
        action = "ASK_HUMAN_OR_EXPLORE"
    else:
        action = "PROCEED_CAUTIOUSLY"
    return odds, h, jsd, action


def settle_pool(brier_scores: list[float], stakes: list[float], num_options: int,
                scale: float = 2.0) -> list[float]:
    """Score against the stake-weighted crowd, or uniform odds for a lone bettor."""
    bs_unif = 1.0 - 1.0 / num_options
    baseline = bs_unif
    if sum(stake > 0 for stake in stakes) >= 2:
        baseline = fsum(s * bs for s, bs in zip(stakes, brier_scores, strict=True)) / fsum(stakes)
    return [scale * (baseline - bs) / bs_unif if stake > 0 else 0.0
            for bs, stake in zip(brier_scores, stakes, strict=True)]
