import { performance } from "node:perf_hooks";

const target = new URL(
  process.env.BASE_URL ?? "http://127.0.0.1:8000/api/v1/health/ready",
);
const durationSeconds = Number(process.env.DURATION_SECONDS ?? "10");
const virtualUsers = Number(process.env.VIRTUAL_USERS ?? "5");
const maxP95Milliseconds = Number(process.env.MAX_P95_MS ?? "1000");

if (!["http:", "https:"].includes(target.protocol)) {
  throw new Error("BASE_URL must use HTTP or HTTPS.");
}
if (
  !["localhost", "127.0.0.1", "::1"].includes(target.hostname) &&
  process.env.CONFIRM_AUTHORIZED_TARGET !== "yes"
) {
  throw new Error(
    "Set CONFIRM_AUTHORIZED_TARGET=yes only for systems you are authorized to test.",
  );
}
if (
  !Number.isInteger(durationSeconds) ||
  durationSeconds < 1 ||
  durationSeconds > 120 ||
  !Number.isInteger(virtualUsers) ||
  virtualUsers < 1 ||
  virtualUsers > 20 ||
  !Number.isFinite(maxP95Milliseconds) ||
  maxP95Milliseconds <= 0
) {
  throw new Error(
    "Use 1–120 seconds, 1–20 virtual users, and a positive MAX_P95_MS.",
  );
}

const deadline = performance.now() + durationSeconds * 1000;
const latencies = [];
let failureCount = 0;
let firstFailure;

function recordFailure(message) {
  failureCount += 1;
  firstFailure ??= message;
}

async function worker() {
  while (performance.now() < deadline) {
    const started = performance.now();
    try {
      const response = await fetch(target, { signal: AbortSignal.timeout(5000) });
      latencies.push(performance.now() - started);
      if (!response.ok) {
        recordFailure(`HTTP ${response.status}`);
      }
      await response.body?.cancel();
    } catch (error) {
      latencies.push(performance.now() - started);
      recordFailure(error instanceof Error ? error.message : "request failed");
    }
  }
}

await Promise.all(Array.from({ length: virtualUsers }, worker));
latencies.sort((left, right) => left - right);
const p95 = latencies[Math.ceil(latencies.length * 0.95) - 1] ?? Infinity;
console.log(
  JSON.stringify(
    {
      target: target.origin + target.pathname,
      requests: latencies.length,
      failures: failureCount,
      failure_rate: failureCount / Math.max(1, latencies.length),
      p95_ms: Math.round(p95),
      max_p95_ms: maxP95Milliseconds,
      first_failure: firstFailure ?? null,
    },
    null,
    2,
  ),
);
if (failureCount > 0 || p95 > maxP95Milliseconds) {
  process.exitCode = 1;
}
