"""Cash-rank Newton optimization with a strong-convexity roundoff certificate.

The loss and regularization are unchanged. An absolute gradient threshold alone
can stall when the Armijo loss decrement is smaller than floating point ulps.
The l2 term supplies a bound on distance to the exact optimum, reported below.
"""
import math

import numpy as np

from .incumbent_cash_ranking import loss_derivatives


def solve(x,positive,negative,weight,l2):
    x=np.asarray(x,dtype=float)
    positive,negative,weight=[np.asarray(a,dtype=float) for a in (positive,negative,weight)]
    if (type(l2) not in (int,float) or not math.isfinite(l2) or l2<=0
            or x.ndim!=2 or not all(x.shape) or not np.isfinite(x).all()
            or any(a.shape!=(x.shape[0],) or not np.isfinite(a).all() or np.any(a<0)
                   for a in (positive,negative,weight))):
        raise ValueError('Finite nonnegative cash costs and positive l2 required')
    theta=np.zeros(x.shape[1]);initial=None
    for iteration in range(100):
        loss,g,h=loss_derivatives(theta,x,positive,negative,weight,l2)
        if not np.isfinite(loss) or not np.isfinite(g).all() or not np.isfinite(h).all():
            raise ValueError('Finite convex cash optimization required')
        if initial is None:initial=loss
        gradient_inf=float(np.max(np.abs(g)));weight_bound=float(np.linalg.norm(g)/l2)
        gap_bound=float(g@g/(2*l2))
        roundoff=8*np.finfo(float).eps*max(1.,abs(loss))
        if gradient_inf<=1e-7 or (weight_bound<=1e-6 and gap_bound<=roundoff):
            return theta,dict(method='Newton_Armijo_strong_convexity_roundoff_v2',converged=True,
                iterations=iteration,initial_loss=initial,final_loss=loss,
                gradient_infinity_norm=gradient_inf,
                strong_convexity_weight_error_bound=weight_bound,
                strong_convexity_objective_gap_bound=gap_bound,
                roundoff_objective_tolerance=roundoff,
                termination='absolute_gradient' if gradient_inf<=1e-7 else 'roundoff_certified_optimum',
                gradient_tolerance=1e-7,roundoff_weight_error_tolerance=1e-6)
        step=np.linalg.solve(h,g);directional=float(g@step);rate=1.
        if not np.isfinite(step).all() or directional<=0:raise ValueError('Positive Newton descent required')
        for _ in range(40):
            proposed=theta-rate*step
            proposed_loss,_,_=loss_derivatives(proposed,x,positive,negative,weight,l2)
            if np.isfinite(proposed_loss) and proposed_loss<=loss-1e-4*rate*directional:
                theta=proposed;break
            rate*=.5
        else:raise ValueError('Certified cash-rank line search failed')
    raise ValueError('Certified cash-rank optimizer did not converge')
