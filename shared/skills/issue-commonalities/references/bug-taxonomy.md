# Root-cause classes

A starting taxonomy. Rename or split classes when the evidence asks for it; say
so in the report. "Signals" are words that often appear in titles, commit
messages and diffs; they make a first guess only. "First checks" are the
questions that most often find the cause quickly.

| Class | Signals | First checks |
|---|---|---|
| **config-drift**: configuration or environment differs between places | env, config, setting, variable, port, default, `.env`, compose, mismatch, drift | Is the value set in every environment and in every copy of the config? Do two files define the same thing? Did a default change? |
| **contract-drift**: two components disagree on a shape or a name | schema, contract, field, payload, rename, mismatch, generated, stale client, proto, openapi | Was the client or generated code rebuilt after the change? Do both sides use the same field names, types and versions? |
| **data-migration**: stored data, migrations and constraints | migration, alembic, goose, backfill, constraint, enum, nullable, rls, policy, tenant | Does the migration run on existing data, in order, on every environment? Is the enum case consistent? Is row-level security still enforced? |
| **time-date**: time zones, day boundaries, clocks | timezone, tz, utc, dst, date, day, clock, midnight, offset, epoch | Is every timestamp stored and compared in UTC? What happens at a day boundary and in another zone? |
| **null-empty-limits**: empty, zero, missing, or too many | null, none, empty, undefined, zero, missing, limit, pagination, truncat, overflow, budget | What happens with no items, one item, the maximum? Does a falsy zero get treated as missing? |
| **concurrency-ordering**: races, retries, duplicates, queues | race, concurren, retry, idempot, duplicate, deadlock, queue, backlog, order, lock | Can this run twice, or out of order? Is the queue bounded, and what happens when it backs up? |
| **cache-staleness**: old data or old builds served | cache, stale, invalidat, ttl, reload, restart, rebuild | Which cache sits between the change and the user, and what clears it? |
| **auth-tenancy**: permissions, identity, tenant isolation | auth, permission, forbidden, 401, 403, token, oidc, sso, role, tenant, cross-org, leak | Is the permission checked on the server for this route? Can one tenant see another's rows? |
| **external-dependency**: a service, API, action or credential outside the code | api change, rate limit, 429, expired, credential, key, upstream, provider, vendor, action, outage | Did the provider change or rate-limit? Is the credential valid in this environment? Is the version pinned? |
| **resource-performance**: load, memory, time | slow, timeout, n+1, memory, oom, cpu, load, performance, unbounded, poll | How many queries does one request make? What is unbounded? What happens at ten times the data? |
| **ai-output**: model behaviour and prompt handling | llm, model, prompt, json, schema-valid, empty response, max_tokens, hallucinat, injection, temperature | Is the token budget enough for a reasoning model? Is output validated and repaired? Is outside text fenced as data? |
| **build-release-ci**: builds, pins, workflows, versions | ci, workflow, build, pin, lockfile, version, release, tag, flaky, cache key, runner | Does the pipeline run on this path and branch? Is every tool pinned the same way locally and in CI? |
| **ui-state-i18n**: front-end states and text | loading, empty state, error state, spinner, translation, i18n, locale, label, render | Are loading, empty and error states handled? Is every new string in every locale? |
| **observability-silent-failure**: errors nobody saw | silent, swallow, ignored, no error, logged, alert, monitor, healthcheck | Would anyone notice if this failed? Is the error logged with enough context, and does an alert fire? |
