// One fixed-size RGB tensor in, one pooled embedding out. Keep stdout binary.
const fs = require("node:fs");
const { createRequire } = require("node:module");
const ort = createRequire(process.cwd() + "/package.json")("onnxruntime-node");

async function run() {
  // Jina's extracted image graph uses external weights in its own directory.
  const jina = process.argv[2];
  const edge = jina ? 512 : 256;
  const output = jina ? "l2norm_image_embeddings" : "pooler_output";
  const session = await ort.InferenceSession.create(jina || "vision_model.onnx", {
    executionProviders: ["webgpu"],
    intraOpNumThreads: 4,
    freeDimensionOverrides: { batch_size: 1, num_channels: 3, height: edge, width: edge },
  });
  const frame = Buffer.alloc(3 * edge * edge * 4);
  const pixels = new ort.Tensor("float32", new Float32Array(frame.buffer), [1, 3, edge, edge]);
  let offset = 0;
  for await (const chunk of process.stdin) {
    offset += chunk.copy(frame, offset);
    if (offset !== frame.length) continue;
    // The parent waits for the embedding before sending the next frame.
    const result = await session.run({ pixel_values: pixels }, [output]);
    const v = result[output].data;
    if (!(v instanceof Float32Array) || v.length !== (jina ? 1024 : 768)) throw Error("Unexpected embedding");
    process.stdout.write(Buffer.from(v.buffer, v.byteOffset, v.byteLength));
    offset = 0;
  }
  if (offset) throw Error("Partial input");
  for (const fd of fs.readdirSync("/proc/self/fdinfo")) {
    const path = "/proc/self/fdinfo/" + fd;
    if (!fs.existsSync(path)) continue;
    const info = fs.readFileSync(path, "utf8").split("\n");
    for (const line of info.filter(x => /^drm-(driver|pdev|resident-vram|engine-gfx):/.test(x)))
      console.error(line);
  }
  await session.release();
}
run().catch(e => { console.error(e); process.exit(1); });
