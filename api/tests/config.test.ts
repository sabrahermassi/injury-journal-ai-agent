import type { AddressInfo } from "node:net";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createApp } from "../src/app.js";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetModules();
});

async function config() {
  vi.resetModules(); // the file reads the environment when it is loaded
  return import("../src/config.js");
}

describe("Where the API listens", () => {
  it("listens on this computer only unless told otherwise", async () => {
    vi.stubEnv("API_HOST", "");
    delete process.env.API_HOST;
    expect((await config()).HOST).toBe("127.0.0.1");
  });

  it("treats an empty or blank API_HOST as not set", async () => {
    for (const value of ["", "   "]) {
      vi.stubEnv("API_HOST", value);
      expect((await config()).HOST).toBe("127.0.0.1");
    }
  });

  it("can be opened to the network only on purpose", async () => {
    vi.stubEnv("API_HOST", "0.0.0.0");
    expect((await config()).HOST).toBe("0.0.0.0");
  });

  it("really binds to the loopback address", async () => {
    const { HOST } = await config();
    const server = createApp({}).listen(0, HOST);
    await new Promise((resolve) => server.once("listening", resolve));
    try {
      expect((server.address() as AddressInfo).address).toBe("127.0.0.1");
    } finally {
      server.close();
    }
  });
});
