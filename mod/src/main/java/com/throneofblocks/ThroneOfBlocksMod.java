package com.throneofblocks;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.minecraft.network.chat.Component;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;

import java.nio.file.Path;
import java.util.Properties;

public class ThroneOfBlocksMod implements ModInitializer {
    private BridgeClient bridge;
    private TestRulerController testRuler;
    private boolean activeInWorld = false;

    private String projectWorldName = "throne_of_blocks";
    private String bridgeUrl = "ws://127.0.0.1:8765/bridge";
    private int stateIntervalMs = 2000;
    private int statsIntervalMs = 5000;
    private int maxOrdersPerTick = 8;
    private long lastStateMs = 0;
    private long lastStatsMs = 0;

    @Override
    public void onInitialize() {
        loadProperties();
        ServerLifecycleEvents.SERVER_STARTED.register(this::onServerStarted);
        ServerLifecycleEvents.SERVER_STOPPING.register(this::onServerStopping);
        ServerTickEvents.END_SERVER_TICK.register(this::onEndTick);
    }

    private void loadProperties() {
        Path propsPath = Path.of("config", "throne_of_blocks.properties");
        Properties props = new Properties();
        try {
            if (propsPath.toFile().exists()) {
                try (var in = java.nio.file.Files.newInputStream(propsPath)) {
                    props.load(in);
                }
            }
        } catch (Exception ignored) {
        }
        projectWorldName = props.getProperty("project_world_name", projectWorldName);
        bridgeUrl = props.getProperty("bridge_url", bridgeUrl);
        stateIntervalMs = Integer.parseInt(props.getProperty("state_update_interval_ms", "2000"));
        statsIntervalMs = Integer.parseInt(props.getProperty("world_stats_interval_ms", "5000"));
        maxOrdersPerTick = Integer.parseInt(props.getProperty("max_orders_per_tick", "8"));
    }

    private void onServerStarted(MinecraftServer server) {
        String levelName = server.getWorldData().getLevelName();
        if (!levelName.toLowerCase().contains(projectWorldName.toLowerCase())) {
            activeInWorld = false;
            return;
        }
        activeInWorld = true;
        ServerLevel overworld = server.overworld();
        testRuler = new TestRulerController("c_1", "TestRuler", 0.25, 400);
        testRuler.ensureSpawned(overworld);
        bridge = new BridgeClient(bridgeUrl, "w_" + levelName, 2000, 15000, 1000);
        bridge.start();
    }

    private void onServerStopping(MinecraftServer server) {
        activeInWorld = false;
        if (bridge != null) {
            bridge.stop();
            bridge = null;
        }
    }

    private void onEndTick(MinecraftServer server) {
        if (!activeInWorld || bridge == null) return;
        long tick = server.overworld().getGameTime();
        bridge.setLastTick(tick);

        for (int i = 0; i < maxOrdersPerTick; i++) {
            JsonObject frame = bridge.pollInbound();
            if (frame == null) break;
            handleInbound(server, frame);
        }

        if (testRuler != null) {
            testRuler.tick(bridge);
        }

        long now = System.currentTimeMillis();
        if (bridge.isConnected() && now - lastStateMs >= stateIntervalMs) {
            lastStateMs = now;
            sendFakeStateUpdate();
        }
        if (bridge.isConnected() && now - lastStatsMs >= statsIntervalMs) {
            lastStatsMs = now;
            sendWorldStats(server);
        }
    }

    private void handleInbound(MinecraftServer server, JsonObject frame) {
        String type = frame.get("type").getAsString();
        JsonObject payload = frame.getAsJsonObject("payload");
        String orderId = payload.has("order_id") ? payload.get("order_id").getAsString() : null;

        if ("say".equals(type)) {
            String text = payload.has("text") ? payload.get("text").getAsString() : "";
            server.getPlayerList().broadcastSystemMessage(Component.literal("[ThroneOfBlocks] " + text), false);
            if (orderId != null) bridge.sendOrderResult(orderId, "completed", null);
            return;
        }

        if ("ruler_action".equals(type) && testRuler != null && payload.has("steps")) {
            JsonArray steps = payload.getAsJsonArray("steps");
            if (steps.size() == 1) {
                JsonObject step = steps.get(0).getAsJsonObject();
                if ("goto".equals(step.get("op").getAsString()) && step.has("pos")) {
                    JsonObject pos = step.getAsJsonObject("pos");
                    boolean started = testRuler.startGoto(
                            orderId,
                            pos.get("x").getAsDouble() + 0.5,
                            pos.get("y").getAsDouble(),
                            pos.get("z").getAsDouble() + 0.5
                    );
                    if (orderId != null) {
                        bridge.sendOrderResult(orderId, started ? "accepted" : "rejected", started ? null : "unknown_character");
                    }
                    return;
                }
            }
        }

        if (orderId != null) {
            bridge.sendOrderResult(orderId, "rejected", "not_implemented");
        }
    }

    private void sendFakeStateUpdate() {
        ServerPlayer p = testRuler != null ? testRuler.getPlayer() : null;
        JsonObject pos = new JsonObject();
        pos.addProperty("x", p != null ? (int) p.getX() : 0);
        pos.addProperty("y", p != null ? (int) p.getY() : 64);
        pos.addProperty("z", p != null ? (int) p.getZ() : 0);
        pos.addProperty("dim", "overworld");

        JsonObject payload = new JsonObject();
        payload.addProperty("character", "c_1");
        payload.addProperty("hp", 20.0);
        payload.addProperty("food", 20);
        payload.add("pos", pos);
        payload.add("inventory", new JsonArray());
        payload.addProperty("body", "player");
        bridge.sendFrame("state_update", payload, null);
    }

    private void sendWorldStats(MinecraftServer server) {
        double avgTickMs = server.getCurrentSmoothedTickTime();
        double tps = avgTickMs <= 0 ? 20.0 : Math.min(20.0, 1000.0 / avgTickMs);
        Runtime rt = Runtime.getRuntime();
        double jvmUsedMb = (rt.totalMemory() - rt.freeMemory()) / (1024.0 * 1024.0);

        JsonObject payload = new JsonObject();
        payload.addProperty("tps", Math.round(tps * 10.0) / 10.0);
        payload.addProperty("entities", 1);
        payload.addProperty("loaded_chunks", 0);
        payload.addProperty("players", server.getPlayerCount());
        payload.addProperty("dynasties", 1);
        payload.addProperty("jvm_used_mb", Math.round(jvmUsedMb));
        bridge.sendFrame("world_stats", payload, null);
    }
}