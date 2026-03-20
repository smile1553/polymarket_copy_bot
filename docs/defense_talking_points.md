# Defense Talking Points

## Problem Statement

Copy trading can encourage unsafe automation if analytics, approvals, execution, and safety controls are mixed together too early.

## Core Claim

This project demonstrates that a trading-adjacent system can be architected in phases so that:

- analytical value is delivered early
- execution-like behavior is isolated
- safety reviews are explicit artifacts
- non-goals are enforced in code and documentation

## Important Distinctions

- simulation is not execution
- paper trading is not venue execution
- dry-run is not live connectivity
- venue stub lifecycle is not external order placement
- readiness and security review artifacts do not enable execution

## Honest Limitations

- no live venue integration
- no real signing
- no market microstructure realism beyond deterministic approximations
- no operator auth layer
- no deployment hardening beyond local/developer guidance
