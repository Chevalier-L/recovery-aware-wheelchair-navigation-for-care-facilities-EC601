"""Standalone two-timer scheduling mathematics; no simulator or routing access."""

from dataclasses import dataclass
from math import ceil, floor, fsum, inf, isfinite, isnan


def _pmf(values):
    values = tuple(values)
    if (not values or any(not isfinite(p) or p < 0 for p in values)
            or abs(fsum(values) - 1) > 1e-12):
        raise ValueError("probabilities must be finite, nonnegative, and sum to one")
    return values


def discretized_uniform(low, high):
    """PMF of ceil(U), where U is continuous Uniform(low, high)."""
    if not (isfinite(low) and isfinite(high) and 0 <= low < high):
        raise ValueError("Uniform bounds must satisfy 0 <= low < high < infinity")
    return tuple(max(0, min(high, k) - max(low, k - 1)) / (high - low)
                 for k in range(ceil(high) + 1))


def mixture(components, weights):
    """Combine complete distributions, never episode-generating component labels."""
    components = tuple(_pmf(component) for component in components)
    weights = _pmf(weights)
    if len(components) != len(weights):
        raise ValueError("one weight is required per component")
    return tuple(fsum(w * component[k] for w, component in zip(weights, components)
                      if k < len(component))
                 for k in range(max(map(len, components))))


def survival(pmf, time):
    """P(integer event time > time); events at this tick have already occurred."""
    pmf = _pmf(pmf)
    if isnan(time):
        raise ValueError("time must not be NaN")
    if time < 0:
        return 1.0
    return 0.0 if time == inf else fsum(pmf[floor(time) + 1:])


NATURAL_PRIOR = mixture(tuple(discretized_uniform(a, b)
                              for a, b in ((5, 15), (30, 90), (90, 270))), (1 / 3,) * 3)
RESPONSE_PRIOR = mixture(tuple(discretized_uniform(a, b)
                               for a, b in ((7.5, 22.5), (30, 90), (90, 270))), (1 / 3,) * 3)


@dataclass(frozen=True)
class Schedule:
    t_help: float = inf
    t_reroute: float = inf


@dataclass(frozen=True)
class ScheduleEvaluation:
    schedule: Schedule
    expected_delay: float
    expected_requests: float
    unresolved_probability: float
    objective: float
    reroute_probability: float


@dataclass(frozen=True)
class FallbackDecision:
    action: str
    reason: str
    status: str = "model_mismatch_fallback"


@dataclass(frozen=True)
class OptimizationResult:
    status: str
    evaluation: ScheduleEvaluation | None = None
    fallback: FallbackDecision | None = None


def _context(original_time, alternative_time, alternative_status, deadline, common_detour_cap):
    if (not isfinite(original_time) or original_time <= 0
            or not isfinite(deadline) or deadline <= 0
            or not isfinite(common_detour_cap) or common_detour_cap < 0):
        raise ValueError("route time and deadline must be positive; cap must be nonnegative")
    if alternative_status not in ("admissible", "unavailable", "indeterminate"):
        raise ValueError("alternative status must explicitly describe accessibility")
    if alternative_status == "admissible":
        if alternative_time is None or not isfinite(alternative_time) or alternative_time <= 0:
            raise ValueError("an admissible alternative requires a positive finite travel time")
        return alternative_time - original_time <= common_detour_cap
    return False


def _model(natural_pmf, response_pmf, success_probability):
    natural_pmf, response_pmf = _pmf(natural_pmf), _pmf(response_pmf)
    if not isfinite(success_probability) or not 0 <= success_probability <= 1:
        raise ValueError("success probability must be in [0, 1]")
    return natural_pmf, response_pmf


def _preferences(decision_interval, request_cost, unresolved_cost):
    if (not isinstance(decision_interval, int) or isinstance(decision_interval, bool)
            or decision_interval <= 0):
        raise ValueError("decision interval must be a positive integer number of ticks")
    if any(not isfinite(cost) or cost < 0 for cost in (request_cost, unresolved_cost)):
        raise ValueError("objective costs must be finite and nonnegative")


def _survivals(pmf, deadline):
    return tuple(fsum(pmf[k + 1:]) for k in range(floor(deadline) + 1))


def _evaluate(schedule, original_time, alternative_time, deadline,
              natural_survival, response_survival, success_probability,
              request_cost, unresolved_cost):
    h, r = schedule.t_help, schedule.t_reroute
    stop = int(r) if r != inf else floor(deadline)
    delay_terms, unresolved_terms = [], []
    previous = 1.0
    for tick in range(stop + 1):
        remaining = natural_survival[tick]
        if h != inf and tick >= h:
            remaining *= 1 - success_probability + success_probability * response_survival[tick - int(h)]
        # Subtraction only clips floating point roundoff, not invalid model inputs.
        mass = max(0.0, previous - remaining)
        arrival = tick + original_time
        delay_terms.append(mass * max(0, min(arrival, deadline) - original_time))
        unresolved_terms.append(mass * (arrival > deadline))
        previous = remaining
    reroute_probability = previous if r != inf else 0.0
    arrival = r + alternative_time if r != inf else inf
    delay_terms.append(previous * max(0, min(arrival, deadline) - original_time))
    unresolved_terms.append(previous * (arrival > deadline))
    delay, unresolved = fsum(delay_terms), fsum(unresolved_terms)
    requests = 0.0 if h == inf else natural_survival[int(h)]
    objective = delay + request_cost * requests + unresolved_cost * unresolved
    return ScheduleEvaluation(schedule, delay, requests, unresolved, objective, reroute_probability)


def evaluate_schedule(schedule, original_time, alternative_time=None, *,
                      alternative_status="unavailable", deadline=240, common_detour_cap=60,
                      decision_interval=10, request_cost=30, unresolved_cost=240,
                      natural_pmf=NATURAL_PRIOR, response_pmf=RESPONSE_PRIOR,
                      success_probability=0.9):
    """Exactly evaluate a valid schedule, raising ValueError for invalid inputs."""
    allowed = _context(original_time, alternative_time, alternative_status, deadline, common_detour_cap)
    _preferences(decision_interval, request_cost, unresolved_cost)
    natural_pmf, response_pmf = _model(natural_pmf, response_pmf, success_probability)
    h, r = schedule.t_help, schedule.t_reroute
    for timer in (h, r):
        if timer != inf and (not isfinite(timer) or timer < 0 or timer >= deadline
                             or timer % decision_interval != 0):
            raise ValueError("finite timers must be decision epochs before the deadline")
    if r != inf:
        if not allowed or r + alternative_time > deadline:
            raise ValueError("rerouting requires an admissible capped route arriving by the deadline")
        if h == r:
            raise ValueError("request and reroute cannot consume the same decision opportunity")
        if h > r:
            h = inf
    return _evaluate(Schedule(h, r), original_time, alternative_time, deadline,
                     _survivals(natural_pmf, deadline), _survivals(response_pmf, deadline),
                     success_probability, request_cost, unresolved_cost)


def _fallback(original_time, alternative_time, allowed, observed_time, request_time, deadline, reason):
    if allowed and observed_time < deadline and observed_time + alternative_time <= deadline:
        action = "reroute"
    elif request_time is None and observed_time < deadline and observed_time + original_time <= deadline:
        action = "request_assistance"
    else:
        action = "wait"
    return FallbackDecision(action, reason)


def model_mismatch_fallback(original_time, alternative_time=None, *, observed_time,
                            request_time=None, alternative_status="unavailable", deadline=240,
                            common_detour_cap=60, natural_pmf=NATURAL_PRIOR,
                            response_pmf=RESPONSE_PRIOR, success_probability=0.9):
    """Check an observed still-blocked state; return None if the model supports it.

    request_time is the observed time of an already-pending request, not an outcome.
    This interface checks feasibility only; it does not reoptimize a conditional model.
    """
    allowed = _context(original_time, alternative_time, alternative_status, deadline, common_detour_cap)
    if not isfinite(observed_time) or not 0 <= observed_time <= deadline:
        raise ValueError("observation must be within the episode horizon")
    if request_time is not None and (not isfinite(request_time) or request_time < 0
                                     or request_time > observed_time or request_time % 1 != 0):
        raise ValueError("pending request time must be a previously observed integer tick")
    try:
        natural_pmf, response_pmf = _model(natural_pmf, response_pmf, success_probability)
    except (ValueError, TypeError, OverflowError):
        reason = "invalid_probability_model"
    else:
        probability = survival(natural_pmf, observed_time)
        if request_time is not None:
            probability *= 1 - success_probability + success_probability * survival(
                response_pmf, observed_time - request_time)
        if probability > 0:
            return None
        reason = "zero_probability_observation"
    return _fallback(original_time, alternative_time, allowed, observed_time, request_time, deadline, reason)


def optimize_schedule(original_time, alternative_time=None, *, alternative_status="unavailable",
                      deadline=240, common_detour_cap=60, decision_interval=10,
                      request_cost=30, unresolved_cost=240, natural_pmf=NATURAL_PRIOR,
                      response_pmf=RESPONSE_PRIOR, success_probability=0.9, tolerance=1e-10):
    """Enumerate two-timer schedules from blockage onset using only supplied priors.

    No sampled episode inputs, routing calls, random draws, or simulator side effects.
    Invalid probability models return a fallback with no invented expected metrics.
    """
    allowed = _context(original_time, alternative_time, alternative_status, deadline, common_detour_cap)
    _preferences(decision_interval, request_cost, unresolved_cost)
    if not isfinite(tolerance) or tolerance < 0:
        raise ValueError("tie tolerance must be finite and nonnegative")
    try:
        natural_pmf, response_pmf = _model(natural_pmf, response_pmf, success_probability)
    except (ValueError, TypeError, OverflowError):
        fallback = _fallback(original_time, alternative_time, allowed, 0, None, deadline,
                             "invalid_probability_model")
        return OptimizationResult(fallback.status, fallback=fallback)
    if fsum(natural_pmf[1:]) == 0:
        fallback = _fallback(original_time, alternative_time, allowed, 0, None, deadline,
                             "zero_probability_observation")
        return OptimizationResult(fallback.status, fallback=fallback)
    epochs = tuple(range(0, ceil(deadline), decision_interval))
    reroutes = tuple(t for t in epochs if allowed and t + alternative_time <= deadline)
    schedules = [Schedule()] + [Schedule(h) for h in epochs]
    schedules += [Schedule(inf, r) for r in reroutes]
    schedules += [Schedule(h, r) for r in reroutes for h in epochs if h < r]
    natural_survival, response_survival = _survivals(natural_pmf, deadline), _survivals(response_pmf, deadline)
    candidates = [_evaluate(s, original_time, alternative_time, deadline,
                            natural_survival, response_survival, success_probability,
                            request_cost, unresolved_cost) for s in schedules]
    # Bands relative to the global minimum at each tier avoid pairwise tolerance drift.
    for key in (lambda e: e.objective, lambda e: e.unresolved_probability,
                lambda e: e.expected_requests, lambda e: e.expected_delay,
                lambda e: e.expected_requests + e.reroute_probability):
        minimum = min(map(key, candidates))
        candidates = [e for e in candidates if key(e) <= minimum + tolerance]
    best = min(candidates, key=lambda e: (
        (e.schedule.t_help != inf) + (e.schedule.t_reroute != inf),
        e.schedule.t_help, e.schedule.t_reroute))
    return OptimizationResult("optimized", evaluation=best)
