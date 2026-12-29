import { readFileSync } from "node:fs";
import { strict as assert } from "node:assert";
import { createStats } from "../build/stats-src/bindings/stats.mjs";

const { rounds, vectors } = JSON.parse(readFileSync(0, "utf8"));
const results = [];
for (const version of ["base", "next"]) {
  const stats = createStats(
    new WebAssembly.Module(readFileSync("build/" + version + "/stats.wasm")),
  );
  for (const { name, args, expected } of vectors) {
    const fn = stats[name.replace(/_(.)/g, (_, c) => c.toUpperCase())];
    const labels = Array.isArray(args[0])
      ? ["Float64Array", "number[]"]
      : ["scalar"];
    for (const type of labels) {
      const input = args.map((v) =>
        Array.isArray(v) && type === "Float64Array" ? Float64Array.from(v) : v,
      );
      const samplesMs = [];
      for (let i = 0; i < rounds + 2; i++) {
        const start = process.hrtime.bigint();
        const answer = fn(...input);
        const elapsed = Number(process.hrtime.bigint() - start) * 1e-6;
        const actual =
          typeof answer === "number" ? [answer] : Object.values(answer);
        assert.equal(actual.length, expected.length);
        for (let j = 0; j < actual.length; j++) {
          assert(
            Math.abs(actual[j] - expected[j]) <=
              1e-14 + 2e-12 * Math.abs(expected[j]),
            name + " output " + j,
          );
        }
        if (i >= 2) samplesMs.push(elapsed);
      }
      results.push({
        target: "JS " + type,
        version,
        name,
        values: expected.length,
        samplesMs,
        medianMs: samplesMs.slice().sort((a, b) => a - b)[
          Math.floor(rounds / 2)
        ],
      });
    }
  }
  stats.dispose();
}
console.log(JSON.stringify(results));
