// Gowesan Service Worker — PWA + TWA Ready
const CACHE_NAME = "gowesan-v2";
const OFFLINE_URL = "/offline";

// Assets to precache on install
const PRECACHE_ASSETS = [
    "/",
    OFFLINE_URL,
    "/static/css/app.css",
    "/static/js/app.js",
    "/static/img/logo-web.png",
    "/static/manifest.json",
    "https://cdn.jsdelivr.net/npm/bootstrap@5.3.5/dist/css/bootstrap.min.css",
    "https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.css",
];

// ── Install: precache core assets ──
self.addEventListener("install", (event) => {
    event.waitUntil(
        caches.open(CACHE_NAME).then((cache) => {
            return cache.addAll(PRECACHE_ASSETS).catch((err) => {
                console.warn("SW: precache partial fail", err);
            });
        }).then(() => self.skipWaiting())
    );
});

// ── Activate: clean old caches ──
self.addEventListener("activate", (event) => {
    event.waitUntil(
        caches.keys().then((keys) => {
            return Promise.all(
                keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))
            );
        }).then(() => self.clients.claim())
    );
});

// ── Fetch: network-first for pages, cache-first for static ──
self.addEventListener("fetch", (event) => {
    const { request } = event;
    const url = new URL(request.url);

    // Skip non-GET and browser extensions
    if (request.method !== "GET") return;
    if (url.origin !== self.location.origin && !url.href.includes("cdn.jsdelivr.net")) return;
    if (url.pathname.startsWith("/auth/") || url.pathname.startsWith("/admin/")) return;

    // API calls: network only
    if (url.pathname.startsWith("/api/") || url.pathname.includes("/api/")) {
        return;
    }

    // Static assets: cache-first
    if (
        url.pathname.startsWith("/static/") ||
        url.hostname === "cdn.jsdelivr.net" ||
        url.pathname.match(/\.(css|js|png|jpg|jpeg|gif|svg|ico|woff2?|ttf)$/)
    ) {
        event.respondWith(cacheFirst(request));
        return;
    }

    // HTML pages: network-first with offline fallback
    if (request.headers.get("Accept")?.includes("text/html")) {
        event.respondWith(networkFirst(request));
        return;
    }

    // Everything else: network-first
    event.respondWith(networkFirst(request));
});

// ── Strategies ──

async function cacheFirst(request) {
    const cached = await caches.match(request);
    if (cached) return cached;
    try {
        const response = await fetch(request);
        if (response.ok) {
            const cache = await caches.open(CACHE_NAME);
            cache.put(request, response.clone());
        }
        return response;
    } catch (err) {
        return new Response("Offline", { status: 503 });
    }
}

async function networkFirst(request) {
    try {
        const response = await fetch(request);
        if (response.ok) {
            const cache = await caches.open(CACHE_NAME);
            cache.put(request, response.clone());
        }
        return response;
    } catch (err) {
        const cached = await caches.match(request);
        if (cached) return cached;
        // Fallback to offline page for navigation
        if (request.mode === "navigate") {
            return caches.match(OFFLINE_URL);
        }
        return new Response("Offline", { status: 503 });
    }
}
