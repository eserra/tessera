"""Correlation engine — the framework.

Design philosophy: for a single user with sparse, autocorrelated daily data you
cannot do real causal inference and must not pretend to. This engine is an honest
*hypothesis generator*: surface candidate associations, rank by a shrinkage-adjusted
effect, and attach loud caveats.

Pipeline: baseline -> residualize -> align(lag) -> effects(shrink+permute) -> rank.
Everything operates on a :class:`~tessera.correlation.panel.DailyPanel`, independent
of the database, so the methodology is testable on synthetic data.
"""
