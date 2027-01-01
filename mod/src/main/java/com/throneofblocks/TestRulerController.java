package com.throneofblocks;

import com.mojang.authlib.GameProfile;
import net.fabricmc.fabric.api.entity.FakePlayer;
import net.minecraft.network.protocol.game.ClientboundAddEntityPacket;
import net.minecraft.network.protocol.game.ClientboundEntityPositionSyncPacket;
import net.minecraft.network.protocol.game.ClientboundPlayerInfoUpdatePacket;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.phys.Vec3;

import java.nio.charset.StandardCharsets;
import java.util.HashSet;
import java.util.Set;
import java.util.UUID;

public class TestRulerController {
    private final String characterId;
    private final String playerName;
    private final double speedBlocksPerTick;
    private final int timeoutTicks;

    private ServerPlayer testPlayer;
    private final Set<UUID> shownTo = new HashSet<>();
    private String activeOrderId;
    private double targetX, targetY, targetZ;
    private int ticksMoving = 0;

    public TestRulerController(String characterId, String playerName, double speedBlocksPerTick, int timeoutTicks) {
        this.characterId = characterId;
        this.playerName = playerName;
        this.speedBlocksPerTick = speedBlocksPerTick;
        this.timeoutTicks = timeoutTicks;
    }

    public String getCharacterId() {
        return characterId;
    }

    public void ensureSpawned(ServerLevel level) {
        if (testPlayer != null) return;
        UUID uuid = UUID.nameUUIDFromBytes(("tob:" + characterId).getBytes(StandardCharsets.UTF_8));
        GameProfile profile = new GameProfile(uuid, playerName);
        testPlayer = FakePlayer.get(level, profile);
        var spawnPos = level.getLevelData().getRespawnData().pos();
        double sx = spawnPos.getX() + 0.5;
        double sy = spawnPos.getY();
        double sz = spawnPos.getZ() + 0.5;
        testPlayer.setPos(sx, sy, sz);
        syncVisibleToViewers();
    }

    public ServerPlayer getPlayer() {
        return testPlayer;
    }

    public boolean startGoto(String orderId, double x, double y, double z) {
        if (testPlayer == null) return false;
        this.activeOrderId = orderId;
        this.targetX = x;
        this.targetY = y;
        this.targetZ = z;
        this.ticksMoving = 0;
        return true;
    }

    public void tick(BridgeClient bridge) {
        if (testPlayer == null) return;
        syncVisibleToViewers();

        if (activeOrderId == null) return;
        ticksMoving++;

        double dx = targetX - testPlayer.getX();
        double dy = targetY - testPlayer.getY();
        double dz = targetZ - testPlayer.getZ();
        double dist = Math.sqrt(dx * dx + dy * dy + dz * dz);

        if (dist > 0.001) {
            float yaw = (float) (Math.atan2(-dx, dz) * (180.0 / Math.PI));
            testPlayer.setYRot(yaw);
            testPlayer.setYHeadRot(yaw);
        }

        if (dist <= 0.5) {
            testPlayer.setPos(targetX, targetY, targetZ);
            broadcastPosition();
            bridge.sendOrderResult(activeOrderId, "completed", null);
            activeOrderId = null;
            return;
        }
        if (ticksMoving >= timeoutTicks) {
            bridge.sendOrderResult(activeOrderId, "failed", "move_timeout");
            activeOrderId = null;
            return;
        }

        double step = Math.min(speedBlocksPerTick, dist);
        testPlayer.setPos(
                testPlayer.getX() + (dx / dist) * step,
                testPlayer.getY() + (dy / dist) * step,
                testPlayer.getZ() + (dz / dist) * step
        );
        broadcastPosition();
    }

    private void syncVisibleToViewers() {
        if (!(testPlayer.level() instanceof ServerLevel level)) return;
        Set<UUID> online = new HashSet<>();
        for (ServerPlayer viewer : level.players()) {
            if (viewer == testPlayer || viewer instanceof FakePlayer) continue;
            online.add(viewer.getUUID());
            if (!shownTo.contains(viewer.getUUID())) {
                shownTo.add(viewer.getUUID());
                viewer.connection.send(new ClientboundPlayerInfoUpdatePacket(
                        ClientboundPlayerInfoUpdatePacket.Action.ADD_PLAYER, testPlayer));
                viewer.connection.send(new ClientboundAddEntityPacket(
                        testPlayer.getId(),
                        testPlayer.getUUID(),
                        testPlayer.getX(),
                        testPlayer.getY(),
                        testPlayer.getZ(),
                        testPlayer.getXRot(),
                        testPlayer.getYRot(),
                        testPlayer.getType(),
                        0,
                        Vec3.ZERO,
                        testPlayer.getYHeadRot()
                ));
                viewer.connection.send(ClientboundEntityPositionSyncPacket.of(testPlayer));
            }
        }
        shownTo.retainAll(online);
    }

    private void broadcastPosition() {
        if (!(testPlayer.level() instanceof ServerLevel level)) return;
        var packet = ClientboundEntityPositionSyncPacket.of(testPlayer);
        for (ServerPlayer viewer : level.players()) {
            if (viewer == testPlayer || viewer instanceof FakePlayer) continue;
            viewer.connection.send(packet);
        }
    }
}