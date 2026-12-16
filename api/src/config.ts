// Where the TS API listens. There is no login, so by default only this computer may reach it:
// 127.0.0.1 is the loopback address, which other devices on the network can't connect to.
// API_HOST=0.0.0.0 opens it to the network on purpose; never do that without a login.
// An empty or blank API_HOST counts as not set: Node treats listen(port, "") as "all interfaces".
export const HOST = process.env.API_HOST?.trim() || "127.0.0.1";
export const PORT = Number(process.env.PORT ?? 3000);

// The PDF upload reads, extracts, embeds and saves inside one request, so it waits far longer than any other call.
// docs/redesign/system-design.md allows 2 minutes for 50 pages. Measured on 3 fake PDFs (39 pages: 8.2 s, 2 pages: 6.3 s, 1 page: 3.5 s): about 15 times the longest, because one model call alone may wait 60 s and retry once.
export const DOCUMENT_UPLOAD_TIMEOUT_MS = 120_000;
export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024; // the same 10 MB as Python's check

// "Show treatments and effects" makes one model call, and a second if no quote passed the check.
// Measured: 10 notes of double length took 11 to 14 s a call, so two calls are about 25 s. 90 s leaves room for one slow call (one call may wait 60 s) and is far under the upload's 120 s.
export const HIGHLIGHTS_TIMEOUT_MS = 90_000;
