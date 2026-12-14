// Where the TS API listens. There is no login, so by default only this computer may reach it:
// 127.0.0.1 is the loopback address, which other devices on the network can't connect to.
// API_HOST=0.0.0.0 opens it to the network on purpose; never do that without a login.
// An empty or blank API_HOST counts as not set: Node treats listen(port, "") as "all interfaces".
export const HOST = process.env.API_HOST?.trim() || "127.0.0.1";
export const PORT = Number(process.env.PORT ?? 3000);
