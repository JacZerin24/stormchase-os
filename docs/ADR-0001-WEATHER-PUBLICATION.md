# ADR 0001: Separate weather publication from website releases

**Status:** Proposed for offline verification, December 17, 2026. No provider or rollout approved.

## Decision

Keep website code on Pages. Prototype a separate weather publication path with content-addressed objects, immutable manifests, and one monotonic pointer per product. At the storage origin a publisher can advance the pointer only if its provider revision still matches. Verify the written objects before swapping the pointer. A conflicting or ambiguous write must not be treated as success. Neither failed acquisition nor application rollback updates the pointer. An old catalog received from a CDN must never supersede a newer one already seen by the client.

The offline reference contract is `pipelines/model_publication.py`. It does not replace the current publisher or frontend and assumes separately validated scientific metadata and matching input bytes. Before integration validate the producer/manifest/asset linkage, canonicalize candidate identity across harmless regeneration, exercise the provider's conditional-write semantics, and preserve source observation, public observation, issuance, and valid time as distinct facts.

## Alternatives and limits

- Keep whole Pages builds for now: no new account, no new spend, but code/data releases still share publication state. The prototype does not fix this existing coupling.
- Cloudflare R2 Standard is a candidate for a future bounded trial, not a commitment. [Consistency](https://developers.cloudflare.com/r2/reference/consistency/) documents origin consistency and the separate caching caveats. [Pricing](https://developers.cloudflare.com/r2/pricing/) lists monthly free quantities for Standard and metered usage above them; free egress does not mean free requests. Verify the actual account terms and enforce zero authorized spend before provisioning.
- Amazon S3 supports [conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html). Do not assume credits, zero transfer charges, or a hard spend cap. No AWS or Cloudflare account change is required for the prototype.

At the 850 kB per-publication ceiling, 24 new snapshots per day for seven days would retain up to 142.8 MB of new payloads, before overhead, duplicate objects or abandoned writes. Browser read costs depend on traffic, cache hits and range requests; there is no verified traffic model. Measure write, read and byte counts in any approved trial before scaling.

## Verification and rollout gates

Use origin readback and conditional update, not a check-then-unconditional PUT. Give immutable content long cache lifetimes and short-lived, revalidated pointers; browser tests must exercise old edge responses, discontinuity, CORS and range reads. Scope writing credentials to the product namespace only after owner approval. Record failed acquisitions and abandoned writes; retention must protect current and still-cacheable references, with safe orphan reclamation designed separately. Roll back client integration without lowering the authoritative valid hour.

Next: integration needs a shadow adapter trial, independent public observations and out-of-order release tests. Owner approval is needed before cloud activation, credentials, frontend cutover, any paid usage or deployment. The seven-day independent reliability gate has not been met.
