import { useEffect, useRef } from 'react';
import { useLiveStore, useProjectStore, useUiStore } from '../store/stores';
import { sound } from '../utils/sound';

export function useLiveSocket(projectId: number | null) {
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimer = useRef<number | null>(null);

  useEffect(() => {
    if (!projectId) {
      useLiveStore.getState().resetLive();
      return;
    }

    let cancelled = false;

    const connect = () => {
      if (cancelled) return;
      const proto = window.location.protocol === 'https:' ? 'wss' : 'ws';
      const url = `${proto}://${window.location.host}/ws/live/${projectId}`;
      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onopen = () => {
        useLiveStore.getState().setConnected(true);
      };

      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          if (msg.type === 'snapshot') {
            useLiveStore.getState().applySnapshot(msg);
          } else if (msg.type === 'values') {
            useLiveStore.getState().applyValues(msg.values);
          } else if (msg.type === 'di_edge') {
            const edge = msg.edge;
            useLiveStore.getState().applyEdge(edge);
            const expectedId = useUiStore.getState().expectedDiId;
            if (expectedId && expectedId !== edge.signal_id && edge.edge === 'RISING') {
              sound.playCrossWireAlert();
            } else if (edge.edge === 'RISING') {
              sound.playRisingBeep();
            } else {
              sound.playFallingBeep();
            }
          } else if (msg.type === 'watchdog_state') {
            useLiveStore.getState().setLeases(msg.leases || []);
          } else if (msg.type === 'driver_status') {
            useLiveStore.getState().applyDriverStatus(msg);
          } else if (msg.type === 'signal_updated' && msg.signal) {
            if (msg.project_id === useProjectStore.getState().activeProjectId) {
              useProjectStore.getState().upsertLocalSignal(msg.signal);
            }
          } else if (msg.type === 'signals_changed') {
            if (msg.project_id === useProjectStore.getState().activeProjectId) {
              void useProjectStore.getState().fetchSignals(msg.project_id);
            }
          }
        } catch {
          // ignore malformed messages
        }
      };

      ws.onclose = () => {
        useLiveStore.getState().setConnected(false);
        if (!cancelled) {
          reconnectTimer.current = window.setTimeout(connect, 1500);
        }
      };

      ws.onerror = () => {
        ws.close();
      };
    };

    connect();

    return () => {
      cancelled = true;
      if (reconnectTimer.current) window.clearTimeout(reconnectTimer.current);
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [projectId]);

  const sendMessage = (payload: Record<string, unknown>) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(payload));
      return true;
    }
    return false;
  };

  return { sendMessage };
}
