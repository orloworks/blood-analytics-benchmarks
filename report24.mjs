// ABI and metric ordering from orloworks/nanuquant-blood @ 70586b5.
// No wrapper, no fallback. Each timed operation returns 24 materialized values.
import { readFileSync, writeFileSync } from "node:fs";
import { strict as assert } from "node:assert";
import { createHash } from "node:crypto";
import os from "node:os";
import { fileURLToPath } from "node:url";
process.chdir(fileURLToPath(new URL(".", import.meta.url)));
const ops = Object.entries(JSON.parse(readFileSync("metrics.json")));
assert.equal(ops.length, 24);
const hash = (buf) => createHash("sha256").update(buf).digest("hex");
function bind(file) {
  const bytes = readFileSync(file);
  const m = new WebAssembly.Module(bytes);
  assert.deepEqual(WebAssembly.Module.imports(m), []);
  const e = new WebAssembly.Instance(m).exports;
  e.__wasm_call_ctors();
  return { file, sha256: hash(bytes), e };
}
const compilers = ["base", "next"].map((k) =>
  readFileSync("build/" + k + "/version.txt", "utf8").trim(),
);
const modules = [bind("build/base/nq.wasm"), bind("build/next/nq.wasm")];
const oracle = JSON.parse(readFileSync("build/reports.json"));
const quick = process.env.PROFILE === "quick";
const rounds = quick ? 3 : 11;
const data = {
  compilers,
  rounds,
  revision: readFileSync("build/nanuquant-revision", "utf8").trim(),
  cpu: os.cpus()[0].model,
  platform: process.platform,
  arch: process.arch,
  node: process.version,
  date: new Date().toISOString(),
  modules: modules.map(({ e, ...info }) => info),
  rows: [],
};
function paths(e, x) {
  const n = x.length,
    size = 16 * n,
    p = e.blood_alloc(size, 16) >>> 0;
  assert(p && p % 16 === 0);
  const end = p + 8 * n;
  const input = new Float64Array(e.memory.buffer, p, n);
  const output = new Float64Array(e.memory.buffer, end, 24);
  input.set(x);
  const calls = ops.map(([, [op, q = 0]]) =>
    op <= 5
      ? () => e.metrics(p, n, BigInt(n), op, end, 1)
      : () => e.nq(p, n, end, 0, op, 252, q, 0, end, n),
  );
  function scalar(copyEach) {
    if (!copyEach) input.set(x);
    const ans = new Float64Array(24);
    for (let j = 0; j < 24; j++) {
      if (copyEach) input.set(x);
      if (calls[j]() !== 1) throw Error("scalar dispatch " + ops[j][0]);
      ans[j] = output[0];
    }
    return ans;
  }
  function fused(copy) {
    if (copy) input.set(x);
    if (e.nq_report24(p, n, end, n) !== 1)
      throw Error("unexpected report24 fallback");
    return output.slice();
  }
  return {
    run: [
      () => scalar(true),
      () => scalar(false),
      () => fused(true),
      () => fused(false),
    ],
    close() {
      assert.equal(input.byteLength, x.byteLength);
      for (let i = 0; i < n; i++)
        if (input[i] !== x[i]) throw Error("input mutated");
      input.fill(0);
      assert.equal(
        e.nq_report24(p, n, end, n),
        0,
        "constant input should decline fusion",
      );
      input.set(x);
      input[0] = NaN;
      assert.equal(
        e.nq_report24(p, n, end, n),
        0,
        "nonfinite series should decline fusion",
      );
      input.set(x);
      input[0] = -1;
      assert.equal(
        e.nq_report24(p, n, end, n),
        0,
        "ruin should decline fusion",
      );
      e.blood_free(p, size);
    },
  };
}
function same(a, b, key) {
  if (
    !Number.isFinite(a) ||
    !Number.isFinite(b) ||
    Math.abs(a - b) > 1e-12 + 1e-9 * Math.abs(b)
  )
    throw Error(JSON.stringify({ key, a, b }));
}
const labels = [
  "scalar-copy-each",
  "scalar-copy-once",
  "fused-copy-once",
  "fused-resident",
];
const med = (xs) => xs.slice().sort((a, b) => a - b)[Math.floor(xs.length / 2)];
for (const n of Object.keys(oracle).map(Number)) {
  const raw = readFileSync("build/returns-" + n + ".bin");
  assert.equal(raw.length, n * 8);
  const x = new Float64Array(raw.buffer, raw.byteOffset, n);
  const inputHash = hash(raw);
  assert.equal(hash(x), inputHash, "hash only the active typed-array slice");
  assert.deepEqual(Object.keys(oracle[n]).sort(), ops.map(([id]) => id).sort());
  const ref = ops.map(([id]) => oracle[n][id]);
  const targets = modules.map(({ e }) => paths(e, x));
  const variants = targets.flatMap((t, version) =>
    t.run.map((fn, i) => ({
      version,
      path: labels[i],
      copies: [24, 1, 1, 0][i],
      calls: i < 2 ? 24 : 1,
      fn,
      ms: [],
    })),
  );
  const reps = n < 1000 ? 40 : n < 10000 ? 8 : 1;
  function verify(y) {
    for (let j = 0; j < 24; j++) same(y[j], ref[j], ops[j][0]);
  }
  for (const v of variants) verify(v.fn());
  // Alternate and rotate order. Check every result after stopping the timer.
  for (let round = 0; round < rounds + 2; round++) {
    const order = variants
      .slice(round % 8)
      .concat(variants.slice(0, round % 8));
    if (round % 2) order.reverse();
    for (const v of order) {
      const values = new Array(reps);
      const start = process.hrtime.bigint();
      for (let r = 0; r < reps; r++) values[r] = v.fn();
      const ms = (Number(process.hrtime.bigint() - start) * 1e-6) / reps;
      for (const y of values) verify(y);
      if (round >= 2) v.ms.push(ms);
    }
  }
  for (const t of targets) t.close();
  assert.equal(hash(x), inputHash, "host input changed");
  const rows = variants.map(({ fn, ms, copies, ...v }) => ({
    ...v,
    n,
    copiedInputBytes: copies * x.byteLength,
    inputHash,
    reps,
    medianMs: med(ms),
    samplesMs: ms,
  }));
  data.rows.push(...rows);
  data.observations ??= {};
  data.observations[n] = { expected: oracle[n], inputHash: rows[0].inputHash };
  console.log(n, rows.map((v) => v.medianMs.toFixed(4)).join(" "));
}

writeFileSync("build/report24.json", JSON.stringify(data, null, 2) + "\n");
