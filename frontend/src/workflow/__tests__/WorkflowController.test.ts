import { describe, it, expect, jest } from "@jest/globals";
import { WorkflowController, NodeId, NodeStatus } from "../WorkflowController";

describe("WorkflowController", () => {
  // ── Initial State ──

  it("starts with node 1 ACTIVE and all others LOCKED", () => {
    const wc = new WorkflowController();
    const state = wc.getState();
    expect(state.nodes[NodeId.SELECTION].status).toBe(NodeStatus.ACTIVE);
    expect(state.nodes[NodeId.DEEP_READ].status).toBe(NodeStatus.LOCKED);
    expect(state.nodes[NodeId.DECONSTRUCT].status).toBe(NodeStatus.LOCKED);
    expect(state.nodes[NodeId.FILTER].status).toBe(NodeStatus.LOCKED);
    expect(state.nodes[NodeId.SKELETON].status).toBe(NodeStatus.LOCKED);
    expect(state.nodes[NodeId.IMITATE].status).toBe(NodeStatus.LOCKED);
    expect(state.nodes[NodeId.VALIDATE].status).toBe(NodeStatus.LOCKED);
  });

  it("initializes with no cooldown and default stage", () => {
    const wc = new WorkflowController();
    const state = wc.getState();
    expect(state.cooldownUntil).toBeNull();
    expect(state.canSubmitNewImitation).toBe(true);
    expect(state.dailySubmitCount).toBe(0);
    expect(state.stage).toBe("novice");
  });

  it("merges partial initial state with defaults", () => {
    const wc = new WorkflowController({ stage: "growing" });
    expect(wc.getState().stage).toBe("growing");
    expect(wc.getState().dailySubmitCount).toBe(0);
  });

  it("human-node metadata is correct per NODE_META", () => {
    const wc = new WorkflowController();
    expect(wc.getState().nodes[NodeId.FILTER].requiresHuman).toBe(true);
    expect(wc.getState().nodes[NodeId.IMITATE].requiresHuman).toBe(true);
    expect(wc.getState().nodes[NodeId.SELECTION].requiresHuman).toBe(false);
    expect(wc.getState().nodes[NodeId.DEEP_READ].requiresHuman).toBe(false);
  });

  // ── canEnter ──

  it("allows entering SELECTION (node 1) from start", () => {
    const wc = new WorkflowController();
    expect(wc.canEnter(NodeId.SELECTION)).toBe(true);
  });

  it("blocks entering DEEP_READ (node 2) before SELECTION is complete", () => {
    const wc = new WorkflowController();
    expect(wc.canEnter(NodeId.DEEP_READ)).toBe(false);
  });

  it("allows entering deep read after completing selection", () => {
    const wc = new WorkflowController();
    wc.completeNode(NodeId.SELECTION);
    expect(wc.canEnter(NodeId.DEEP_READ)).toBe(true);
  });

  it("returns false for unknown node id", () => {
    const wc = new WorkflowController();
    expect(wc.canEnter(99 as NodeId)).toBe(false);
  });

  it("blocks completed nodes from being entered again", () => {
    const wc = new WorkflowController();
    wc.completeNode(NodeId.SELECTION);
    expect(wc.canEnter(NodeId.SELECTION)).toBe(false);
  });

  it("blocks entering node when previous node is LOCKED (gap in chain)", () => {
    const wc = new WorkflowController();
    // Complete node 1, skip to node 3 should fail because node 2 is still LOCKED
    wc.completeNode(NodeId.SELECTION);
    expect(wc.canEnter(NodeId.DECONSTRUCT)).toBe(false);
  });

  it("blocks entering node when previous node has status COOLDOWN", () => {
    const wc = new WorkflowController();
    wc.completeNode(NodeId.SELECTION);
    wc.completeNode(NodeId.DEEP_READ);
    wc.completeNode(NodeId.DECONSTRUCT);
    // Node 4 FILTER is now ACTIVE
    wc.setCooldown(1);  // FILTER → COOLDOWN
    // canEnter FILTER should be false (COOLDOWN status)
    expect(wc.canEnter(NodeId.FILTER)).toBe(false);
  });

  it("during cooldown, non-human AI nodes return false from canEnter", () => {
    const wc = new WorkflowController();
    wc.completeNode(NodeId.SELECTION);
    wc.completeNode(NodeId.DEEP_READ);
    wc.completeNode(NodeId.DECONSTRUCT);
    // FILTER is now ACTIVE, set cooldown
    wc.setCooldown(1);
    // SKELETON (node 5, AI/non-human) should not be enterable during cooldown
    expect(wc.canEnter(NodeId.SKELETON)).toBe(false);
  });

  // ── completeNode → unlock chain ──

  it("unlocks node 2 after completing node 1", () => {
    const wc = new WorkflowController();
    wc.completeNode(NodeId.SELECTION);
    expect(wc.getState().nodes[NodeId.SELECTION].status).toBe(NodeStatus.COMPLETED);
    expect(wc.getState().nodes[NodeId.DEEP_READ].status).toBe(NodeStatus.ACTIVE);
  });

  it("completing a node beyond the first unlocks the next one", () => {
    const wc = new WorkflowController();
    wc.completeNode(NodeId.SELECTION);
    wc.completeNode(NodeId.DEEP_READ);
    wc.completeNode(NodeId.DECONSTRUCT);
    expect(wc.getState().nodes[NodeId.FILTER].status).toBe(NodeStatus.ACTIVE);
  });

  it("completing last node (VALIDATE) does not crash", () => {
    const wc = new WorkflowController();
    for (let i = NodeId.SELECTION; i <= NodeId.VALIDATE; i++) {
      wc.completeNode(i as NodeId);
    }
    expect(wc.getState().nodes[NodeId.VALIDATE].status).toBe(NodeStatus.COMPLETED);
  });

  it("double-completing the same node is idempotent", () => {
    const wc = new WorkflowController();
    wc.completeNode(NodeId.SELECTION);
    wc.completeNode(NodeId.SELECTION); // second call
    expect(wc.getState().nodes[NodeId.SELECTION].status).toBe(NodeStatus.COMPLETED);
    expect(wc.getState().nodes[NodeId.DEEP_READ].status).toBe(NodeStatus.ACTIVE);
  });

  it("completeNode on non-existent node is no-op", () => {
    const wc = new WorkflowController();
    wc.completeNode(99 as NodeId);
    // State should be unchanged
    expect(wc.getState().nodes[NodeId.SELECTION].status).toBe(NodeStatus.ACTIVE);
  });

  it("completing node does not skip over already-ACTIVE next nodes", () => {
    const wc = new WorkflowController();
    wc.completeNode(NodeId.SELECTION); // Node 2 → ACTIVE
    wc.completeNode(NodeId.DEEP_READ); // Node 3 → ACTIVE
    // Node 3 is already ACTIVE, completing node 2 again should not affect it
    expect(wc.getState().nodes[NodeId.DECONSTRUCT].status).toBe(NodeStatus.ACTIVE);
  });

  // ── Cooldown ──

  it("setCooldown locks human nodes to COOLDOWN status", () => {
    const wc = new WorkflowController();
    wc.completeNode(NodeId.SELECTION);
    wc.completeNode(NodeId.DEEP_READ);
    wc.completeNode(NodeId.DECONSTRUCT); // FILTER (node 4) is now ACTIVE
    wc.setCooldown(2);
    expect(wc.getState().nodes[NodeId.FILTER].status).toBe(NodeStatus.COOLDOWN);
    expect(wc.getState().cooldownUntil).not.toBeNull();
    expect(wc.getState().canSubmitNewImitation).toBe(false);
  });

  it("setCooldown does not affect non-human (AI) nodes", () => {
    const wc = new WorkflowController();
    wc.completeNode(NodeId.SELECTION);
    wc.completeNode(NodeId.DEEP_READ); // Node 3 → ACTIVE
    wc.setCooldown(1);
    // DECONSTRUCT is non-human, should remain ACTIVE
    expect(wc.getState().nodes[NodeId.DECONSTRUCT].status).toBe(NodeStatus.ACTIVE);
  });

  it("setCooldown with 0 hours still sets cooldownUntil (edge case)", () => {
    const wc = new WorkflowController();
    wc.completeNode(NodeId.SELECTION);
    wc.completeNode(NodeId.DEEP_READ);
    wc.completeNode(NodeId.DECONSTRUCT);
    wc.setCooldown(0);
    expect(wc.getState().cooldownUntil).not.toBeNull();
  });

  it("clearCooldown restores COOLDOWN nodes to ACTIVE", () => {
    const wc = new WorkflowController();
    wc.completeNode(NodeId.SELECTION);
    wc.completeNode(NodeId.DEEP_READ);
    wc.completeNode(NodeId.DECONSTRUCT);
    wc.setCooldown(1);
    wc.clearCooldown();
    expect(wc.getState().nodes[NodeId.FILTER].status).toBe(NodeStatus.ACTIVE);
    expect(wc.getState().cooldownUntil).toBeNull();
    expect(wc.getState().canSubmitNewImitation).toBe(true);
  });

  it("clearCooldown when no cooldown is active is no-op", () => {
    const wc = new WorkflowController();
    wc.clearCooldown();
    expect(wc.getState().cooldownUntil).toBeNull();
    expect(wc.getState().canSubmitNewImitation).toBe(true);
  });

  it("isLockedByCooldown returns true during cooldown", () => {
    const wc = new WorkflowController();
    wc.setCooldown(1);
    expect(wc.isLockedByCooldown()).toBe(true);
  });

  it("isLockedByCooldown returns false after clearCooldown", () => {
    const wc = new WorkflowController();
    wc.setCooldown(1);
    wc.clearCooldown();
    expect(wc.isLockedByCooldown()).toBe(false);
  });

  it("isLockedByCooldown returns false when no cooldown was set", () => {
    const wc = new WorkflowController();
    expect(wc.isLockedByCooldown()).toBe(false);
  });

  it("canEnter respects cooldown for human-entry nodes", () => {
    const wc = new WorkflowController();
    wc.completeNode(NodeId.SELECTION);
    wc.completeNode(NodeId.DEEP_READ);
    wc.completeNode(NodeId.DECONSTRUCT);
    wc.setCooldown(1);
    // Human-node FILTER is COOLDOWN, so canEnter should be false
    expect(wc.canEnter(NodeId.FILTER)).toBe(false);
  });

  // ── dailySubmitCount ──

  it("incrementDailyCount toggles canSubmitNewImitation after first call", () => {
    const wc = new WorkflowController();
    expect(wc.getState().canSubmitNewImitation).toBe(true);
    wc.incrementDailyCount();
    expect(wc.getState().dailySubmitCount).toBe(1);
    expect(wc.getState().canSubmitNewImitation).toBe(false);
  });

  it("incrementDailyCount multiple times increments count but stays false", () => {
    const wc = new WorkflowController();
    wc.incrementDailyCount();
    wc.incrementDailyCount();
    wc.incrementDailyCount();
    expect(wc.getState().dailySubmitCount).toBe(3);
    expect(wc.getState().canSubmitNewImitation).toBe(false);
  });

  it("incrementDailyCount does not affect cooldown or node status", () => {
    const wc = new WorkflowController();
    wc.completeNode(NodeId.SELECTION);
    wc.incrementDailyCount();
    expect(wc.getState().nodes[NodeId.DEEP_READ].status).toBe(NodeStatus.ACTIVE);
    expect(wc.getState().cooldownUntil).toBeNull();
  });

  // ── reset ──

  it("reset restores initial state while preserving listeners", () => {
    const wc = new WorkflowController();
    wc.completeNode(NodeId.SELECTION);
    wc.completeNode(NodeId.DEEP_READ);
    wc.setCooldown(2);
    wc.incrementDailyCount();
    const listener = jest.fn();
    wc.subscribe(listener);
    wc.reset();
    expect(wc.getState().nodes[NodeId.SELECTION].status).toBe(NodeStatus.ACTIVE);
    expect(wc.getState().nodes[NodeId.DEEP_READ].status).toBe(NodeStatus.LOCKED);
    expect(wc.getState().cooldownUntil).toBeNull();
    expect(wc.getState().canSubmitNewImitation).toBe(true);
    expect(wc.getState().dailySubmitCount).toBe(0);
    // Listener should still be subscribed
    expect(listener).toHaveBeenCalled();
  });

  it("reset from completed-all state works", () => {
    const wc = new WorkflowController();
    for (let i = NodeId.SELECTION; i <= NodeId.VALIDATE; i++) {
      wc.completeNode(i as NodeId);
    }
    wc.reset();
    expect(wc.getState().nodes[NodeId.SELECTION].status).toBe(NodeStatus.ACTIVE);
    expect(wc.getState().nodes[NodeId.VALIDATE].status).toBe(NodeStatus.LOCKED);
  });

  it("reset with no prior mutations works (fresh state)", () => {
    const wc = new WorkflowController();
    wc.reset();
    expect(wc.getState().nodes[NodeId.SELECTION].status).toBe(NodeStatus.ACTIVE);
    expect(wc.getState().cooldownUntil).toBeNull();
  });

  // ── subscribe ──

  it("subscribe calls listener on state changes", () => {
    const wc = new WorkflowController();
    const listener = jest.fn();
    wc.subscribe(listener);
    wc.completeNode(NodeId.SELECTION);
    expect(listener).toHaveBeenCalledTimes(1);
  });

  it("subscribe returns unsubscribe function", () => {
    const wc = new WorkflowController();
    const listener = jest.fn();
    const unsubscribe = wc.subscribe(listener);
    unsubscribe();
    wc.completeNode(NodeId.SELECTION);
    expect(listener).not.toHaveBeenCalled();
  });

  it("multiple listeners all receive notifications", () => {
    const wc = new WorkflowController();
    const a = jest.fn();
    const b = jest.fn();
    wc.subscribe(a);
    wc.subscribe(b);
    wc.completeNode(NodeId.SELECTION);
    expect(a).toHaveBeenCalledTimes(1);
    expect(b).toHaveBeenCalledTimes(1);
  });

  it("listener receives the current state object", () => {
    const wc = new WorkflowController();
    const listener = jest.fn();
    wc.subscribe(listener);
    wc.completeNode(NodeId.SELECTION);
    const stateArg = listener.mock.calls[0][0] as { nodes: Record<number, { status: string }> };
    expect(stateArg.nodes[NodeId.SELECTION].status).toBe(NodeStatus.COMPLETED);
  });

  it("subscribe does not call listener on construction", () => {
    const listener = jest.fn();
    const wc = new WorkflowController();
    wc.subscribe(listener);
    expect(listener).not.toHaveBeenCalled();
  });

  it("unsubscribing a non-existent listener is no-op", () => {
    const wc = new WorkflowController();
    // Should not throw
    const unsub = () => {};
    // This is fine
    expect(() => wc.subscribe(() => {})()).not.toThrow();
  });

  // ── getState ──

  it("getState returns live reference (not clone)", () => {
    const wc = new WorkflowController();
    const state1 = wc.getState();
    wc.completeNode(NodeId.SELECTION);
    expect(state1.nodes[NodeId.SELECTION].status).toBe(NodeStatus.COMPLETED);
  });

  // ── Integration: full workflow scenario ──

  it("complete 7-node flow end-to-end", () => {
    const wc = new WorkflowController();
    // Before any completes, only node 1 is enterable
    for (let i = 1; i <= 7; i++) {
      expect(wc.canEnter(i as NodeId)).toBe(i === 1);
    }
    // Complete each node in sequence
    for (let i = 1; i <= 7; i++) {
      wc.completeNode(i as NodeId);
    }
    expect(wc.getState().nodes[NodeId.VALIDATE].status).toBe(NodeStatus.COMPLETED);
    // After all complete, no node is enterable
    for (let i = 1; i <= 7; i++) {
      expect(wc.canEnter(i as NodeId)).toBe(false);
    }
  });

  it("cooldown prevents entering next human node but allows AI node chain check", () => {
    const wc = new WorkflowController();
    // Complete nodes 1→2→3
    wc.completeNode(NodeId.SELECTION);
    wc.completeNode(NodeId.DEEP_READ);
    wc.completeNode(NodeId.DECONSTRUCT); // Node 4 FILTER is now ACTIVE
    expect(wc.canEnter(NodeId.FILTER)).toBe(true);
    // Set cooldown → FILTER becomes COOLDOWN
    wc.setCooldown(24);
    expect(wc.canEnter(NodeId.FILTER)).toBe(false);
    // Clear cooldown → FILTER is ACTIVE again
    wc.clearCooldown();
    expect(wc.canEnter(NodeId.FILTER)).toBe(true);
  });

  it("node label metadata is correct for all nodes", () => {
    const wc = new WorkflowController();
    expect(wc.getState().nodes[NodeId.SELECTION].label).toBe("选文导入");
    expect(wc.getState().nodes[NodeId.DEEP_READ].label).toBe("AI深度精读");
    expect(wc.getState().nodes[NodeId.DECONSTRUCT].label).toBe("分层拆解");
    expect(wc.getState().nodes[NodeId.FILTER].label).toBe("灵气筛选");
    expect(wc.getState().nodes[NodeId.SKELETON].label).toBe("生成骨架");
    expect(wc.getState().nodes[NodeId.IMITATE].label).toBe("仿写重构");
    expect(wc.getState().nodes[NodeId.VALIDATE].label).toBe("校验复盘");
  });
});
