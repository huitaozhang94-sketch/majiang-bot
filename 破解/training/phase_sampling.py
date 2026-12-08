"""Public pre-outcome phases; never infer a new independent hand identity."""


def sampling_key(kind,remaining):
    if kind not in ('discard_ev','own_kong','meld_response') or type(remaining) is not int or remaining<0:
        raise ValueError('known public wall and supported decision kind required')
    return kind,('early' if remaining>=36 else 'middle' if remaining>=18 else 'late')
