/** Prototype-only simulation state. No network, storage or production permissions. */
export const SIMULATION_VERSION = '1.0.0';

const kinds = new Set(['data', 'action', 'permission', 'connection']);
const validId = /^[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)*$/;
const reserved = new Set(['__proto__', 'constructor', 'prototype']);
const text = value => typeof value === 'string' && value.trim().length > 0;
const plain = value => value !== null && typeof value === 'object' &&
  (Object.getPrototypeOf(value) === Object.prototype || Object.getPrototypeOf(value) === null);

function require(condition, message) {
  if (!condition) throw new TypeError(message);
}

function copyJson(value, seen = new Set()) {
  if (value === null || typeof value === 'string' || typeof value === 'boolean' ||
      (typeof value === 'number' && Number.isFinite(value))) return value;
  require(Array.isArray(value) || plain(value), 'Mock values must be JSON data');
  require(!seen.has(value), 'Mock values cannot be cyclic');
  seen.add(value);
  let copy;
  if (Array.isArray(value)) {
    copy = Array.from(value, item => copyJson(item, seen));
  } else {
    copy = Object.fromEntries(Object.entries(value).map(([key, item]) => {
      require(!reserved.has(key), 'Unsafe mock data key: ' + key);
      return [key, copyJson(item, seen)];
    }));
  }
  seen.delete(value);
  return Object.freeze(copy);
}

/** All fake data/actions must have explicit project-owned declarations. */
export function defineMockBindings(bindings = []) {
  require(Array.isArray(bindings), 'bindings must be an array');
  const ids = new Set();
  return Object.freeze(bindings.map(binding => {
    require(plain(binding) && text(binding.id) && validId.test(binding.id) && !reserved.has(binding.id) &&
      !ids.has(binding.id), 'Invalid or duplicate mock binding ID');
    require(kinds.has(binding.kind), 'Unknown mock binding kind: ' + binding.id);
    for (const field of ['description', 'realTarget', 'cleanBehavior']) {
      require(text(binding[field]), 'Missing ' + field + ' on mock binding ' + binding.id);
    }
    ids.add(binding.id);
    return Object.freeze({ id: binding.id, kind: binding.kind, description: binding.description,
      realTarget: binding.realTarget, cleanBehavior: binding.cleanBehavior });
  }));
}

export function createSimulation({ bindings = [], initialData = {}, scenarios = [] } = {}) {
  const declared = defineMockBindings(bindings);
  const byId = new Map(declared.map(item => [item.id, item]));
  function validateData(value) {
    require(plain(value), 'Mock state must be a plain object');
    for (const key of Object.keys(value)) {
      require(byId.has(key) && byId.get(key).kind !== 'action', 'Undeclared mock data: ' + key);
    }
    return copyJson(value);
  }
  const initial = validateData(initialData);
  const scenarioMap = new Map();
  require(Array.isArray(scenarios), 'scenarios must be an array');
  for (const item of scenarios) {
    require(plain(item) && text(item.id) && validId.test(item.id) && !scenarioMap.has(item.id) &&
      text(item.label) && typeof item.apply === 'function', 'Invalid or duplicate scenario');
    scenarioMap.set(item.id, Object.freeze({ id: item.id, label: item.label, apply: item.apply }));
  }

  let data = initial, enabled = false, epoch = 0, disposed = false;
  const listeners = new Set(), tasks = new Set();
  let snapshot;
  function publish() {
    snapshot = Object.freeze({ enabled, mockData: enabled ? data : null });
    for (const listener of [...listeners]) listener();
  }
  function invalidate() {
    epoch++;
    for (const task of tasks) task.abort();
    tasks.clear();
  }
  function isActive() { return enabled && !disposed; }
  function replace(next) {
    if (!isActive()) return false;
    data = validateData(next);
    publish();
    return true;
  }
  function update(updater) {
    require(typeof updater === 'function', 'Expected a mock data updater');
    return isActive() ? replace(updater(data)) : false;
  }
  publish();

  return Object.freeze({
    version: SIMULATION_VERSION,
    bindings: declared,
    scenarios: Object.freeze([...scenarioMap.values()].map(({id, label}) => Object.freeze({id, label}))),
    getSnapshot: () => snapshot,
    subscribe(listener) {
      require(typeof listener === 'function' && !disposed, 'Invalid simulation subscription');
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    setEnabled(value) {
      require(typeof value === 'boolean', 'Simulation switch expects boolean');
      if (disposed || enabled === value) return false;
      invalidate();
      enabled = value;
      publish();
      return true;
    },
    replace,
    update,
    clear() {
      if (disposed) return false;
      invalidate();
      data = Object.freeze({});
      publish();
      return true;
    },
    reset() {
      if (disposed) return false;
      invalidate();
      data = initial;
      publish();
      return true;
    },
    applyScenario(id) {
      require(scenarioMap.has(id), 'Unknown scenario: ' + id);
      if (!isActive()) return false;
      const next = validateData(scenarioMap.get(id).apply(data));
      invalidate();
      data = next;
      publish();
      return true;
    },
    /** Only executes declared fake actions while enabled. Never routes to a real service. */
    async runMock(id, handler) {
      require(byId.get(id)?.kind === 'action' && typeof handler === 'function', 'Undeclared mock action: ' + id);
      if (!isActive()) return { status: 'inactive' };
      const controller = new AbortController(), started = epoch;
      tasks.add(controller);
      const live = () => isActive() && started === epoch && !controller.signal.aborted;
      try {
        const result = await handler(Object.freeze({
          signal: controller.signal,
          read: () => live() ? data : null,
          update: updater => live() ? update(updater) : false,
          replace: next => live() ? replace(next) : false
        }));
        return live() ? { status: 'completed', value: result } : { status: 'cancelled' };
      } catch (error) {
        if (!live()) return { status: 'cancelled' };
        throw error;
      } finally {
        tasks.delete(controller);
      }
    },
    dispose() {
      if (disposed) return;
      invalidate();
      disposed = true;
      enabled = false;
      data = Object.freeze({});
      publish();
      listeners.clear();
    }
  });
}
