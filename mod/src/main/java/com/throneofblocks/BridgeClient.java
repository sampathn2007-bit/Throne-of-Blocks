package com.throneofblocks;

import com.google.gson.Gson;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.WebSocket;
import java.util.ArrayDeque;
import java.util.Deque;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionStage;
import java.util.concurrent.ConcurrentLinkedQueue;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;

public class BridgeClient implements WebSocket.Listener {
    public static final Gson GSON = new Gson();

    private final URI uri;
    private final String worldId;
    private final int reconnectInitialMs;
    private final int reconnectMaxMs;
    private final int maxEventBuffer;

    private final HttpClient httpClient = HttpClient.newHttpClient();
    private final ScheduledExecutorService scheduler = Executors.newSingleThreadScheduledExecutor(r -> {
        Thread t = new Thread(r, "tob-bridge");
        t.setDaemon(true);
        return t;
    });

    private final ConcurrentLinkedQueue<JsonObject> inboundQueue = new ConcurrentLinkedQueue<>();
    private final Deque<JsonObject> eventBuffer = new ArrayDeque<>();
    private final AtomicBoolean connecting = new AtomicBoolean(false);
    private volatile WebSocket webSocket;
    private volatile boolean running = false;
    private volatile boolean handshakeDone = false;
    private volatile int currentBackoffMs;
    private volatile long lastTick = 0;

    public BridgeClient(String url, String worldId, int reconnectInitialMs, int reconnectMaxMs, int maxEventBuffer) {
        this.uri = URI.create(url);
        this.worldId = worldId;
        this.reconnectInitialMs = reconnectInitialMs;
        this.reconnectMaxMs = reconnectMaxMs;
        this.maxEventBuffer = maxEventBuffer;
        this.currentBackoffMs = reconnectInitialMs;
    }

    public void start() {
        running = true;
        connectAsync();
    }

    public void stop() {
        running = false;
        WebSocket ws = webSocket;
        webSocket = null;
        if (ws != null) {
            ws.sendClose(WebSocket.NORMAL_CLOSURE, "Server stopping");
        }
        scheduler.shutdownNow();
    }

    public void setLastTick(long tick) {
        this.lastTick = tick;
    }

    public JsonObject pollInbound() {
        return inboundQueue.poll();
    }

    public boolean isConnected() {
        return webSocket != null && handshakeDone;
    }

    private void connectAsync() {
        if (!running || !connecting.compareAndSet(false, true)) return;
        httpClient.newWebSocketBuilder()
                .buildAsync(uri, this)
                .whenComplete((ws, err) -> {
                    connecting.set(false);
                    if (err != null) {
                        scheduleReconnect();
                        return;
                    }
                    webSocket = ws;
                    currentBackoffMs = reconnectInitialMs;
                    sendHello();
                });
    }

    private void scheduleReconnect() {
        if (!running) return;
        handshakeDone = false;
        int delay = currentBackoffMs;
        currentBackoffMs = Math.min(reconnectMaxMs, currentBackoffMs * 2);
        scheduler.schedule(this::connectAsync, delay, TimeUnit.MILLISECONDS);
    }

    private void sendHello() {
        JsonObject payload = new JsonObject();
        payload.addProperty("protocol", 1);
        payload.addProperty("mod_version", "0.1.0");
        payload.addProperty("mc_version", "26.3");
        payload.addProperty("world_id", worldId);
        payload.addProperty("tick", lastTick);
        payload.addProperty("project_world", true);
        sendRaw("hello", payload, null);
    }

    public void sendFrame(String type, JsonObject payload, String replyTo) {
        if ("event".equals(type) && !isConnected()) {
            synchronized (eventBuffer) {
                eventBuffer.addLast(payload);
                while (eventBuffer.size() > maxEventBuffer) {
                    eventBuffer.removeFirst();
                }
            }
            return;
        }
        sendRaw(type, payload, replyTo);
    }

    public void sendOrderResult(String orderId, String status, String reason) {
        JsonObject payload = new JsonObject();
        payload.addProperty("order_id", orderId);
        payload.addProperty("status", status);
        if (reason != null) payload.addProperty("reason", reason);
        else payload.add("reason", null);
        payload.add("progress", null);
        sendRaw("order_result", payload, null);
    }

    private void sendRaw(String type, JsonObject payload, String replyTo) {
        WebSocket ws = webSocket;
        if (ws == null) return;
        JsonObject env = new JsonObject();
        env.addProperty("v", 1);
        env.addProperty("type", type);
        env.addProperty("id", "m_" + UUID.randomUUID());
        env.addProperty("tick", lastTick);
        if (replyTo != null) env.addProperty("reply_to", replyTo);
        else env.add("reply_to", null);
        env.add("payload", payload);
        ws.sendText(GSON.toJson(env), true);
    }

    private void flushEventBuffer() {
        synchronized (eventBuffer) {
            while (!eventBuffer.isEmpty() && isConnected()) {
                sendRaw("event", eventBuffer.removeFirst(), null);
            }
        }
    }

    private final StringBuilder textBuf = new StringBuilder();

    @Override
    public CompletionStage<?> onText(WebSocket ws, CharSequence data, boolean last) {
        textBuf.append(data);
        if (last) {
            String full = textBuf.toString();
            textBuf.setLength(0);
            try {
                JsonObject frame = JsonParser.parseString(full).getAsJsonObject();
                String type = frame.get("type").getAsString();
                if ("hello_ack".equals(type)) {
                    handshakeDone = true;
                    flushEventBuffer();
                } else if ("ping".equals(type)) {
                    sendRaw("pong", new JsonObject(), frame.get("id").getAsString());
                } else {
                    inboundQueue.add(frame);
                }
            } catch (Exception ignored) {
            }
        }
        return WebSocket.Listener.super.onText(ws, data, last);
    }

    @Override
    public CompletionStage<?> onClose(WebSocket ws, int statusCode, String reason) {
        webSocket = null;
        handshakeDone = false;
        scheduleReconnect();
        return CompletableFuture.completedFuture(null);
    }

    @Override
    public void onError(WebSocket ws, Throwable error) {
        webSocket = null;
        handshakeDone = false;
        scheduleReconnect();
    }
}