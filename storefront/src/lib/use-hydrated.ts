import { useSyncExternalStore } from "react";

const subscribe = () => () => undefined;

// Inputs rendered by the server must wait until React can handle their changes.
export function useHydrated() {
  return useSyncExternalStore(subscribe, () => true, () => false);
}
