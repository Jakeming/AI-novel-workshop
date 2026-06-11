/**
 * main.ts — TypeScript entry point for Deconstruct Studio frontend.
 *
 * This file is compiled by Vite into an IIFE bundle (dist/app.js).
 * It re-exports key functions to `window` so existing inline onclick
 * handlers in index.html continue to work.
 *
 * Migration path:
 *   1. Extract more modules from index.html inline JS → src/*.ts
 *   2. Convert inline onclick → addEventListener in this module
 *   3. Eventually replace index.html completely with a TS-generated SPA
 */

// Re-export WorkflowController (already a proper TS module)
export { WorkflowController, NodeId, NodeStatus } from "./workflow/WorkflowController.js";
export type { WorkflowState, NodeState } from "./workflow/WorkflowController.js";

// Re-export typed API client
export { API } from "./api.js";
export type {
  DeepReadResponse,
  DeconstructResponse,
  MapSkeletonResponse,
  StripTestResponse,
  ValidateResponse,
} from "./api.js";

// ── Globals: attach to window for backward compat with inline HTML event handlers ──

import { WorkflowController, NodeId, NodeStatus } from "./workflow/WorkflowController.js";
import type { WorkflowState } from "./workflow/WorkflowController.js";
import { API } from "./api.js";

// Data cache (global state shared across render functions)
interface DataCache {
  originalText: string;
  deepRead: Record<string, unknown> | null;
  deconstruct: Record<string, unknown> | null;
  skeleton: Record<string, unknown> | null;
  stripResults: Record<string, unknown>;
  threeAnswers: Record<string, string> | null;
  lastVerdictData: Record<string, unknown> | null;
}

declare global {
  interface Window {
    // Workflow
    wc: WorkflowController;
    NodeId: typeof NodeId;
    NodeStatus: typeof NodeStatus;

    // API
    API: typeof API;

    // Data cache
    dataCache: DataCache;
    MOCK: Record<string, unknown>;
    _arr: (v: unknown) => unknown[];

    // Render & navigation (defined inline in index.html)
    render: () => void;
    renderNode1: () => void;
    renderNode2: () => void;
    renderNode3: () => void;
    renderNode4: () => void;
    renderNode5: () => void;
    renderNode6: () => void;
    completeAndAdvance: (n: number) => void;
    submitImitation: () => void;
    showVerdict: (v: string, q1: string, q2: string, q3: string, sims: number[] | null) => void;
    runStripTest: (btn: HTMLElement, element: string, idx: number) => void;
    advanceToSkeleton: () => void;
    insertAtCursor: (text: string) => void;
    showInspiration: () => void;
    updateWordCount: () => void;
  }
}

// Attach core types and instances to window
window.wc = new WorkflowController();
window.NodeId = NodeId;
window.NodeStatus = NodeStatus;
window.API = API;
window.dataCache = {
  originalText: "",
  deepRead: null,
  deconstruct: null,
  skeleton: null,
  stripResults: {},
  threeAnswers: null,
  lastVerdictData: null,
};

/** Defensive array conversion for AI data that might arrive as string */
window._arr = function _arr(v: unknown): unknown[] {
  if (Array.isArray(v)) return v;
  if (v == null) return [];
  if (typeof v === "string") return v.split(/[,、，]\s*/).filter(Boolean);
  return [v];
};

console.log("Deconstruct Studio v0.3.0 — TypeScript entry point loaded");
