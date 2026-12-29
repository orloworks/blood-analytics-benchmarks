import { readFileSync } from "node:fs";
import { strict as assert } from "node:assert";
const cases = JSON.parse(readFileSync("build/cases.json"));
const bytes = readFileSync("build/inputs.bin");
const all = new Float64Array(bytes.buffer, bytes.byteOffset, bytes.length / 8);
const results = {};
for (const key of ["base", "next"]) {
  const m = new WebAssembly.Module(
    readFileSync("build/" + key + "/stats.wasm"),
  );
  assert.deepEqual(WebAssembly.Module.imports(m), []);
  const e = new WebAssembly.Instance(m).exports;
  e.__wasm_call_ctors();
  assert.equal(e.bs_abi_version(), 1);
  const capacity = Math.max(...cases.map((c) => c.n)) * 8;
  const p = e.blood_alloc(2 * capacity, 16) >>> 0;
  assert(p);
  const scratch = p + capacity;
  let offset = 0;
  results[key] = cases.map(({ n }) => {
    const input = all.subarray(offset, offset + n);
    offset += n;
    const x = new Float64Array(e.memory.buffer, p, n);
    x.set(input);
    function tails(f) {
      const s = f(p, n, scratch, n);
      return s === 1
        ? Array.from(new Float64Array(e.memory.buffer, scratch, 2))
        : s;
    }
    const out = [
      e.variance_two_pass(p, n),
      e.variance_fast(p, n),
      tails(e.tails_sort),
      tails(e.tails_select),
    ];
    assert.deepEqual(x, input);
    return out;
  });
  assert.equal(offset, all.length);
  e.blood_free(p, 2 * capacity);
}
console.log(JSON.stringify(results));
