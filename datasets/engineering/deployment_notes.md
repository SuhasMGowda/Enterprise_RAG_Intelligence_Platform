# March 17 Identity Platform Deployment

Deployment ID DEP-2026-03-17 replaced the identity cache invalidation worker and adjusted service-token validation.

Post-deployment monitoring showed a temporary increase in authentication failures for expired service tokens between 09:10 and 10:05 UTC. Engineering marked the condition resolved after rolling cache keys.
