"""Outcome-independent balanced actor roles for sequential seeded training."""


def actor_for_ordinal(seed,ordinal):
    if type(seed) is not int or type(ordinal) is not int or ordinal<0:
        raise ValueError('integer seed and nonnegative cohort ordinal required')
    return (seed%4+(ordinal//4)%4)%4
