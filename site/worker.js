import { compress, init } from "./estitch.js";

const ready = init();

onmessage = async ({ data: { programs, options } }) => {
  try {
    await ready;
    postMessage({ result: compress(programs, options) });
  } catch (error) {
    // A trap leaves the module unusable.
    postMessage({ error: error.message, crashed: error instanceof WebAssembly.RuntimeError });
  }
};
